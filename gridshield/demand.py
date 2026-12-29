"""Saatlik talep modeli: takvim + ısıtma + soğutma.

2016-2018 ENTSO-E saatlik yüküyle kurulur. Yük, o yılın Ember yıllık talebine bölünerek
boyutsuzlaştırılır; böylece model başka yılların talep düzeyine ölçeklenebilir.
"""
import numpy as np
import pandas as pd
from scipy.signal import lfilter

from .data import OUT

HOURS = 8760
MEMORY_HOURS = 48   # binaların ısı belleği
FEEL_LIMIT = 33.0   # °C; üstünde klimalar tam güçtedir, talep artmaz (2023-2025 zirvelerinden)
# Dinî bayramlar (arife dahil): ilk gün, gün sayısı
FEASTS = [("2016-07-04", 4), ("2016-09-11", 5),
          ("2017-06-24", 4), ("2017-08-31", 5), ("2018-06-14", 4), ("2018-08-20", 5),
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
    by_kind = np.eye(72)[np.minimum(kind, 2) * 24 + hour]
    special = np.stack([feast & (hour < 8), feast & (hour >= 8) & (hour < 18), feast & (hour >= 18), dow == 0], axis=1)
    # Günün tüketim biçimi mevsimle değişir (kışın akşam, yazın öğleden sonra)
    angle = 2 * np.pi * np.asarray(idx.day_of_year) / 365.25
    by_hour = np.eye(24)[hour]
    return np.hstack([by_kind, special, by_hour * np.sin(angle)[:, None], by_hour * np.cos(angle)[:, None]])


def thermal_features(temp, hour, limit=FEEL_LIMIT):
    """Eşik üstü/altı dereceler; binalar yavaş ısındığı için son iki günün sıcaklığı da katılır."""
    keep = np.exp(-1 / MEMORY_HOURS)
    slow = lfilter([1 - keep], [1, -keep], temp, zi=[keep * temp[0]])[0]
    feel = 0.5 * temp + 0.5 * slow
    t = 2 * np.pi * hour / 24
    waves = [np.ones(len(hour)), np.sin(t), np.cos(t), np.sin(2 * t), np.cos(2 * t)]
    hot = np.minimum(feel, limit)
    cool = np.stack([np.maximum(hot - k, 0) * w for k in (18, 24) for w in waves], axis=1)
    heat = np.stack([np.maximum(15 - feel, 0) * w for w in waves], axis=1)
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
    def __init__(self, coef, k_cool=1.0, k_heat=1.0, swing=(1.0, 0.0)):
        self.coef, self.k_cool, self.k_heat = np.asarray(coef), k_cool, k_heat
        self.swing = swing  # gün içi iniş çıkışın çarpanı: ortalama, kış-yaz farkı

    @classmethod
    def fit(cls, load, weather, yearly, years):
        xs, ys = [], []
        for y in years:
            idx = local_index(y)
            obs = load.reindex(idx).to_numpy()
            ok = ~np.isnan(obs)
            xs.append(np.hstack(cls._design(idx, year_slice(weather, y)["temp"].to_numpy(float)))[ok])
            ys.append(obs[ok] / (yearly.loc[y, "demand_twh"] * 1e6 / HOURS))
        coef, *_ = np.linalg.lstsq(np.vstack(xs), np.concatenate(ys), rcond=None)
        return cls(coef)

    @staticmethod
    def _design(idx, temp, limit=FEEL_LIMIT):
        return (calendar_features(idx), *thermal_features(temp, np.asarray(idx.hour), limit))

    def shape(self, idx, temp, limit=FEEL_LIMIT):
        """Boyutsuz yük (yıllık ortalama yaklaşık 1). `idx` tam günlerden oluşmalıdır."""
        parts = self._design(idx, temp, limit)
        a, b = np.cumsum([p.shape[1] for p in parts])[:2]
        load = (parts[0] @ self.coef[:a] + self.k_cool * (parts[1] @ self.coef[a:b])
                + self.k_heat * (parts[2] @ self.coef[b:])).reshape(-1, 24)
        day = load.mean(axis=1, keepdims=True)
        season = np.cos(2 * np.pi * (np.asarray(idx.day_of_year)[::24] - 15) / 365)
        return (day + (self.swing[0] + self.swing[1] * season)[:, None] * (load - day)).ravel()
