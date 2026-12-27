"""Rüzgâr, güneş ve hidrolik üretim modelleri (Ember aylık üretimine kalibre)."""
import numpy as np
import pandas as pd
from scipy.optimize import least_squares

from .data import POINTS

WIND_POINTS = [n for n, p in POINTS.items() if p[3]]
WIND_WEIGHTS = np.array([POINTS[n][3] for n in WIND_POINTS])


def monthly_capacity(yearly, column):
    """Yıl sonu kurulu güçten aylık değer (GW, doğrusal ara değer)."""
    ends = pd.to_datetime([f"{y}-12-31" for y in yearly.index])
    months = pd.date_range("2016-01-01", "2025-12-01", freq="MS")
    x = (months + pd.Timedelta(days=15)).asi8
    return pd.Series(np.interp(x, pd.DatetimeIndex(ends).as_unit(months.unit).asi8,
                               yearly[column]), index=months)


def wind_cf(params, speeds):
    scale, v0, width = params
    return scale * ((1 / (1 + np.exp(-(speeds - v0) / width))) @ WIND_WEIGHTS)


def solar_cf(params, sun, doy):
    """Eğimli panel kışın yatay ışınımın gösterdiğinden fazla üretir: mevsimsel düzeltme."""
    scale, tilt = params
    return np.clip(scale * sun * (1 + tilt * np.cos(2 * np.pi * (doy + 10) / 365.25)), 0, 1)


def fit_vre(weather, monthly, yearly, start="2018", end="2023"):
    w = weather.loc[start:end]
    month = w.index.to_period("M").to_timestamp()
    speeds = w[[f"wind_{n}" for n in WIND_POINTS]].to_numpy()
    doy, sun = w.index.day_of_year.to_numpy(), w["sun"].to_numpy()

    def residual(cf, col):
        cap = monthly_capacity(yearly, col).loc[start:end]
        twh = pd.Series(cf).groupby(month).sum() * cap / 1000
        return ((twh - monthly[col].loc[start:end]) / cap).to_numpy()

    wind = least_squares(lambda p: residual(wind_cf(p, speeds), "Wind"), [0.9, 8.0, 1.8],
                         bounds=([0.3, 4, 0.8], [1.0, 13, 4]))
    solar = least_squares(lambda p: residual(solar_cf(p, sun, doy), "Solar"), [0.85, 0.2],
                          bounds=([0.3, 0], [1.3, 0.8]))
    return wind.x, solar.x


def hydro_months(monthly):
    """Her takvim yılı için ay ay ortalama hidrolik üretim (GW); 2026 eksik olduğundan yok."""
    h = monthly["Hydro"].loc["2018":"2025"]
    gw = h * 1000 / (h.index.days_in_month * 24)
    return pd.DataFrame({"y": h.index.year, "m": h.index.month, "gw": gw.to_numpy()}).pivot(
        index="y", columns="m", values="gw")
