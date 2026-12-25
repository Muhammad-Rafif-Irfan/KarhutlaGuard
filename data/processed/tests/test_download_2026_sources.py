import zipfile

import numpy as np
import pandas as pd
import xarray as xr

from data.processed.download_2026_sources import normalise_cds_netcdf


def test_normalise_cds_zip_with_split_era5_variables(tmp_path):
    time = pd.date_range("2026-10-01", periods=2, freq="12h")
    coords = {
        "valid_time": time,
        "latitude": [1.0, 0.0],
        "longitude": [100.0, 101.0],
    }
    soil = xr.Dataset(
        {"swvl1": (("valid_time", "latitude", "longitude"), np.ones((2, 2, 2), dtype="float32"))},
        coords={**coords, "expver": 1},
    )
    meteo = xr.Dataset(
        {
            "t2m": (("valid_time", "latitude", "longitude"), np.full((2, 2, 2), 300.0, dtype="float32")),
            "tp": (("valid_time", "latitude", "longitude"), np.zeros((2, 2, 2), dtype="float32")),
        },
        coords={**coords, "expver": 5},
    )
    soil["swvl1"].attrs["units"] = "m3 m-3"
    meteo["t2m"].attrs["units"] = "K"
    meteo["tp"].attrs["units"] = "m"

    soil_path = tmp_path / "part_soil.nc"
    meteo_path = tmp_path / "part_meteo.nc"
    soil.to_netcdf(soil_path, engine="netcdf4")
    meteo.to_netcdf(meteo_path, engine="netcdf4")
    archive_path = tmp_path / "era5land_2026-10.nc"
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.write(soil_path, "data_0.nc")
        archive.write(meteo_path, "data_1.nc")

    normalise_cds_netcdf(archive_path)

    with xr.open_dataset(archive_path) as result:
        assert {"t2m", "tp", "swvl1"} <= set(result.data_vars)
        assert result.sizes["valid_time"] == 2\n        assert result["expver"].item() == 1
