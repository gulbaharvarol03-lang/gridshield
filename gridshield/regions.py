"""Yedi bölgeli kırılganlık hesabı: elektrik var mı, varsa hatlar taşıyabiliyor mu?

Ulusal modelin saatlik sonucu bölgelere paylaştırılır. Her saatte en az açık, en büyük akış - en küçük
kesit teoremiyle bulunur: açık = maks_S [talep(S) - üretim(S) - S'yi dışarıya bağlayan hatlar].
Yedi bölgenin 127 alt kümesi tek tek denendiği için sonuç kesindir, yaklaşık değildir.
"""
import json
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd
from scipy.optimize import linprog

from .data import OUT
from .simulate import event_mask, prepare, solve

LINE_USE = 0.7  # hatların güvenle kullanılabilen payı (bir hat devre dışı kalabilir diye)
# Proje varsayımları: güneş, data.py'deki noktalarla aynı; ithalat Avrupa (0,65 GW) ve doğu komşuları
SOLAR = {"Ege": 0.15, "Akdeniz": 0.15, "İç Anadolu": 0.50, "Güneydoğu Anadolu": 0.20}
IMPORT = {"Marmara": 0.48, "Karadeniz": 0.52}
GEOTHERMAL_SHARE = 0.55  # sabit üretimin jeotermal kısmı (Ember 2025); Ege'de. Kalanı biyokütle, talep oranında


@lru_cache(maxsize=1)
def load_regions():
    d = json.loads((OUT / "regions.json").read_text(encoding="utf-8"))
    names = d["regions"]
    vec = lambda m: np.array([m.get(n, 0.0) for n in names])
    k = len(names)
    member = np.array([[s >> i & 1 for i in range(k)] for s in range(1, 2 ** k)], dtype=float)  # 127 x 7
    cut = sum(gw * (member[:, a] != member[:, b]) for a, b, gw in d["corridors"])
    share = {f: np.array(d[f]) / sum(d[f]) for f in ("coal", "gas", "hydro", "wind")}
    demand = np.array(d["demand"])
    return {"names": names, "centre": np.array(d["centre"]), "corridors": d["corridors"], "member": member,
            "cut": cut, "demand": demand / demand.sum(axis=2, keepdims=True),
            "share": {**share, "solar": vec(SOLAR), "import": vec(IMPORT)}, "ege": vec({"Ege": 1.0})}


@dataclass
class RegionalResult:
    names: list
    unserved: np.ndarray    # deneme x bölge, GWh/yıl
    hours: np.ndarray       # deneme x bölge, açık veren saat
    reserve: np.ndarray     # deneme x bölge, yılın en dar saatinde yedek / talep
    national_gwh: float     # aynı koşulda hat sınırı olmasaydı ortalama açık
    worst: dict             # en zor saat: zaman, bölge dengesi, hat akışları

    def table(self):
        return pd.DataFrame({"bolge": self.names, "acik_gwh": self.unserved.mean(axis=0),
                             "acik_saat": self.hours.mean(axis=0),
                             "olasilik": (self.unserved > 1e-6).mean(axis=0),
                             "yedek_pct": 100 * self.reserve.mean(axis=0)})


def balance(ctx, res, sc, trial, lost_region=None, lost_share=0.0):
    """Bir denemenin saat x bölge talebi ve kullanılabilir üretimi (GW)."""
    g = load_regions()
    s, share, idx = res.series, g["share"], res.index
    split = g["demand"][np.asarray(idx.month) - 1, np.asarray(idx.hour)]
    demand = s["demand"][trial, :, None] * split
    plants = sum(ctx[f][trial, :, None] * share[f] for f in ("coal", "gas"))
    if lost_region:
        hit = event_mask(sc, idx)[:, None] * (np.array(g["names"]) == lost_region)
        plants = plants * (1 - lost_share * hit)
    firm = s["firm"][trial, :, None] * (GEOTHERMAL_SHARE * g["ege"] + (1 - GEOTHERMAL_SHARE) * split)
    # Batarya ve talep azaltmanın ulusal katkısı tüketim oranında dağılır
    flexible = (s["battery"] + s["response"])[trial, :, None] * split
    supply = plants + firm + flexible + np.broadcast_to(ctx["import"], idx.shape)[:, None] * share["import"]
    supply = supply + sum(s[f][trial, :, None] * share[f] for f in ("hydro", "wind", "solar"))
    return demand, supply


def shortage(demand, supply, line_use):
    """Saatlik toplam açık ve bölge payları. Açık, darboğazın gerisindeki bölgelere tüketim oranında yazılır."""
    g = load_regions()
    gap = (demand - supply) @ g["member"].T - line_use * g["cut"]
    worst = gap.argmax(axis=1)
    total = np.maximum(gap[np.arange(len(gap)), worst], 0)
    total[total < 1e-9] = 0
    inside = demand * g["member"][worst]
    return total, total[:, None] * inside / inside.sum(axis=1, keepdims=True)


def flows(demand, supply, line_use):
    """Tek saat için en az açıkla, en az taşımayla hat akışları (GW; artı işaret a -> b)."""
    g = load_regions()
    k, lines = len(demand), g["corridors"]
    m = len(lines)
    eq = np.zeros((k, 2 * m + 2 * k))  # ileri akış, geri akış, üretim, açık
    for j, (a, b, _) in enumerate(lines):
        eq[a, j], eq[b, j], eq[a, m + j], eq[b, m + j] = -1, 1, 1, -1
    eq[:, 2 * m:2 * m + k] = eq[:, 2 * m + k:] = np.eye(k)
    limit = [(0, line_use * gw) for *_, gw in lines]
    sol = linprog(np.r_[np.full(2 * m, 0.001), np.zeros(k), np.ones(k)], A_eq=eq, b_eq=demand,
                  bounds=limit * 2 + [(0, x) for x in supply] + [(0, None)] * k)
    if not sol.success:
        raise RuntimeError(sol.message)
    return sol.x[:m] - sol.x[m:2 * m], sol.x[2 * m + k:]


def assess(sc, line_use=LINE_USE, lost_region=None, lost_share=0.0, **options):
    g = load_regions()
    ctx = prepare(sc, **options)
    res = solve(ctx, sc)
    n, k = len(res.weather_year), len(g["names"])
    unserved, hours, reserve, national = np.zeros((n, k)), np.zeros((n, k)), np.zeros((n, k)), np.zeros(n)
    lines_in = line_use * np.array([sum(gw for a, b, gw in g["corridors"] if r in (a, b)) for r in range(k)])
    best = (-np.inf, None, None)
    for i in range(n):
        demand, supply = balance(ctx, res, sc, i, lost_region, lost_share)
        total, by = shortage(demand, supply, line_use)
        unserved[i], hours[i] = by.sum(axis=0), (by > 1e-9).sum(axis=0)
        # Komşularda verecek elektrik olduğu varsayılır: bölgenin hat bakımından güvenliğini ölçer
        reserve[i] = ((supply + lines_in - demand) / demand).min(axis=0)
        short = demand.sum(axis=1) - supply.sum(axis=1)
        national[i] = np.maximum(short, 0).sum()
        score = total if total.max() > 0 else short - 1e3  # açık yoksa yedeğin en az olduğu saat
        h = int(score.argmax())
        if score[h] > best[0]:
            best = (score[h], (i, h), (demand[h], supply[h], total[h]))
    (i, h), (demand, supply, total) = best[1:]
    flow, _ = flows(demand, supply, line_use)
    worst = {"time": res.index[h], "weather_year": int(res.weather_year[i]), "shortage_gw": float(total),
             "demand": demand, "supply": supply, "flow": flow,
             "limit": np.array([line_use * gw for *_, gw in g["corridors"]])}
    return RegionalResult(g["names"], unserved, hours, reserve, float(national.mean()), worst)
