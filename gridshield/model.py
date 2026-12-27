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


def mape(a, b):
    return float(np.mean(np.abs(a / b - 1)) * 100)


def main():
    load = load_hourly_load()
    weather, monthly, yearly = load_inputs()
    report = {}
    model = DemandModel.fit(load, weather, yearly)

    # 1) Saatlik talep: 2019 Ocak-Temmuz modele hiç gösterilmedi (yalnızca yıllık toplam bilinir)
    def predict(y, m=model):
        i = local_index(y)
        return pd.Series(m.shape(i, year_slice(weather, y)["temp"].to_numpy())
                         * yearly.loc[y, "demand_twh"] * 1e6 / HOURS, index=i)
    p19 = predict(2019)
    obs = load[load.index.year == 2019]
    p19 = p19.reindex(obs.index)
    # Kıyas: 364 gün önceki aynı saat, yıllık talep oranıyla ölçekli
    ratio = yearly.loc[2019, "demand_twh"] / yearly.loc[2018, "demand_twh"]
    naive = load.shift(freq="364D").reindex(obs.index) * ratio
    fit = pd.concat([predict(y) for y in (2017, 2018)])
    fobs = load.reindex(fit.index).dropna()
    report["demand_hourly"] = {
        "train_mape": mape(fit.reindex(fobs.index), fobs), "test_mape": mape(p19, obs),
        "naive_mape": mape(naive, obs), "test_peak_model": float(p19.max()), "test_peak_obs": float(obs.max())}

    # 2) İklim duyarlılığı: 2022-2024 ile kestir, 2025'te sına
    k = calibrate_climate_response(model, weather, monthly, (2022, 2023, 2024))
    m25 = DemandModel(model.coef, *k)
    i25 = local_index(2025)
    s25 = m25.shape(i25, year_slice(weather, 2025)["temp"].to_numpy())
    s25 *= yearly.loc[2025, "demand_twh"] * 1000 / s25.sum()
    d25 = monthly["Demand"].loc["2025"].to_numpy()
    old = model.shape(i25, year_slice(weather, 2025)["temp"].to_numpy())
    report["demand_2025"] = {
        "k_cool": float(k[0]), "k_heat": float(k[1]),
        "monthly_mape": mape(monthly_shape(s25, i25), d25 / d25.sum()),
        "monthly_mape_uncalibrated": mape(monthly_shape(old, i25), d25 / d25.sum()),
        "peak_model_gw": float(s25.max()), "peak_time": str(i25[s25.argmax()]), "peak_ember_gw": 59.0}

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
              "wind": wind_p.tolist(), "solar": solar_p.tolist()}
    (OUT / "params.json").write_text(json.dumps(params))
    (OUT / "validation.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1), wind_p, solar_p)


if __name__ == "__main__":
    main()
