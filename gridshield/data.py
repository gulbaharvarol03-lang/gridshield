"""Açık verileri indirir ve modelin kullandığı küçük dosyalara dönüştürür.

Çalıştırma: python -m gridshield.data
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"

ENTSOE = "https://www.entsoe.eu/publications/data/power-stats/MHLV_data-2015-2019.xlsx"
EMBER = "https://files.ember-energy.org/public-downloads/generation/outputs/release_generation_{}_global.csv"
POWER = "https://power.larc.nasa.gov/api/temporal/hourly/point"

# (enlem, boylam, talep ağırlığı, rüzgâr ağırlığı, güneş ağırlığı)
# Ağırlıklar nüfus ve santral yoğunluğuna göre seçilmiş proje varsayımlarıdır.
POINTS = {
    "istanbul": (41.0, 29.0, 0.30, 0.15, 0.00),
    "ankara": (39.9, 32.9, 0.14, 0.00, 0.15),
    "izmir": (38.4, 27.1, 0.14, 0.40, 0.15),
    "balikesir": (39.6, 27.9, 0.12, 0.30, 0.00),
    "adana": (37.0, 35.3, 0.10, 0.15, 0.15),
    "antalya": (36.9, 30.7, 0.07, 0.00, 0.00),
    "sanliurfa": (37.2, 38.8, 0.08, 0.00, 0.20),
    "konya": (37.9, 32.5, 0.05, 0.00, 0.35),
}
YEARS = range(2006, 2026)


def _download(url, path):
    if not path.exists():
        r = requests.get(url, timeout=180)
        r.raise_for_status()
        path.write_bytes(r.content)


def _power(name, start, end):
    path = RAW / f"power_{name}_{start}.json"
    if path.exists():
        return
    lat, lon = POINTS[name][:2]
    params = {"parameters": "T2M,WS50M,ALLSKY_SFC_SW_DWN", "community": "RE", "latitude": lat,
              "longitude": lon, "start": f"{start}0101", "end": f"{end}1231",
              "format": "JSON", "time-standard": "UTC"}
    for attempt in range(4):
        r = requests.get(POWER, params=params, timeout=90)
        if r.ok:
            path.write_text(json.dumps(r.json()["properties"]["parameter"]))
            return
        time.sleep(5 * (attempt + 1))
    r.raise_for_status()


def download():
    RAW.mkdir(parents=True, exist_ok=True)
    _download(ENTSOE, RAW / "entsoe_load_2015_2019.xlsx")
    for period in ("monthly", "yearly"):
        _download(EMBER.format(period), RAW / f"ember_{period}.csv")
    jobs = [(n, y, y + 4) for n in POINTS for y in range(YEARS[0], YEARS[-1], 5)]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda j: _power(*j), jobs))


def build_load():
    """ENTSO-E arşivinden Türkiye saatlik yükü (UTC, MW)."""
    from python_calamine import CalamineWorkbook
    book = CalamineWorkbook.from_path(str(RAW / "entsoe_load_2015_2019.xlsx"))
    rows = [(r[1], r[8]) for n in book.sheet_names
            for r in book.get_sheet_by_name(n).to_python() if r[5] == "TR"]
    s = pd.Series([v for _, v in rows], index=pd.to_datetime([t for t, _ in rows]), name="load_mw")
    s = pd.to_numeric(s, errors="coerce").groupby(level=0).first().loc["2016":]
    s.index.name = "utc"
    return s


def build_weather():
    frames = {}
    for name in POINTS:
        parts = [pd.DataFrame(json.loads((RAW / f"power_{name}_{y}.json").read_text()))
                 for y in range(YEARS[0], YEARS[-1], 5)]
        frames[name] = pd.concat(parts).replace(-999, np.nan)
    index = pd.to_datetime(frames["ankara"].index, format="%Y%m%d%H")
    out = pd.DataFrame(index=index)
    out["temp"] = sum(f["T2M"].to_numpy() * POINTS[n][2] for n, f in frames.items())
    for n, f in frames.items():
        if POINTS[n][3]:
            out[f"wind_{n}"] = f["WS50M"].to_numpy()
    # Panel verimi sıcaklıkla düşer: hücre sıcaklığı = hava + 0,03 * ışınım, katsayı %0,4/°C
    out["sun"] = sum(
        POINTS[n][4] * f["ALLSKY_SFC_SW_DWN"].to_numpy() / 1000
        * (1 - 0.004 * (f["T2M"].to_numpy() + 0.03 * f["ALLSKY_SFC_SW_DWN"].to_numpy() - 25))
        for n, f in frames.items() if POINTS[n][4])
    print("Hava verisinde eksik saat:", int(out.isna().any(axis=1).sum()))
    return out.interpolate(limit=6).astype("float32").round(3)


def build_ember():
    keep = ["Demand", "Hydro", "Solar", "Wind", "Gas", "Coal", "Bioenergy", "Other renewables", "Net imports"]
    m = pd.read_csv(RAW / "ember_monthly.csv")
    m = m[m["ISO 3 code"] == "TUR"].pivot_table(
        index="Date", columns="Electricity source", values="Generation (TWh)")[keep]
    y = pd.read_csv(RAW / "ember_yearly.csv")
    y = y[(y["ISO 3 code"] == "TUR") & (y["Year"] >= 2015)]
    cap = y.pivot_table(index="Year", columns="Electricity source", values="Capacity (GW)")[
        ["Coal", "Gas", "Hydro", "Solar", "Wind", "Bioenergy", "Other renewables", "Other fossil"]]
    dem = y[y["Electricity source"] == "Demand"].set_index("Year")["Generation (TWh)"]
    cap["demand_twh"] = dem
    return m, cap


def main():
    download()
    OUT.mkdir(parents=True, exist_ok=True)
    build_load().to_csv(OUT / "load.csv.gz")
    build_weather().to_parquet(OUT / "weather.parquet")
    monthly, yearly = build_ember()
    monthly.round(4).to_csv(OUT / "ember_monthly.csv")
    yearly.round(3).to_csv(OUT / "ember_yearly.csv")


if __name__ == "__main__":
    main()
