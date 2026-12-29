"""Saatlik arz-talep dengesi: hava yılları x hidrolik yıllar x santral arızaları.

Sistem tek bara kabul edilir (iletim kısıtı yok). Varsayımlar docs/YONTEM.md içindedir.
"""
import json
from dataclasses import dataclass, replace
from functools import lru_cache

import numpy as np
import pandas as pd

from .data import OUT
from .demand import FEEL_LIMIT, DemandModel, load_inputs, local_index, year_slice
from .supply import WIND_POINTS, hydro_months, solar_cf, wind_cf

BASE_YEAR = 2025
WEATHER_YEARS = tuple(range(2006, 2026))

# Proje varsayımları (GW ve oran)
IMPORT_GW = 1.35          # 2025'te işletmedeki ithalat kapasitesi (Ember)
UNIT_GW = {"coal": 0.35, "gas": 0.40}
FORCED_OUTAGE = {"coal": 0.10, "gas": 0.06}
REPAIR_HOURS = {"coal": 72, "gas": 48}
TECH_LIMIT = {"coal": 0.90, "gas": 0.90}      # sürekli ulaşılabilen güç / kurulu güç
MAINTENANCE = {"coal": 0.12, "gas": 0.12}     # ilkbahar-sonbahar bakım tepe payı
HEAT_DERATE = {"coal": (20, 0.002), "gas": (15, 0.006)}  # eşik °C, °C başına kayıp
HYDRO_MAX = 0.75          # aynı anda kullanılabilen hidrolik güç payı
HYDRO_MIN = 0.25          # haftalık enerjinin nehir tipi (kaydırılamayan) payı
TIGHT_MARGIN = 0.05       # yedek talebin %5'inin altına inerse saat "gergin" sayılır


@dataclass(frozen=True)
class Scenario:
    name: str = "Bugünkü sistem"
    # Yıl boyu geçerli
    demand_growth: float = 0.0     # oran
    flat_load_gw: float = 0.0      # veri merkezi gibi sabit yük
    warming: float = 0.0           # °C
    hydro: float = 1.0             # su geliri çarpanı
    solar_add_gw: float = 0.0
    wind_add_gw: float = 0.0
    battery_gw: float = 0.0
    battery_hours: float = 4.0
    demand_response_gw: float = 0.0
    demand_response_hours: float = 4.0   # günde tam güçle en çok
    # Yalnızca olay penceresinde geçerli
    event_start: str = "07-15"     # ay-gün
    event_days: int = 14
    event_temp: float = 0.0        # °C
    event_wind: float = 1.0
    event_sun: float = 1.0
    gas_loss: float = 0.0
    coal_loss: float = 0.0
    import_loss: float = 0.0
    cooling_limit: bool = True     # aşırı sıcakta klima talebi sınıra dayanır mı


@dataclass
class Result:
    scenario: Scenario
    index: pd.DatetimeIndex
    weather_year: np.ndarray       # deneme başına
    series: dict                   # ad -> (deneme, saat) GW

    @property
    def unserved(self):
        return self.series["unserved"]

    def trials(self):
        """Deneme başına yıllık göstergeler."""
        u, d = self.unserved, self.series["demand"]
        short = u > 1e-6
        return pd.DataFrame({
            "hava_yili": self.weather_year,
            "kesinti_gwh": u.sum(axis=1),
            "kesinti_saati": short.sum(axis=1),
            "en_buyuk_acik_gw": u.max(axis=1),
            "en_uzun_kesinti_saat": [longest_run(s) for s in short],
            "gergin_saat": (self.series["margin"] < TIGHT_MARGIN * d).sum(axis=1),
            "zirve_talep_gw": d.max(axis=1),
            "talep_twh": d.sum(axis=1) / 1000,
        })

    def summary(self):
        t = self.trials()
        return {
            "kesinti_olasiligi": float((t.kesinti_saati > 0).mean()),
            "ort_kesinti_gwh": float(t.kesinti_gwh.mean()),
            "p95_kesinti_gwh": float(t.kesinti_gwh.quantile(0.95)),
            "ort_kesinti_saati": float(t.kesinti_saati.mean()),
            "en_buyuk_acik_gw": float(t.en_buyuk_acik_gw.max()),
            "en_uzun_kesinti_saat": int(t.en_uzun_kesinti_saat.max()),
            "ort_gergin_saat": float(t.gergin_saat.mean()),
            "ort_zirve_talep_gw": float(t.zirve_talep_gw.mean()),
            "karsilanan_talep_pct": float(100 * (1 - t.kesinti_gwh.sum() / (t.talep_twh.sum() * 1000))),
        }


def longest_run(flags):
    edges = np.flatnonzero(np.diff(np.concatenate([[0], np.asarray(flags, int), [0]])))
    return int((edges[1::2] - edges[::2]).max()) if len(edges) else 0


@lru_cache(maxsize=1)
def load_system():
    weather, monthly, yearly = load_inputs()
    p = json.loads((OUT / "params.json").read_text())
    v = json.loads((OUT / "validation.json").read_text())
    model = DemandModel(p["demand_coef"], p["k_cool"], p["k_heat"], p["swing"])
    idx = local_index(BASE_YEAR)
    slices = {y: year_slice(weather, y) for y in WEATHER_YEARS}
    base = model.shape(idx, slices[BASE_YEAR]["temp"].to_numpy(float))
    cap = yearly.loc[BASE_YEAR]
    # Ember'de jeotermal kapasitesi eksik göründüğünden sabit üretim aylık enerjiden alınır
    days = pd.Series(idx.days_in_month, index=idx.month).groupby(level=0).first()
    firm = monthly.loc[str(BASE_YEAR), ["Bioenergy", "Other renewables"]].sum(axis=1)
    return {
        "idx": idx, "weather": slices, "model": model, "cap": cap, "monthly": monthly,
        "gw_per_unit": cap["demand_twh"] * 1000 / base.sum(),
        "wind_p": p["wind"], "solar_p": p["solar"],
        # Sınama döneminde (2024-2025) ölçülen fazla tahmin düzeltilir
        "wind_fix": 1 / (1 + v["wind_2024_2025"]["total_bias_pct"] / 100),
        "solar_fix": 1 / (1 + v["solar_2024_2025"]["total_bias_pct"] / 100),
        "hydro": hydro_months(monthly),
        "firm": (firm.to_numpy() * 1000 / (days.to_numpy() * 24))[idx.month - 1],
    }


def event_mask(sc, idx):
    start = pd.Timestamp(f"{BASE_YEAR}-{sc.event_start}")
    # Yıl sonunu aşan olay ocak ayına sarar
    hours = ((idx - start) // pd.Timedelta(hours=1)).to_numpy() % len(idx)
    return hours < sc.event_days * 24


@lru_cache(maxsize=4)
def outages(trials, seed, coal_units, gas_units):
    """Birim sayısına göre iki durumlu (çalışır/arızalı) Markov zinciri; arızalı pay döner."""
    rng = np.random.default_rng(seed)
    out = {}
    for fuel, n in (("coal", coal_units), ("gas", gas_units)):
        q, repair = FORCED_OUTAGE[fuel], 1 / REPAIR_HOURS[fuel]
        fail = repair * q / (1 - q)
        down = rng.binomial(n, q, trials)
        path = np.empty((trials, 8760), dtype=np.float32)
        for h in range(8760):
            down = down - rng.binomial(down, repair) + rng.binomial(n - down, fail)
            path[:, h] = down / n
        out[fuel] = path
    return out


def thermal_available(fuel, cap_gw, temp, idx, outage, loss):
    # Bakım nisan ve ekimde en yüksek, ocak ve temmuzda sıfır
    maint = MAINTENANCE[fuel] * np.sin(2 * np.pi * (np.asarray(idx.day_of_year) - 15) / 365) ** 2
    start, slope = HEAT_DERATE[fuel]
    derate = 1 - slope * np.maximum(temp - start, 0)
    return cap_gw * TECH_LIMIT[fuel] * (1 - maint) * derate * (1 - outage) * (1 - loss)


def dispatch_hydro(residual, energy_gw, max_gw):
    """Her hafta su enerjisini kalan talebin en yüksek saatlerine dağıtır (tepe tıraşlama)."""
    out = np.empty_like(residual)
    edges = list(range(0, 8760 - 168, 168)) + [8760]
    for a, b in zip(edges[:-1], edges[1:]):
        r = residual[:, a:b]
        low = np.minimum(HYDRO_MIN * energy_gw[:, a:b], max_gw)
        target = np.minimum(energy_gw[:, a:b].sum(axis=1), max_gw * (b - a))
        lo, hi = r.min(axis=1) - max_gw, r.max(axis=1)
        for _ in range(40):
            mid = (lo + hi) / 2
            used = np.clip(r - mid[:, None], low, max_gw).sum(axis=1)
            lo, hi = np.where(used > target, mid, lo), np.where(used > target, hi, mid)
        out[:, a:b] = np.clip(r - hi[:, None], low, max_gw)
    return out


def run_battery(deficit, surplus, power, hours, efficiency=0.88):
    """Açıkta boşalır, fazla kapasite varken dolar. (deşarj, şarj) döner."""
    dis, chg = np.zeros_like(deficit), np.zeros_like(deficit)
    if power <= 0:
        return dis, chg
    size = power * hours
    soc = np.full(len(deficit), size)
    for h in range(deficit.shape[1]):
        d = np.minimum(np.minimum(deficit[:, h], power), soc)
        c = np.where(d > 0, 0, np.minimum(np.minimum(surplus[:, h], power), (size - soc) / efficiency))
        soc = soc - d + c * efficiency
        dis[:, h], chg[:, h] = d, c
    return dis, chg


def run_response(deficit, power, hours):
    """Talep azaltma: günde en çok power * hours enerji, günün ilk açık saatinden başlayarak."""
    d = np.minimum(deficit, power).reshape(len(deficit), -1, 24)
    before = np.cumsum(d, axis=2) - d
    return np.clip(power * hours - before, 0, d).reshape(deficit.shape)


def prepare(sc, draws=5, seed=7, weather_years=WEATHER_YEARS, hydro_year=None):
    """Senaryonun önlemlerden etkilenmeyen kısmı: talep, hava, su ve santral arızaları."""
    s = load_system()
    idx, cap = s["idx"], s["cap"]
    event = event_mask(sc, idx)
    doy = np.asarray(idx.day_of_year)

    demand, wind, solar, temps = [], [], [], []
    for y in weather_years:
        w = s["weather"][y]
        temp = w["temp"].to_numpy(float) + sc.warming + sc.event_temp * event
        limit = FEEL_LIMIT if sc.cooling_limit else np.inf
        shape = s["model"].shape(idx, temp, limit) * s["gw_per_unit"]
        demand.append(shape * (1 + sc.demand_growth) + sc.flat_load_gw)
        wcf = wind_cf(s["wind_p"], w[[f"wind_{n}" for n in WIND_POINTS]].to_numpy(float))
        wind.append(s["wind_fix"] * wcf * np.where(event, sc.event_wind, 1))
        solar.append(s["solar_fix"] * solar_cf(s["solar_p"], w["sun"].to_numpy(float), doy)
                     * np.where(event, sc.event_sun, 1))  # GW başına üretim
        temps.append(temp)
    rep = lambda a: np.repeat(np.array(a), draws, axis=0)
    demand, wind, solar, temp = map(rep, (demand, wind, solar, temps))
    n = len(demand)

    hy = s["hydro"]
    years = (np.random.default_rng(seed + 1).choice(hy.index, n) if hydro_year is None
             else np.full(n, hydro_year))
    inflow = hy.loc[years].to_numpy()[:, idx.month - 1] * sc.hydro

    down = outages(n, seed, round(cap["Coal"] / UNIT_GW["coal"]), round(cap["Gas"] / UNIT_GW["gas"]))
    coal_av = thermal_available("coal", cap["Coal"], temp, idx, down["coal"], sc.coal_loss * event)
    gas_av = thermal_available("gas", cap["Gas"], temp, idx, down["gas"], sc.gas_loss * event)
    imp_av = IMPORT_GW * (1 - sc.import_loss * event)

    return {"demand": demand, "wind_cf": wind, "solar_cf": solar, "inflow": inflow,
            "coal": coal_av, "gas": gas_av, "import": imp_av,
            "firm": np.broadcast_to(s["firm"], demand.shape),
            "weather_year": np.repeat(weather_years, draws), "hydro": {}}


def solve(ctx, sc):
    """Hazırlanmış koşullarda saatlik dengeyi kurar. `sc` yalnızca önlemlerde farklı olabilir."""
    s = load_system()
    cap, demand, firm = s["cap"], ctx["demand"], ctx["firm"]
    coal_av, gas_av, imp_av = ctx["coal"], ctx["gas"], ctx["import"]
    wind = (cap["Wind"] + sc.wind_add_gw) * ctx["wind_cf"]
    solar = (cap["Solar"] + sc.solar_add_gw) * ctx["solar_cf"]
    residual = demand - wind - solar - firm
    # Batarya ve talep azaltma su planını değiştirmez; aynı rüzgâr ve güneşte yeniden hesaplanmaz
    key = (sc.wind_add_gw, sc.solar_add_gw)
    if key not in ctx["hydro"]:
        ctx["hydro"][key] = dispatch_hydro(residual, ctx["inflow"], HYDRO_MAX * cap["Hydro"])
    hydro = ctx["hydro"][key]

    need = residual - hydro
    margin = coal_av + gas_av + imp_av - need
    dis, chg = run_battery(np.maximum(-margin, 0), np.maximum(margin, 0),
                           sc.battery_gw, sc.battery_hours)
    left = np.maximum(need + chg, 0) - dis
    out = {}
    for name, avail in (("coal", coal_av), ("gas", gas_av), ("import", imp_av)):
        out[name] = np.minimum(left, avail)
        left = left - out[name]
    out["response"] = run_response(left, sc.demand_response_gw, sc.demand_response_hours)
    left = left - out["response"]
    left[left < 1e-9] = 0
    return Result(sc, s["idx"], ctx["weather_year"], {
        "demand": demand, "firm": firm, "hydro": hydro, "wind": wind, "solar": solar, **out,
        "battery": dis, "charge": chg, "curtailed": np.maximum(-need - chg, 0),
        "margin": margin + dis - chg, "unserved": left})


def run(sc=Scenario(), **options):
    """Her hava yılı `draws` kez denenir. Aynı tohum senaryoları aynı şansla karşılaştırır."""
    return solve(prepare(sc, **options), sc)


def backtest(draws=10):
    """2025'in gerçek havası ve suyu ile koşup kömür+gaz üretimini Ember ile kıyaslar."""
    r = run(draws=draws, weather_years=(BASE_YEAR,), hydro_year=BASE_YEAR)
    m = load_system()["monthly"].loc[str(BASE_YEAR)]
    month = np.asarray(r.index.month)
    mean = {k: pd.Series(v.mean(axis=0)).groupby(month).sum() / 1000 for k, v in r.series.items()}
    return r, pd.DataFrame({
        "model_termik": mean["coal"] + mean["gas"], "ember_termik": (m["Coal"] + m["Gas"]).to_numpy(),
        "model_komur": mean["coal"], "ember_komur": m["Coal"].to_numpy(),
        "model_ruzgar": mean["wind"], "ember_ruzgar": m["Wind"].to_numpy(),
        "model_gunes": mean["solar"], "ember_gunes": m["Solar"].to_numpy()})


def with_changes(sc, **changes):
    return replace(sc, **changes)
