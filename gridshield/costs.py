"""Eşit bütçe: aynı yıllık parayla hangi önlem açığı ne kadar azaltır?

Kaynaklar ve varsayımlar docs/YONTEM.md içindedir. Maliyetler tek değer değil, ucuz-pahalı aralığıdır.
"""
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from .simulate import prepare, solve, with_changes

BUDGETS = (100, 200, 500, 1000)   # milyon $/yıl
FINANCE = 0.08                    # yıllık finansman maliyeti (Ember)
OPEX = 0.02                       # yıllık bakım / yatırım (batarya: Ember; güneş ve rüzgâr: proje varsayımı)
TRY_PER_USD = 47.86               # Temmuz-Eylül 2026 ortalaması (TCMB)
# alan, ömür (yıl), (yatırım $/kW, bakım oranı): ucuz ve pahalı uç
BUILD = {
    "Güneş": ("solar_add_gw", 25, (420, 0.0), (667, OPEX)),          # Ember (bakım dahil); IRENA
    "Rüzgâr": ("wind_add_gw", 25, (976, OPEX), (1400, OPEX)),        # IRENA; Ember
    "Batarya": ("battery_gw", 20, (125, OPEX), (140, OPEX)),         # $/kWh. Ember; IRENA
}
RESPONSE = "Talep azaltma"
# TEİAŞ talep tarafı katılımı, Temmuz-Eylül 2026 şartnamesi
RESPONSE_GW = {"2026'da alınan": 0.8735, "TEİAŞ'ın alım üst sınırı": 4.5}
RESPONSE_FEE = 7000               # TL/MW, kritik saat başına
RESPONSE_CALL = (0, 1.5 * 4500)   # TL/MWh; çağrı ücreti: en az 0, en çok azami fiyat limitinin 1,5 katı
RESPONSE_DAYS = (20, 35)          # ödenen en az gün, çağrılabilen en çok gün
RESPONSE_HOURS = (18, 19, 20, 21)
HOLIDAYS = ("07-15", "08-30")
# Gaz: BOTAŞ santral tarifesi 1,6917 TL/kWh (vergiler hariç); santral verimi proje varsayımı
GAS_TRY_PER_KWH, GAS_EFFICIENCY = 1.69172932, 0.50
FUEL_USD_PER_MWH = GAS_TRY_PER_KWH * 1000 / TRY_PER_USD / GAS_EFFICIENCY


def annuity(rate, years):
    return rate / (1 - (1 + rate) ** -years)


def yearly_cost(name, battery_hours=4.0):
    """1 GW'ın yıllık maliyeti, milyon $: (ucuz, pahalı)."""
    _, life, *cases = BUILD[name]
    size = battery_hours if name == "Batarya" else 1
    return tuple(capex * size * (annuity(FINANCE, life) + opex) for capex, opex in cases)


def tender_response(unserved, idx, gw):
    """TEİAŞ hizmetinin karşıladığı açık: yazın 18-22 arası, pazar ve bayram hariç, en çok 35 gün.

    Günler açığın en büyük olduğu günlerden seçilir (kusursuz öngörü). (karşılanan, çağrılan gün) döner.
    """
    open_hours = (np.isin(idx.month, (7, 8, 9)) & np.isin(idx.hour, RESPONSE_HOURS) & (idx.day_of_week != 6)
                  & ~np.isin(idx.strftime("%m-%d"), HOLIDAYS))
    cut = (np.minimum(unserved, gw) * open_hours).reshape(len(unserved), -1, 24)
    daily = cut.sum(axis=2)
    rank = (-daily).argsort(axis=1, kind="stable").argsort(axis=1, kind="stable")
    called = (rank < RESPONSE_DAYS[1]) & (daily > 1e-9)
    return (cut * called[:, :, None]).reshape(unserved.shape), called.sum(axis=1)


def response_cost(gw, days, energy_gwh):
    """Milyon $/yıl: (ucuz, pahalı). Kapasite bedeli en az 20 gün için ödenir."""
    fixed = gw * 1000 * RESPONSE_FEE * len(RESPONSE_HOURS) * np.maximum(days, RESPONSE_DAYS[0]).mean()
    return tuple((fixed + call * energy_gwh * 1000) / TRY_PER_USD / 1e6 for call in RESPONSE_CALL)


def compare_budget(sc, budget, response_gw=RESPONSE_GW["2026'da alınan"], **options):
    """(eklemesiz açık, tablo). Her önlem için sütunlar ucuz (_iyi) ve pahalı (_kotu) maliyetle verilir."""
    ctx = prepare(sc, **options)
    base = solve(ctx, sc)
    mean = lambda a: float(a.sum(axis=1).mean())
    before, gas = mean(base.unserved), mean(base.series["gas"])
    pct = lambda gwh: 100 * (1 - gwh / before) if before > 0 else 0.0

    def build(job):
        name, cost = job
        gw = budget / cost
        r = solve(ctx, with_changes(sc, **{BUILD[name][0]: getattr(sc, BUILD[name][0]) + gw}))
        return gw, mean(r.unserved), (gas - mean(r.series["gas"])) * FUEL_USD_PER_MWH / 1000

    jobs = [(name, cost) for name in BUILD for cost in yearly_cost(name, sc.battery_hours)]
    with ThreadPoolExecutor(3) as pool:
        done = list(pool.map(build, jobs))
    rows = []
    for name, good, bad in zip(BUILD, done[::2], done[1::2]):
        rows.append({"onlem": name, "gw_iyi": good[0], "gw_kotu": bad[0], "acik_iyi": good[1], "acik_kotu": bad[1],
                     "yakit_iyi": good[2], "yakit_kotu": bad[2], "maliyet_iyi": budget, "maliyet_kotu": budget})

    worst = response_cost(1, np.array([RESPONSE_DAYS[1]]), 0)[0]
    gw = min(response_gw, budget / worst)
    met, days = tender_response(base.unserved, base.index, gw)
    left = before - mean(met)
    cheap, dear = response_cost(gw, days, mean(met))
    rows.append({"onlem": RESPONSE, "gw_iyi": gw, "gw_kotu": gw, "acik_iyi": left, "acik_kotu": left,
                 "yakit_iyi": 0.0, "yakit_kotu": 0.0, "maliyet_iyi": cheap, "maliyet_kotu": dear})
    t = pd.DataFrame(rows)
    return before, t.assign(azalma_iyi=t.acik_iyi.map(pct), azalma_kotu=t.acik_kotu.map(pct))
