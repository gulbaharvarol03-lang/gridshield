import numpy as np
import pytest

from gridshield.scenarios import COMBINED, HEAT, PRESETS
from gridshield.simulate import (Scenario, backtest, dispatch_hydro, event_mask, load_system,
                                 longest_run, run, run_battery, with_changes)

FAST = dict(draws=1, weather_years=(2010, 2021, 2025))


@pytest.mark.parametrize("sc", [Scenario(), COMBINED, PRESETS["Birleşik kriz + önlemler"],
                                Scenario(solar_add_gw=150, battery_gw=20)])
def test_energy_balance_every_hour(sc):
    s = run(sc, **FAST).series
    supply = sum(s[k] for k in ("firm", "hydro", "wind", "solar", "coal", "gas", "import", "response", "battery"))
    np.testing.assert_allclose(supply + s["unserved"], s["demand"] + s["charge"] + s["curtailed"], atol=1e-6)
    assert all((v >= -1e-9).all() for k, v in s.items() if k != "margin")


@pytest.mark.parametrize("worse", [dict(demand_growth=0.1), dict(gas_loss=0.6), dict(coal_loss=0.6),
                                   dict(hydro=0.5), dict(event_wind=0.1)])
def test_harsher_input_never_helps(worse):
    base = run(HEAT, **FAST).unserved.sum()
    assert run(with_changes(HEAT, **worse), **FAST).unserved.sum() >= base - 1e-6


@pytest.mark.parametrize("fix", [dict(battery_gw=10), dict(demand_response_gw=3), dict(solar_add_gw=20)])
def test_measures_reduce_shortage(fix):
    assert run(with_changes(COMBINED, **fix), **FAST).unserved.sum() < run(COMBINED, **FAST).unserved.sum()


def test_same_seed_same_result():
    assert np.array_equal(run(HEAT, **FAST).unserved, run(HEAT, **FAST).unserved)


def test_hydro_uses_exact_energy_and_respects_limits():
    rng = np.random.default_rng(0)
    out = dispatch_hydro(rng.uniform(10, 50, (2, 8760)), np.full((2, 8760), 8.0), 24)
    np.testing.assert_allclose(out[:, :168].sum(axis=1), 8 * 168, rtol=1e-6)
    np.testing.assert_allclose(out.sum(axis=1), 8 * 8760, rtol=1e-6)
    assert out.max() <= 24 + 1e-9 and out.min() >= 2 - 1e-9


def test_battery_cannot_exceed_power_or_energy():
    deficit = np.zeros((1, 48))
    deficit[0, 10:20] = 5
    surplus = np.where(deficit > 0, 0, 5.0)
    dis, chg = run_battery(deficit, surplus, power=2, hours=4)
    assert dis.max() <= 2 and dis.sum() == pytest.approx(8)
    assert chg.sum() * 0.88 == pytest.approx(8)


def test_event_wraps_year_end():
    idx = load_system()["idx"]
    mask = event_mask(Scenario(event_start="12-25", event_days=14), idx)
    assert mask.sum() == 14 * 24 and mask[0] and mask[-1]


def test_longest_run():
    assert longest_run([0, 1, 1, 0, 1, 1, 1]) == 3 and longest_run([0, 0]) == 0


def test_backtest_2025_matches_reality():
    r, table = backtest(draws=5)
    assert r.unserved.sum() == 0  # 2025'te arz yetersizliği kaynaklı ulusal kesinti beklenmez
    assert table.model_termik.sum() == pytest.approx(table.ember_termik.sum(), rel=0.05)
