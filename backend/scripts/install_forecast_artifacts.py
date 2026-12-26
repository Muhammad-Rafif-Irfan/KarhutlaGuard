#!/usr/bin/env python3
"""Install the minimal 2026 forecast runtime files from GitHub Actions artifacts.

Requires a GitHub token with Actions read access. Only the 5 km GeoPackage and
precomputed forecast snapshot are installed; no model training is performed.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import tempfile
import zipfile
import shutil

import httpx

API = "https://api.github.com"
GRID_ARTIFACT = "karhutlaguard-grid-2026-runtime"
FORECAST_ARTIFACT = "karhutlaguard-forecast-2026-runtime"
PANEL_ARTIFACT = "karhutlaguard-daily-panel-2026-runtime"


def artifact_id(client: httpx.Client, repo: str, run_id: int, name: str) -> int:
    response = client.get(f"{API}/repos/{repo}/actions/runs/{run_id}/artifacts")
    response.raise_for_status()
    matches = [
        item for item in response.json().get("artifacts", [])
        if item.get("name") == name and not item.get("expired", False)
    ]
    if len(matches) != 1:
        raise RuntimeError(
            f"Expected one active artifact named {name!r} in run {run_id}; "
            f"found {len(matches)}."
        )
    return int(matches[0]["id"])


def download_artifact(client: httpx.Client, repo: str, artifact: int, destination: Path) -> None:
    url = f"{API}/repos/{repo}/actions/artifacts/{artifact}/zip"
    with client.stream("GET", url, follow_redirects=True) as response:
        response.raise_for_status()
        with destination.open("wb") as handle:
            for chunk in response.iter_bytes():
                handle.write(chunk)


def extract_unique_member(archive: Path, filename: str, destination: Path) -> None:
    with zipfile.ZipFile(archive) as bundle:
        matches = [
            item for item in bundle.infolist()
            if not item.is_dir() and Path(item.filename).name == filename
        ]
        if len(matches) != 1:
            raise RuntimeError(
                f"Expected exactly one {filename!r} in artifact; found {len(matches)}."
            )
        item = matches[0]
        if item.file_size <= 0:
            raise RuntimeError(f"Artifact member {filename!r} is empty.")
        with bundle.open(item) as source, destination.open("wb") as target:
            while chunk := source.read(1024 * 1024):
                target.write(chunk)



def extract_panel_artifact(archive: Path, destination: Path) -> dict:
    """Extract a validated compact model_dataset directory without path traversal."""
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as bundle:
        members = [item for item in bundle.infolist() if not item.is_dir()]
        names = {Path(item.filename).name for item in members}
        if not members or "manifest.json" not in names:
            raise RuntimeError("Daily panel artifact is empty or has no manifest.json.")
        manifest = json.loads(bundle.read(next(item for item in members if Path(item.filename).name == "manifest.json")).decode("utf-8"))
        monthly = manifest.get("monthly_outputs")
        if not isinstance(monthly, list) or len(monthly) != 12:
            raise RuntimeError("Daily panel manifest must contain 12 monthly files.")
        required = {"manifest.json"}
        for entry in monthly:
            filename = entry.get("file") if isinstance(entry, dict) else None
            if not isinstance(filename, str) or Path(filename).name != filename:
                raise RuntimeError(f"Invalid monthly panel filename: {filename!r}")
            required.add(filename)
        if not required.issubset(names):
            raise RuntimeError(f"Daily panel artifact is missing files: {sorted(required - names)}")
        for item in members:
            relative = Path(item.filename)
            if relative.is_absolute() or ".." in relative.parts:
                raise RuntimeError(f"Unsafe daily panel artifact path: {item.filename!r}")
            target = destination / relative.name
            with bundle.open(item) as source, target.open("wb") as output:
                shutil.copyfileobj(source, output)
        return {
            "grid_cells": manifest.get("grid_cells"),
            "date_range": manifest.get("date_range"),
            "monthly_files": len(monthly),
            "panel_grid_ids": len(manifest.get("panel_grid_ids", [])),
            "snapshot_id": manifest.get("forecast_snapshot_id"),
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default="Muhammad-Rafif-Irfan/KarhutlaGuard")
    parser.add_argument("--spatial-run-id", type=int, required=True)
    parser.add_argument("--forecast-run-id", type=int, required=True)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/processed/2026-runtime"),
        help="Persistent directory used by KARHUTLAGUARD_SPATIAL_DATA_DIR.",
    )
    args = parser.parse_args()

    token = os.getenv("KARHUTLAGUARD_GITHUB_TOKEN") or os.getenv("GITHUB_TOKEN")
    if not token:
        parser.error("Set KARHUTLAGUARD_GITHUB_TOKEN to a token with Actions read access.")

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "KarhutlaGuard-runtime-installer",
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    forecasts_dir = args.output_dir / "forecasts"
    forecasts_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="karhutlaguard-artifacts-") as temp:
        temp_dir = Path(temp)
        grid_zip = temp_dir / "grid.zip"
        forecast_zip = temp_dir / "forecast.zip"
        panel_zip = temp_dir / "panel.zip"
        grid_tmp = temp_dir / "indonesia_grid_5km.gpkg"
        forecast_tmp = temp_dir / "latest.json"

        with httpx.Client(headers=headers, timeout=httpx.Timeout(120.0, connect=30.0)) as client:
            grid_id = artifact_id(client, args.repo, args.spatial_run_id, GRID_ARTIFACT)
            forecast_id = artifact_id(client, args.repo, args.forecast_run_id, FORECAST_ARTIFACT)
            panel_id = artifact_id(client, args.repo, args.spatial_run_id, PANEL_ARTIFACT)
            print(f"Downloading {GRID_ARTIFACT} (artifact {grid_id})")
            download_artifact(client, args.repo, grid_id, grid_zip)
            print(f"Downloading {FORECAST_ARTIFACT} (artifact {forecast_id})")
            download_artifact(client, args.repo, forecast_id, forecast_zip)
            print(f"Downloading {PANEL_ARTIFACT} (artifact {panel_id})")
            download_artifact(client, args.repo, panel_id, panel_zip)

        extract_unique_member(grid_zip, "indonesia_grid_5km.gpkg", grid_tmp)
        extract_unique_member(forecast_zip, "latest.json", forecast_tmp)

        snapshot = json.loads(forecast_tmp.read_text(encoding="utf-8"))
        required = {"schema_version", "snapshot_id", "model_version", "predictions", "horizons"}
        if not isinstance(snapshot, dict) or not required.issubset(snapshot):
            raise RuntimeError("The downloaded forecast snapshot has an invalid schema.")
        if snapshot["schema_version"] != 1 or not isinstance(snapshot["predictions"], list):
            raise RuntimeError("The downloaded forecast snapshot uses an unsupported schema.")
        if not snapshot["predictions"]:
            raise RuntimeError("The downloaded forecast snapshot contains no predictions.")

        panel_staged = temp_dir / "model_dataset"
        panel_report = extract_panel_artifact(panel_zip, panel_staged)
        grid_target = args.output_dir / "indonesia_grid_5km.gpkg"
        forecast_target = forecasts_dir / "latest.json"
        grid_staged = args.output_dir / ".indonesia_grid_5km.gpkg.tmp"
        forecast_staged = forecasts_dir / ".latest.json.tmp"
        shutil.copyfile(grid_tmp, grid_staged)
        shutil.copyfile(forecast_tmp, forecast_staged)
        os.replace(grid_staged, grid_target)
        os.replace(forecast_staged, forecast_target)
        # /tmp and the Render persistent disk can be different filesystems.
        # Stage the extracted panel on the target filesystem before atomic directory swap.
        panel_target = args.output_dir / "model_dataset"
        panel_stage_dir = Path(tempfile.mkdtemp(prefix=".model_dataset.install-", dir=args.output_dir))
        panel_same_fs = panel_stage_dir / "model_dataset"
        panel_backup = args.output_dir / ".model_dataset.previous"
        try:
            shutil.copytree(panel_staged, panel_same_fs)
            if panel_backup.exists():
                shutil.rmtree(panel_backup)
            if panel_target.exists():
                os.replace(panel_target, panel_backup)
            try:
                os.replace(panel_same_fs, panel_target)
            except Exception:
                if panel_backup.exists() and not panel_target.exists():
                    os.replace(panel_backup, panel_target)
                raise
            if panel_backup.exists():
                shutil.rmtree(panel_backup)
        finally:
            shutil.rmtree(panel_stage_dir, ignore_errors=True)

    print(json.dumps({
        "status": "installed_research_preview",
        "output_dir": str(args.output_dir.resolve()),
        "grid_file": str((args.output_dir / "indonesia_grid_5km.gpkg").resolve()),
        "forecast_file": str((args.output_dir / "forecasts" / "latest.json").resolve()),
        "daily_panel": panel_report,
        "origin_date": snapshot.get("origin_date"),
        "grid_count": snapshot.get("grid_count"),
        "prediction_count": snapshot.get("prediction_count"),
        "operational": False,
    }, indent=2))


if __name__ == "__main__":
    main()
