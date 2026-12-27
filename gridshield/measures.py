"""Önlem karşılaştırma: aynı krizde, aynı güçte hangi önlem açığı ne kadar azaltır?"""
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from .simulate import prepare, solve, with_changes

SIZES = (2, 5, 10)  # GW
FIELDS = {"Batarya": "battery_gw", "Güneş": "solar_add_gw", "Rüzgâr": "wind_add_gw",
          "Talep azaltma": "demand_response_gw"}
MIX = "Karışım (dördü eşit)"


def add(sc, name, gw):
    """Senaryodaki mevcut önlemlerin üstüne `gw` kadar ekler."""
    fields = FIELDS.values() if name == MIX else (FIELDS[name],)
    return with_changes(sc, **{f: getattr(sc, f) + gw / len(fields) for f in fields})


def compare(sc, sizes=SIZES, **options):
    """(eklemesiz ortalama açık, her önlem ve güç için sonuç tablosu) döner."""
    ctx = prepare(sc, **options)
    before = solve(ctx, sc).unserved.sum(axis=1).mean()
    jobs = [(name, gw) for name in (*FIELDS, MIX) for gw in sizes]

    def one(job):
        u = solve(ctx, add(sc, *job)).unserved
        gwh = u.sum(axis=1)
        return {"onlem": job[0], "gw": job[1], "acik_gwh": gwh.mean(),
                "azalma_pct": 100 * (1 - gwh.mean() / before) if before > 0 else 0.0,
                "kesinti_olasiligi": (gwh > 1e-6).mean(), "maks_acik_gw": u.max()}

    with ThreadPoolExecutor(3) as pool:
        return before, pd.DataFrame(pool.map(one, jobs))
