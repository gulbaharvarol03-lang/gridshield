import numpy as np
import pytest

from gridshield.regions import assess, flows, load_regions, shortage
from gridshield.scenarios import COMBINED, HEAT
from gridshield.simulate import Scenario, run

FAST = dict(draws=1, weather_years=(2010, 2025))


def test_shares_and_corridors_are_valid():
    g = load_regions()
    assert len(g["names"]) == 7
    for name, s in g["share"].items():
        assert s.sum() == pytest.approx(1) and (s >= 0).all(), name
    np.testing.assert_allclose(g["demand"].sum(axis=2), 1)


def test_cut_formula_matches_linear_program():
    """Kapalı formül, doğrusal programla aynı en az açığı bulmalı."""
    rng = np.random.default_rng(1)
    demand, supply = rng.uniform(0, 20, (60, 7)), rng.uniform(0, 20, (60, 7))
    total, by = shortage(demand, supply, 0.5)
    lp = [flows(d, s, 0.5)[1].sum() for d, s in zip(demand, supply)]
    np.testing.assert_allclose(total, lp, atol=1e-6)
    np.testing.assert_allclose(by.sum(axis=1), total)
    assert (total > np.maximum((demand - supply).sum(axis=1), 0) + 0.1).any()  # hat sınırı gerçekten sınanıyor


def test_unlimited_lines_reproduce_national_model():
    r = assess(COMBINED, line_use=100, **FAST)
    assert r.unserved.sum(axis=1).mean() == pytest.approx(run(COMBINED, **FAST).unserved.sum(axis=1).mean())


def test_today_has_no_regional_shortage():
    assert assess(Scenario(), draws=1).unserved.sum() == 0


def test_losing_plants_or_lines_never_helps():
    base = assess(HEAT, **FAST).unserved.sum()
    lost = assess(HEAT, lost_region="Marmara", lost_share=0.75, **FAST)
    assert lost.unserved.sum() > base
    assert assess(HEAT, line_use=0.4, lost_region="Marmara", lost_share=0.75, **FAST).unserved.sum() >= lost.unserved.sum()
    assert lost.table().set_index("bolge").acik_gwh.idxmax() == "Marmara"
