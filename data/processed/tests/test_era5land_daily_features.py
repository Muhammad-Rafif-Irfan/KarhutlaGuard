import numpy as np
import pandas as pd
import pytest

from data.processed.build_era5land_daily_features import (
    convert_era5land_values,
    precipitation_day_for_timestamp,
)


def test_era5land_00utc_precipitation_is_assigned_to_previous_day():
    assert precipitation_day_for_timestamp("2024-01-02 00:00") == pd.Timestamp("2024-01-01")


def test_precipitation_rejects_non_midnight_timestamp():
    with pytest.raises(ValueError, match="00:00 UTC"):
        precipitation_day_for_timestamp("2024-01-02 12:00")


def test_temperature_kelvin_converts_to_celsius():
    values, unit = convert_era5land_values("t2m", np.array([273.15, 300.0]), "K")
    assert unit == "degC"
    assert values.tolist() == pytest.approx([0.0, 26.85])


def test_precipitation_metres_converts_to_millimetres():
    values, unit = convert_era5land_values("tp", np.array([0.001, 0.025]), "m")
    assert unit == "mm"
    assert values.tolist() == pytest.approx([1.0, 25.0])


def test_soil_water_is_not_scaled():
    values, unit = convert_era5land_values("swvl1", np.array([0.2]), "m3 m-3")
    assert unit == "m3 m-3"
    assert values.tolist() == pytest.approx([0.2])


def test_unknown_units_are_rejected():
    with pytest.raises(ValueError, match="Unsupported tp units"):
        convert_era5land_values("tp", np.array([1.0]), "kg m-2 s-1")
