#!/usr/bin/env python3
"""Download 2026 FIRMS VIIRS NOAA-20 and ERA5-Land inputs for the spatial pipeline.

Secrets are read only from the process environment. They are never written to
disk, included in output, or passed as command-line arguments.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
import json
import os
import shutil
import tempfile
import time
import zipfile

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

FIRMS_API = "https://firms.modaps.eosdis.nasa.gov/api"
FIRMS_AREA = "93,-12,142,7"  # west,south,east,north; Indonesia plus a small margin
ERA5_AREA = [7, 93, -12, 142]  # north,west,south,east (CDS convention)


def normalise_cds_netcdf(path: Path) -> None:
    """Convert CDS ZIP responses containing split NetCDF parts into one NetCDF.

    CDS may package a monthly request as a ZIP with multiple NetCDF members
    (for example, soil water in one member and temperature/precipitation in
    another). The rest of the pipeline expects one readable NetCDF per month.
    """
    import xarray as xr

    if zipfile.is_zipfile(path):
        with tempfile.TemporaryDirectory(prefix="karhutlaguard-era5-") as tmp:
            tmp_dir = Path(tmp)
            with zipfile.ZipFile(path) as archive:
                members = [
                    name for name in archive.namelist()
                    if name.lower().endswith((".nc", ".nc4"))
                ]
                if not members:
                    raise RuntimeError(
                        f"CDS response for {path.name} is a ZIP without NetCDF members."
                    )
                extracted = []
                for index, member in enumerate(members):
                    # Use generated local names; do not trust archive paths.
                    member_path = tmp_dir / f"part_{index}.nc"
                    with archive.open(member) as src, member_path.open("wb") as dst:
                        shutil.copyfileobj(src, dst)
                    extracted.append(member_path)

            datasets = []
            try:
                datasets = [xr.open_dataset(member) for member in extracted]
                combined = xr.merge(
                    datasets,
                    compat="no_conflicts",
                    join="exact",
                    combine_attrs="override",
                )
                normalised = tmp_dir / "normalised.nc"
                combined.to_netcdf(normalised, engine="netcdf4")
                combined.close()
            finally:
                for dataset in datasets:
                    dataset.close()
            shutil.copyfile(normalised, path)

    # Validate both the file format and the variables needed downstream.
    try:
        with xr.open_dataset(path) as dataset:
            missing = {"t2m", "tp", "swvl1"} - set(dataset.data_vars)
            if missing:
                raise ValueError(f"missing variables: {sorted(missing)}")
            if not ({"valid_time", "time"} & set(dataset.coords)):
                raise ValueError("missing valid_time/time coordinate")
    except Exception as exc:
        raise RuntimeError(
            f"ERA5-Land response for {path.name} is not a usable NetCDF file: {exc}"
        ) from None
FIRMS_SOURCES = ("VIIRS_NOAA20_SP", "VIIRS_NOAA20_NRT")


def _session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=5, connect=5, read=5, status=5,
        backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
    )
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.headers.update({"User-Agent": "KarhutlaGuard-data-ingestion/1.0"})
    return session


def _get_csv(session: requests.Session, url: str, label: str) -> pd.DataFrame:
    try:
        response = session.get(url, timeout=(20, 180))
    except requests.RequestException:
        raise RuntimeError(f"{label} request failed; check network access and credentials.") from None
    if response.status_code != 200:
        # Do not surface the request URL: the FIRMS key is part of its path.
        raise RuntimeError(f"{label} request failed with HTTP {response.status_code}.")
    try:
        return pd.read_csv(BytesIO(response.content))
    except Exception:
        raise RuntimeError(f"{label} returned an invalid CSV response; check credentials and API availability.") from None


def download_firms(start: date, end: date, output_dir: Path, key: str) -> dict:
    session = _session()
    availability_url = f"{FIRMS_API}/data_availability/csv/{key}/ALL"
    availability = _get_csv(session, availability_url, "FIRMS data availability")
    required = {"data_id", "min_date", "max_date"}
    if not required.issubset(availability.columns):
        raise RuntimeError("FIRMS data-availability response has an unexpected schema.")

    ranges: dict[str, tuple[date, date]] = {}
    for source in FIRMS_SOURCES:
        rows = availability.loc[availability["data_id"] == source]
        if not rows.empty:
            ranges[source] = (
                pd.Timestamp(rows.iloc[0]["min_date"]).date(),
                pd.Timestamp(rows.iloc[0]["max_date"]).date(),
            )

    chosen: list[tuple[date, str]] = []
    missing: list[str] = []
    day = start
    while day <= end:
        source = next(
            (candidate for candidate in FIRMS_SOURCES
             if candidate in ranges and ranges[candidate][0] <= day <= ranges[candidate][1]),
            None,
        )
        if source is None:
            missing.append(day.isoformat())
        else:
            chosen.append((day, source))
        day += timedelta(days=1)

    output_dir.mkdir(parents=True, exist_ok=True)
    downloaded = []
    index = 0
    while index < len(chosen):
        chunk_start, source = chosen[index]
        chunk = [chunk_start]
        cursor = index + 1
        while (
            cursor < len(chosen)
            and chosen[cursor][1] == source
            and chosen[cursor][0] == chunk[-1] + timedelta(days=1)
            and len(chunk) < 5
        ):
            chunk.append(chosen[cursor][0])
            cursor += 1
        chunk_end = chunk[-1]
        day_count = len(chunk)
        url = (
            f"{FIRMS_API}/area/csv/{key}/{source}/{FIRMS_AREA}/"
            f"{day_count}/{chunk_start.isoformat()}"
        )
        frame = _get_csv(session, url, f"FIRMS {source} {chunk_start}..{chunk_end}")
        expected = {"latitude", "longitude", "acq_date"}
        if not expected.issubset(frame.columns):
            raise RuntimeError(
                f"FIRMS {source} response is missing required columns; "
                "the API key or selected product may not be authorized."
            )
        if not frame.empty:
            frame["acq_date"] = pd.to_datetime(frame["acq_date"], errors="coerce").dt.date
            frame = frame.loc[
                frame["acq_date"].between(chunk_start, chunk_end)
            ].copy()
        suffix = "sp" if source.endswith("_SP") else "nrt"
        target = output_dir / (
            f"firms_viirs_noaa20_{suffix}_{chunk_start}_{chunk_end}.csv"
        )
        temporary = target.with_suffix(".csv.tmp")
        frame.to_csv(temporary, index=False)
        temporary.replace(target)
        downloaded.append({
            "source": source, "start": chunk_start.isoformat(),
            "end": chunk_end.isoformat(), "rows": int(len(frame)),
            "file": target.name,
        })
        index = cursor
        time.sleep(0.15)

    return {
        "requested_range": [start.isoformat(), end.isoformat()],
        "downloaded_chunks": len(downloaded),
        "downloaded_rows": sum(item["rows"] for item in downloaded),
        "covered_calendar_days": sum(
            (date.fromisoformat(item["end"]) - date.fromisoformat(item["start"])).days + 1
            for item in downloaded
        ),
        "unavailable_days": missing,
        "sources": sorted({item["source"] for item in downloaded}),
        "files": downloaded,
    }


def download_era5(start: date, end: date, output_dir: Path, token: str) -> dict:
    try:
        import cdsapi
    except ImportError:
        raise RuntimeError("Install cdsapi>=0.7.7 before downloading ERA5-Land.") from None

    client = cdsapi.Client(
        url="https://cds.climate.copernicus.eu/api",
        key=token,
        quiet=True,
        progress=False,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for period in pd.period_range(start.strftime("%Y-%m"), end.strftime("%Y-%m"), freq="M"):
        month_start = period.start_time.date()
        month_end = min(period.end_time.date(), end)
        if month_end < month_start:
            continue
        days = [f"{day:02d}" for day in range(1, month_end.day + 1)]
        target = output_dir / f"era5land_{period}.nc"
        if target.exists() and target.stat().st_size > 1024:
            files.append({"month": str(period), "file": target.name, "status": "already_present"})
            continue
        temporary = target.with_suffix(".nc.part")
        if temporary.exists():
            temporary.unlink()
        request = {
            "product_type": ["reanalysis"],
            "variable": [
                "2m_temperature",
                "total_precipitation",
                "volumetric_soil_water_layer_1",
            ],
            "year": [str(period.year)],
            "month": [f"{period.month:02d}"],
            "day": days,
            "time": ["00:00", "12:00"],
            "area": ERA5_AREA,
            "data_format": "netcdf",
            "download_format": "unarchived",
        }
        try:
            client.retrieve("reanalysis-era5-land", request, str(temporary))
        except Exception:
            if temporary.exists():
                temporary.unlink()
            # CDS exceptions may contain request metadata; avoid echoing it into logs.
            raise RuntimeError(
                f"ERA5-Land retrieval failed for {period}. Check CDS API credentials, "
                "dataset terms acceptance, and date availability; rerun when data is available."
            ) from None
        if not temporary.exists() or temporary.stat().st_size < 1024:
            raise RuntimeError(f"ERA5-Land returned an empty or invalid file for {period}.")
        normalise_cds_netcdf(temporary)
        temporary.replace(target)
        files.append({
            "month": str(period), "file": target.name,
            "status": "downloaded", "requested_through": month_end.isoformat(),
            "bytes": target.stat().st_size,
        })
    return {"requested_range": [start.isoformat(), end.isoformat()], "files": files}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-month", default="2026-01")
    parser.add_argument("--end-month", default="2026-12")
    parser.add_argument("--firms-dir", type=Path, default=Path("data/raw/firms_history"))
    parser.add_argument("--era5-dir", type=Path, default=Path("data/raw/era5land_history"))
    parser.add_argument("--era5-lag-days", type=int, default=7,
                        help="Conservative lag to avoid requesting ERA5-Land dates not yet published.")
    args = parser.parse_args()

    start_period, end_period = pd.Period(args.start_month, "M"), pd.Period(args.end_month, "M")
    if start_period > end_period or start_period.year != 2026 or end_period.year != 2026:
        raise SystemExit("This ingestion job accepts a 2026 month range only.")
    if args.era5_lag_days < 1:
        raise SystemExit("--era5-lag-days must be at least 1.")

    firms_key = os.environ.get("FIRMS_MAP_KEY", "").strip()
    cds_token = os.environ.get("CDSAPI_KEY", "").strip()
    if not firms_key or not cds_token:
        raise SystemExit("FIRMS_MAP_KEY and CDSAPI_KEY must be configured as Actions secrets.")

    requested_start = start_period.start_time.date()
    requested_end = end_period.end_time.date()
    today_utc = datetime.now(timezone.utc).date()
    firms_end = min(requested_end, today_utc)
    era5_end = min(requested_end, today_utc - timedelta(days=args.era5_lag_days))
    if firms_end < requested_start or era5_end < requested_start:
        raise SystemExit("No 2026 source dates are available within the requested range yet.")

    firms_result = download_firms(requested_start, firms_end, args.firms_dir, firms_key)
    era5_result = download_era5(requested_start, era5_end, args.era5_dir, cds_token)
    summary = {
        "year": 2026,
        "firms": firms_result,
        "era5_land": era5_result,
        "era5_conservative_lag_days": args.era5_lag_days,
        "note": (
            "FIRMS coverage follows NASA product availability (SP preferred, NRT fallback). "
            "ERA5-Land is requested only through the conservative publication cutoff. "
            "Missing dates remain missing; no zeros or synthetic observations are added."
        ),
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
