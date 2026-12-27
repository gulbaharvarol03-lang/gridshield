import numpy as np
import pytest

from gridshield.measures import FIELDS, MIX, add, compare
from gridshield.scenarios import COMBINED
from gridshield.simulate import Scenario, run, run_response

FAST = dict(draws=1, weather_years=(2010, 2025))


def test_response_respects_power_and_daily_energy():
    deficit = np.zeros((1, 48))
    deficit[0, 8:20] = 5  # ilk gün 12 saat açık
    deficit[0, 30] = 1
    out = run_response(deficit, power=2, hours=4)
    assert out.max() <= 2 and (out <= deficit).all()
    assert out[0, :24].sum() == pytest.approx(8) and out[0, 24:].sum() == pytest.approx(1)


def test_compare_equals_separate_runs():
    """Ortak hazırlık ve paralel hesap, tek tek koşmakla aynı sonucu vermeli."""
    before, table = compare(COMBINED, sizes=(5,), **FAST)
    assert before == pytest.approx(run(COMBINED, **FAST).unserved.sum(axis=1).mean())
    for row in table.itertuples():
        alone = run(add(COMBINED, row.onlem, 5), **FAST).unserved.sum(axis=1).mean()
        assert row.acik_gwh == pytest.approx(alone), row.onlem


def test_more_capacity_never_hurts():
    before, table = compare(COMBINED, sizes=(2, 10), **FAST)
    t = table.pivot(index="onlem", columns="gw", values="acik_gwh")
    assert (t[2] <= before).all() and (t[10] <= t[2]).all()


def test_mix_adds_the_same_total_power():
    sc = add(Scenario(battery_gw=3), MIX, 8)
    assert sc.battery_gw == 5 and sum(getattr(sc, f) for f in FIELDS.values()) == 3 + 8
