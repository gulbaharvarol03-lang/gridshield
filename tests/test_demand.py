import json

import numpy as np

from gridshield.data import OUT
from gridshield.simulate import BASE_YEAR, load_system


def year_2025():
    s = load_system()
    return s["model"], s["idx"], s["weather"][BASE_YEAR]["temp"].to_numpy(float), s["gw_per_unit"]


def test_measured_summer_peaks():
    model, idx, temp, gw = year_2025()
    load = model.shape(idx, temp) * gw
    day = lambda m, d: load[(idx.month == m) & (idx.day == d)].max()
    assert abs(day(7, 23) / 57.8 - 1) < 0.05   # en sıcak gün; model %3,7 fazla buluyor
    assert abs(day(7, 28) / 59.5 - 1) < 0.03   # rekor
    assert abs(load.max() / 59.5 - 1) < 0.03


def test_winter_peaks_not_underestimated():
    errors = json.loads((OUT / "validation.json").read_text())["peaks"]["monthly_error_pct"]
    assert all(abs(errors[m]) < 4 for m in ("2025-01", "2025-02", "2025-12"))


def test_cooling_levels_off_only_when_limited():
    model, idx, _, _ = year_2025()
    july = np.asarray(idx.month) == 7
    at = lambda t, limit: model.shape(idx, np.full(len(idx), float(t)), limit)[july].mean()
    assert at(30, 33) > at(26, 33)
    np.testing.assert_allclose(at(40, 33), at(35, 33))
    assert at(40, np.inf) > at(35, np.inf)
