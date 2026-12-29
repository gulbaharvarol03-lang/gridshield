"""Modeli kurar, bağımsız dönemlerde sınar ve parametreleri kaydeder.

Çalıştırma: python -m gridshield.model
"""
import json

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

from .data import OUT
from .demand import HOURS, DemandModel, load_hourly_load, load_inputs, local_index, year_slice
from .supply import WIND_POINTS, fit_vre, monthly_capacity, solar_cf, wind_cf


# TEİAŞ aylık en yüksek anlık talep (MW) ve en yüksek günlük tüketim (MWh); İSO Enerji Masası bültenlerinden
PEAKS = {(2024, 6): (54764, 1105164), (2024, 8): (58169, 1168558), (2025, 1): (50364, 1025360),
         (2025, 2): (51760, 1070035), (2025, 3): (48938, 1018310), (2025, 4): (48363, 986627),
         (2025, 5): (45810, 954667), (2025, 6): (52618, 1093954), (2025, 7): (59496, 1239199),
         (2025, 8): (56995, 1191270), (2025, 9): (53433, 1113526), (2025, 10): (45295, 931571),
         (2025, 11): (47694, 969163), (2025, 12): (51873, 1039292)}


def monthly_shape(values, idx):
    s = pd.Series(values).groupby(np.asarray(idx.month)).sum()
    return (s / s.sum()).to_numpy()


def calibrate_climate_response(model, weather, monthly, years):
    """2018 sonrası klima/elektrikli ısıtma artışını Ember aylık talebinden kestirir."""
    data = [(local_index(y), year_slice(weather, y)["temp"].to_numpy(),
             monthly["Demand"].loc[str(y)].to_numpy()) for y in years]

    def residual(k):
        m = DemandModel(model.coef, *k)
        return np.concatenate([monthly_shape(m.shape(i, t), i) - d / d.sum() for i, t, d in data])

    return least_squares(residual, [1.0, 1.0], bounds=([0.3, 0.3], [4, 4])).x


def year_load(model, weather, yearly, y):
    """Bir yılın saatlik talebi (GW), Ember yıllık toplamına ölçekli."""
    i = local_index(y)
    s = pd.Series(model.shape(i, year_slice(weather, y)["temp"].to_numpy(float)), index=i)
    return s * yearly.loc[y, "demand_twh"] * 1000 / s.sum()


def monthly_peaks(model, weather, yearly):
    """PEAKS ile aynı sırada modelin aylık zirvesi (MW) ve en yüksek günü (MWh)."""
    loads = {y: 1000 * year_load(model, weather, yearly, y) for y in {y for y, _ in PEAKS}}
    rows = []
    for y, m in PEAKS:
        s = loads[y][loads[y].index.month == m]
        rows.append((s.max(), s.groupby(s.index.day).sum().max()))
    return np.array(rows)


def calibrate_swing(model, weather, yearly, use):
    """Gün içi iniş çıkış 2018'den beri değişti; ölçülen zirve / günlük tüketim oranına göre ayarlanır."""
    obs = np.array(list(PEAKS.values()), float)

    def residual(p):
        e = monthly_peaks(DemandModel(model.coef, model.k_cool, model.k_heat, p), weather, yearly)
        return (e[:, 0] / e[:, 1] / (obs[:, 0] / obs[:, 1]) - 1)[use]

    return least_squares(residual, [1.0, 0.0]).x


def mape(a, b):
    return float(np.mean(np.abs(a / b - 1)) * 100)


def main():
    load = load_hourly_load()
    weather, monthly, yearly = load_inputs()
    report = {}
    model = DemandModel.fit(load, weather, yearly, (2016, 2017, 2018))

    # 1) Saatlik talep: 2019 Ocak-Temmuz modele hiç gösterilmedi (yalnızca yıllık toplam bilinir)
    def predict(y, m=model):
        i = local_index(y)
        return pd.Series(m.shape(i, year_slice(weather, y)["temp"].to_numpy(float))
                         * yearly.loc[y, "demand_twh"] * 1e6 / HOURS, index=i)
    p19 = predict(2019)
    obs = load[load.index.year == 2019]
    p19 = p19.reindex(obs.index)
    # Kıyas: 364 gün önceki aynı saat, yıllık talep oranıyla ölçekli
    ratio = yearly.loc[2019, "demand_twh"] / yearly.loc[2018, "demand_twh"]
    naive = load.shift(freq="364D").reindex(obs.index) * ratio
    fit = pd.concat([predict(y) for y in (2016, 2017, 2018)])
    fobs = load.reindex(fit.index).dropna()
    report["demand_hourly"] = {
        "train_mape": mape(fit.reindex(fobs.index), fobs), "test_mape": mape(p19, obs),
        "naive_mape": mape(naive, obs), "test_peak_model": float(p19.max()), "test_peak_obs": float(obs.max())}

    # 2) İklim duyarlılığı: 2022-2024 ile kestir, 2025'te sına
    k = calibrate_climate_response(model, weather, monthly, (2022, 2023, 2024))
    i25 = local_index(2025)
    d25 = monthly["Demand"].loc["2025"].to_numpy()
    base = DemandModel(model.coef, *k)
    # Aylık zirve: her ay, o ay hiç kullanılmadan yapılan ayarla da sınanır
    obs = np.array([p for p, _ in PEAKS.values()], float)
    months = np.array([m for _, m in PEAKS])
    swing = calibrate_swing(base, weather, yearly, months > 0)
    final = DemandModel(model.coef, *k, swing)
    held_out = np.empty(len(obs))
    for m in np.unique(months):
        p = calibrate_swing(base, weather, yearly, months != m)
        held_out[months == m] = monthly_peaks(DemandModel(model.coef, *k, p), weather, yearly)[months == m, 0]
    s25 = year_load(final, weather, yearly, 2025)
    report["demand_2025"] = {
        "k_cool": float(k[0]), "k_heat": float(k[1]),
        "monthly_mape": mape(monthly_shape(s25.to_numpy(), i25), d25 / d25.sum()),
        "peak_model_gw": float(s25.max()), "peak_time": str(s25.idxmax()), "peak_teias_gw": 59.5}
    report["peaks"] = {
        "yearly_gw": {y: float(year_load(final, weather, yearly, y).max()) for y in (2023, 2024, 2025)},
        "monthly_mape": mape(monthly_peaks(final, weather, yearly)[:, 0], obs),
        "monthly_mape_held_out": mape(held_out, obs),
        "monthly_error_pct": {f"{y}-{m:02d}": round(float(100 * (h / o - 1)), 1)
                              for (y, m), h, o in zip(PEAKS, held_out, obs)},
        "2025-07-23_15": float(s25["2025-07-23 15:00"]), "2025-07-28_14": float(s25["2025-07-28 14:00"])}

    # 3) Rüzgâr ve güneş: 2018-2023 ile kestir, 2024-2025'te sına
    wind_p, solar_p = fit_vre(weather, monthly, yearly)
    w = weather.loc["2024":"2025"]
    month = w.index.to_period("M").to_timestamp()
    cfs = {"Wind": wind_cf(wind_p, w[[f"wind_{n}" for n in WIND_POINTS]].to_numpy()),
           "Solar": solar_cf(solar_p, w["sun"].to_numpy(), w.index.day_of_year.to_numpy())}
    for col, cf in cfs.items():
        o = monthly[col].loc["2024":"2025"]
        e = pd.Series(cf).groupby(month).sum() * monthly_capacity(yearly, col).loc["2024":"2025"] / 1000
        report[f"{col.lower()}_2024_2025"] = {
            "monthly_mape": mape(e, o), "total_bias_pct": float((e.sum() / o.sum() - 1) * 100),
            "mean_cf": float(cf.mean())}

    params = {"demand_coef": model.coef.tolist(), "k_cool": float(k[0]), "k_heat": float(k[1]),
              "swing": swing.tolist(), "wind": wind_p.tolist(), "solar": solar_p.tolist()}
    (OUT / "params.json").write_text(json.dumps(params))
    (OUT / "validation.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1), wind_p, solar_p)


if __name__ == "__main__":
    main()
