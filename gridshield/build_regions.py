"""Bölge verisini üretir: data/processed/regions.json ve data/geo/iller.geojson

Mendeley dosyası otomatik indirilemediği için elle indirilir (DOI 10.17632/dv3vjnwwf9.1), sonra:
python -m gridshield.build_regions "<Reduced Turkish Power System.xlsx yolu>"
"""
import csv
import io
import json
import sys

import numpy as np
import pandas as pd
import requests

from .data import OUT, ROOT

GEO = ROOT / "data" / "geo" / "iller.geojson"
WRI = "https://raw.githubusercontent.com/wri/global-power-plant-database/master/output_database/global_power_plant_database.csv"
BOUNDARIES = "https://www.geoboundaries.org/api/current/gbOpen/TUR/ADM1/"
REGIONS = {
    "Marmara": "ISTANBUL KIRKLARELI TEKIRDAG EDIRNE KOCAELI SAKARYA YALOVA BURSA BILECIK BALIKESIR CANAKKALE",
    "Ege": "IZMIR MANISA AYDIN DENIZLI MUGLA USAK KUTAHYA AFYONKARAHISAR",
    "Akdeniz": "ANTALYA ISPARTA BURDUR MERSIN ADANA HATAY OSMANIYE KAHRAMANMARAS",
    "İç Anadolu": "ANKARA KONYA ESKISEHIR KAYSERI SIVAS YOZGAT KIRSEHIR KIRIKKALE AKSARAY NEVSEHIR NIGDE KARAMAN CANKIRI",
    "Karadeniz": "SAMSUN ORDU GIRESUN TRABZON RIZE ARTVIN GUMUSHANE BAYBURT TOKAT AMASYA CORUM SINOP KASTAMONU KARABUK BARTIN ZONGULDAK DUZCE BOLU",
    "Doğu Anadolu": "ERZURUM ERZINCAN AGRI KARS ARDAHAN IGDIR VAN MUS BITLIS HAKKARI BINGOL ELAZIG MALATYA TUNCELI",
    "Güneydoğu Anadolu": "GAZIANTEP KILIS SANLIURFA DIYARBAKIR MARDIN BATMAN SIIRT SIRNAK ADIYAMAN",
}
CITY = {c: r for r, cities in REGIONS.items() for c in cities.split()}


def plain(name):
    """'Şanlıurfa' -> 'SANLIURFA'"""
    name = name.translate(str.maketrans("çğıöşüâîÇĞİÖŞÜÂÎ", "cgiosuaiCGIOSUAI")).upper()
    return {"AFYON": "AFYONKARAHISAR", "ICEL": "MERSIN"}.get(name, name)


def region_of(node):
    return CITY[node.split("_")[0].upper()]


def read_grid(path):
    from python_calamine import CalamineWorkbook
    book = CalamineWorkbook.from_path(path)
    rows = lambda name: book.get_sheet_by_name(name).to_python()
    cap = pd.DataFrame([r[:8] for r in rows("installed capacity")[2:]],
                       columns=["node", "thermal", "hydro", "wind", "geo", "solar", "lat", "lon"]).set_index("node").astype(float)
    raw = rows("transmission lines")[2:]
    rating = {r[5]: float(r[10]) for r in raw if r[5]}
    lines = [(r[0], r[1], rating.get(r[2], min(rating.values()))) for r in raw if r[0]]  # tipsiz hat: en düşük
    raw = rows("hourly demand")
    body = [r for r in raw[4:] if r[0] != ""]
    load = pd.DataFrame([r[2:] for r in body], columns=raw[1][2:]).astype(float)
    load.index = pd.to_datetime([str(r[0]) for r in body]) + pd.to_timedelta([float(r[1]) for r in body], unit="h")
    return cap, lines, load


def build_regions(path):
    cap, lines, load = read_grid(path)
    names = list(REGIONS)
    region = pd.Series({n: region_of(n) for n in cap.index})
    total = cap.groupby(region).sum().loc[names]
    demand = load.T.groupby(region_of).sum().T[names]
    share = demand.groupby([demand.index.month, demand.index.hour]).sum()
    share = share.div(share.sum(axis=1), axis=0)

    # Kömür, WRI santral listesinden (en yakın düğümün bölgesi); kalan termik doğal gaz sayılır
    coal = pd.Series(0.0, names)
    for p in csv.DictReader(io.StringIO(requests.get(WRI, timeout=90).text)):
        if p["country"] == "TUR" and p["primary_fuel"] == "Coal":
            lat, lon = float(p["latitude"]), float(p["longitude"])
            near = ((cap.lat - lat) ** 2 + ((cap.lon - lon) * np.cos(np.radians(39))) ** 2).idxmin()
            coal[region[near]] += float(p["capacity_mw"])
    gas = (total.thermal - coal).clip(lower=0)

    corridor = {}
    for a, b, mw in lines:
        a, b = sorted((names.index(region[a]), names.index(region[b])))
        if a != b:
            corridor[a, b] = corridor.get((a, b), 0) + mw / 1000
    weight = load.mean().groupby(level=0).sum().reindex(cap.index).fillna(0)
    centre = cap[["lat", "lon"]].mul(weight, axis=0).groupby(region).sum().div(weight.groupby(region).sum(), axis=0).loc[names]
    norm = lambda s: (s / s.sum()).round(4).tolist()
    return {"regions": names, "centre": centre.round(2).to_numpy().tolist(),
            "coal": norm(coal), "gas": norm(gas), "hydro": norm(total.hydro), "wind": norm(total.wind),
            "corridors": [[a, b, round(gw, 2)] for (a, b), gw in sorted(corridor.items())],
            "demand": share.round(4).to_numpy().reshape(12, 24, -1).tolist()}


def build_geo():
    """İl sınırlarını sadeleştirir; halkalar plotly'nin beklediği yöne (saat yönü) çevrilir."""
    meta = requests.get(BOUNDARIES, timeout=60).json()
    geo = requests.get(meta["simplifiedGeometryGeoJSON"], timeout=90).json()
    features = []
    for f in geo["features"]:
        city = plain(f["properties"]["shapeName"].replace(" Province", ""))
        g = f["geometry"]
        polygons = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        out = []
        for poly in polygons:
            ring = np.array(poly[0])[:, :2].round(2)
            ring = ring[np.r_[True, np.abs(np.diff(ring, axis=0)).sum(axis=1) > 0]]
            if len(ring) < 4:
                continue
            x, y = ring.T
            if (x[:-1] * y[1:] - x[1:] * y[:-1]).sum() > 0:
                ring = ring[::-1]
            out.append([ring.round(2).tolist()])
        features.append({"type": "Feature", "id": city, "properties": {"il": f["properties"]["shapeName"], "bolge": CITY[city]},
                         "geometry": {"type": "MultiPolygon", "coordinates": out}})
    assert len({f["id"] for f in features}) == 81
    return {"type": "FeatureCollection", "attribution": "© OpenStreetMap contributors, geoBoundaries (CC BY-SA 2.0)",
            "features": features}


def main():
    regions = build_regions(sys.argv[1])
    (OUT / "regions.json").write_text(json.dumps(regions, ensure_ascii=False), encoding="utf-8")
    GEO.parent.mkdir(parents=True, exist_ok=True)
    GEO.write_text(json.dumps(build_geo(), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
