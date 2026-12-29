import numpy as np
import pandas as pd
import pytest

from gridshield.costs import (BUILD, RESPONSE, annuity, compare_budget, response_cost, tender_response, yearly_cost)
from gridshield.scenarios import COMBINED, PRESETS
from gridshield.simulate import local_index, run, with_changes

FAST = dict(draws=1, weather_years=(2010, 2025))


def test_annuity_repays_the_loan():
    pay = annuity(0.08, 25)
    assert sum(pay / 1.08 ** t for t in range(1, 26)) == pytest.approx(1)


def test_cheap_case_is_cheaper_and_battery_scales_with_hours():
    for name in BUILD:
        cheap, dear = yearly_cost(name)
        assert 0 < cheap < dear, name
    assert yearly_cost("Batarya", 8)[0] == pytest.approx(2 * yearly_cost("Batarya", 4)[0])


def test_tender_response_keeps_the_contract():
    idx = local_index(2025)
    unserved = np.full((1, 8760), 3.0)  # yıl boyu açık: yalnızca izin verilen saatler karşılanmalı
    met, days = tender_response(unserved, idx, 2.0)
    used = idx[met[0] > 0]
    assert days[0] == 35 and len(used) == 35 * 4 and met.max() == 2.0
    assert set(used.month) <= {7, 8, 9} and set(used.hour) == {18, 19, 20, 21}
    assert 6 not in used.day_of_week and not {"07-15", "08-30"} & set(used.strftime("%m-%d"))


def test_response_uses_the_worst_days():
    idx = local_index(2025)
    unserved = np.zeros((1, 8760))
    evening = (idx.month == 7) & (idx.hour == 19)
    unserved[0, evening] = 1.0
    unserved[0, (idx.month == 9) & (idx.hour == 19)] = 0.5
    met, _ = tender_response(unserved, idx, 5.0)
    july = evening & (idx.day_of_week != 6) & (idx.strftime("%m-%d") != "07-15")
    assert (met[0, july] == 1).all()


def test_response_pays_at_least_twenty_days():
    # 1 GW x 7.000 TL/MW x 4 saat x 20 gün = 560 milyon TL
    assert response_cost(1, np.array([0]), 0)[0] == pytest.approx(560 / 47.86)
    cheap, dear = response_cost(1, np.array([35]), 100)
    assert cheap == pytest.approx(980 / 47.86) and dear > cheap


def test_budget_table_equals_a_direct_run():
    before, t = compare_budget(COMBINED, 500, **FAST)
    base = run(COMBINED, **FAST)
    assert before == pytest.approx(base.unserved.sum(axis=1).mean())
    sun = t.set_index("onlem").loc["Güneş"]
    alone = run(with_changes(COMBINED, solar_add_gw=COMBINED.solar_add_gw + 500 / yearly_cost("Güneş")[1]), **FAST)
    assert sun.acik_kotu == pytest.approx(alone.unserved.sum(axis=1).mean())
    assert (t.acik_iyi <= t.acik_kotu + 1e-9).all() and (t.acik_kotu <= before).all()
    assert (t.maliyet_kotu <= 500 + 1e-9).all()


def test_summer_contract_does_nothing_in_winter():
    before, t = compare_budget(PRESETS["Kış gaz kesintisi"], 200, **FAST)
    assert before > 0 and t.set_index("onlem").loc[RESPONSE].acik_iyi == pytest.approx(before)
