"""Hazır kriz senaryoları. Çalıştırma: python -m gridshield.scenarios"""
import json

import pandas as pd

from .data import OUT
from .simulate import Scenario, backtest, run, with_changes

HEAT = Scenario("Aşırı sıcak dalgası", event_temp=5, event_wind=0.6)
COMBINED = Scenario("Birleşik yaz krizi", hydro=0.7, event_temp=5, event_wind=0.5,
                    gas_loss=0.25, coal_loss=0.10, import_loss=1.0)
PRESETS = {s.name: s for s in [
    Scenario(),
    HEAT,
    Scenario("Kuraklık", hydro=0.6),
    Scenario("Kış gaz kesintisi", event_start="01-15", event_temp=-5, gas_loss=0.5),
    Scenario("Rüzgârsız ve kapalı kış", event_start="01-15", event_wind=0.2, event_sun=0.4),
    Scenario("Talep sıçraması", demand_growth=0.15, flat_load_gw=2),
    COMBINED,
    with_changes(COMBINED, name="Birleşik kriz + önlemler", battery_gw=8, demand_response_gw=2,
                 solar_add_gw=10, wind_add_gw=5),
]}


def main():
    _, bt = backtest()
    print(bt.round(2).to_string())
    rows = {n: run(s).summary() for n, s in PRESETS.items()}
    # Talep modeli en sıcak günleri yaklaşık %5-7 fazla bulabiliyor: sonuç buna ne kadar duyarlı?
    for n in (HEAT.name, COMBINED.name):
        rows[f"{n} (talep %7 düşük)"] = run(with_changes(PRESETS[n], demand_growth=-0.07)).summary()
    table = pd.DataFrame(rows).T
    print(table.round(3).to_string())
    (OUT / "scenarios.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
