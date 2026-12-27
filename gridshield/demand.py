"""Saatlik talep modeli: takvim + ısıtma + soğutma.

2017-2018 ENTSO-E saatlik yüküyle kurulur. Yük, o yılın Ember yıllık talebine bölünerek
boyutsuzlaştırılır; böylece model başka yılların talep düzeyine ölçeklenebilir.
"""
import numpy as np
import pandas as pd

from .data import OUT

HOURS = 8760
# Dinî bayramlar (arife dahil): ilk gün, gün sayısı
FEASTS = [("2017-06-24", 4), ("2017-08-31", 5), ("2018-06-14", 4), ("2018-08-20", 5),
          ("2019-06-03", 4), ("2019-08-10", 5), ("2022-05-01", 4), ("2022-07-08", 5),
          ("2023-04-20", 4), ("2023-06-27", 5), ("2024-04-09", 4), ("2024-06-15", 5),
          ("2025-03-29", 4), ("2025-06-05", 5)]
FIXED = {(1, 1), (4, 23), (5, 1), (5, 19), (7, 15), (8, 30), (10, 29)}
FEAST_DAYS = {d.date() for s, n in FEASTS for d in pd.date_range(s, periods=n)}


def local_index(year):
    """8760 yerel saat (UTC+3); 29 Şubat atlanır."""
    idx = pd.date_range(f"{year}-01-01", f"{year}-12-31 23:00", freq="h")
    return idx[~((idx.month == 2) & (idx.day == 29))]


def calendar_features(idx):
    day = pd.Series(idx.date)
    feast = day.isin(FEAST_DAYS).to_numpy()
    fixed = np.array([(m, d) in FIXED for m, d in zip(idx.month, idx.day)])
    dow = np.asarray(idx.day_of_week)
    kind = np.where(feast, 3, np.where(fixed | (dow == 6), 2, np.where(dow == 5, 1, 0)))
    hour = np.asarray(idx.hour)
    x = np.zeros((len(idx), 72 + 4 + 2))
    x[np.arange(len(idx)), np.minimum(kind, 2) * 24 + hour] = 1
    x[:, 72] = feast & (hour < 8)
    x[:, 73] = feast & (hour >= 8) & (hour < 18)
    x[:, 74] = feast & (hour >= 18)
    x[:, 75] = dow == 0  # pazartesi
    angle = 2 * np.pi * np.asarray(idx.day_of_year) / 365.25
    x[:, 76], x[:, 77] = np.sin(angle), np.cos(angle)
    return x


def thermal_features(temp, hour):
    """Eşik üstü/altı dereceler; binaların ısıl gecikmesi için 24 saatlik ortalama da katılır."""
    c = np.cumsum(np.concatenate([np.repeat(temp[:1], 24), temp]))
    slow = (c[24:] - c[:-24]) / 24
    feel = 0.5 * temp + 0.5 * slow
    blocks = [(hour < 8), (hour >= 8) & (hour < 18), (hour >= 18)]
    cool = np.stack([np.maximum(feel - t, 0) * b for t in (18, 24) for b in blocks], axis=1)
    heat = np.stack([np.maximum(15 - feel, 0) * b for b in blocks], axis=1)
    return cool, heat


def load_hourly_load():
    """ENTSO-E saatlik yükü. Yeniden dağıtılamadığı için depoda yoktur; yalnızca model kurarken gerekir."""
    path = OUT / "load.csv.gz"
    if not path.exists():
        raise FileNotFoundError("Saatlik yük verisi yok. Önce çalıştırın: python -m gridshield.data")
    load = pd.read_csv(path, index_col=0, parse_dates=True)["load_mw"]
    load.index = load.index + pd.Timedelta(hours=3)  # UTC -> Türkiye saati
    return load


def load_inputs():
    weather = pd.read_parquet(OUT / "weather.parquet")
    monthly = pd.read_csv(OUT / "ember_monthly.csv", index_col=0, parse_dates=True)
    yearly = pd.read_csv(OUT / "ember_yearly.csv", index_col=0)
    weather.index = weather.index + pd.Timedelta(hours=3)  # UTC -> Türkiye saati
    return weather, monthly, yearly


def year_slice(weather, year):
    """Yerel takvimle bir hava yılı (ilk 3 saat komşu değerle doldurulur)."""
    return weather.reindex(local_index(year)).bfill()


class DemandModel:
    def __init__(self, coef, k_cool=1.0, k_heat=1.0):
        self.coef, self.k_cool, self.k_heat = np.asarray(coef), k_cool, k_heat

    @classmethod
    def fit(cls, load, weather, yearly, years=(2017, 2018)):
        xs, ys = [], []
        for y in years:
            part = load[load.index.year == y]
            part = part[part.index.isin(weather.index)]
            xs.append(cls._design(part.index, weather["temp"].reindex(part.index).to_numpy()))
            ys.append(part.to_numpy() / (yearly.loc[y, "demand_twh"] * 1e6 / HOURS))
        coef, *_ = np.linalg.lstsq(np.vstack(xs), np.concatenate(ys), rcond=None)
        return cls(coef)

    @staticmethod
    def _design(idx, temp):
        cool, heat = thermal_features(temp, np.asarray(idx.hour))
        return np.hstack([calendar_features(idx), cool, heat])

    def shape(self, idx, temp):
        """Boyutsuz yük (yıllık ortalama yaklaşık 1)."""
        x = self._design(idx, temp)
        return (x[:, :78] @ self.coef[:78] + self.k_cool * (x[:, 78:84] @ self.coef[78:84])
                + self.k_heat * (x[:, 84:] @ self.coef[84:]))
