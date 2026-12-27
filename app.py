"""GridShield arayüzü. Çalıştırma: streamlit run app.py"""
import json

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from gridshield.data import OUT
from gridshield.measures import MIX, SIZES, compare
from gridshield.scenarios import PRESETS
from gridshield.simulate import Scenario, run

INK, MUTED, GRID, CRITICAL = "#191919", "#666666", "#e6e6e6", "#dc3c3d"
SOURCES = [  # ad, seriler, renk (yığın sırası)
    ("Jeotermal ve biyokütle", ("firm",), "#008a17"),
    ("Kömür", ("coal",), "#6a4ce2"),
    ("Doğal gaz", ("gas",), "#f47230"),
    ("Hidrolik", ("hydro",), "#257de0"),
    ("Rüzgâr", ("wind",), "#00b894"),
    ("Güneş", ("solar",), "#f2a600"),
    ("İthalat, batarya, talep azaltma", ("import", "battery", "response"), "#ee7fac"),
]
MONTHS = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]


def tr(x, digits=0):
    return f"{x:,.{digits}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


@st.cache_data(max_entries=3, show_spinner="Simülasyon çalışıyor…")
def simulate(sc):
    return run(sc)


@st.cache_data(max_entries=10, show_spinner="Önlemler tek tek deneniyor, birkaç saniye sürer…")
def compare_measures(sc):
    return compare(sc)


def style(fig, title, ytitle, height=380):
    fig.update_layout(
        title=dict(text=title or "", font=dict(size=16, color=INK)), height=height, separators=",.",
        font=dict(color=MUTED, size=13), plot_bgcolor="white", paper_bgcolor="white",
        margin=dict(l=10, r=10, t=50, b=10), legend=dict(orientation="h", y=-0.15), hovermode="x unified")
    fig.update_yaxes(title=ytitle, gridcolor=GRID, zeroline=False, rangemode="tozero")
    fig.update_xaxes(showgrid=False)
    return fig


def controls():
    sb = st.sidebar
    sb.header("Senaryo")
    name = sb.selectbox("Hazır senaryo", list(PRESETS), index=list(PRESETS).index("Aşırı sıcak dalgası"))
    p = PRESETS[name]
    k = lambda f: f"{name}-{f}"  # hazır senaryo değişince ayarlar onun değerlerine döner
    pct = lambda box, label, f, lo, hi, val, **kw: box.slider(label, lo, hi, round(val * 100), 5, "%d%%", key=k(f), **kw) / 100
    e = sb.expander("Olay", expanded=True)
    start = e.date_input("Başlangıç", pd.Timestamp(f"2025-{p.event_start}"), pd.Timestamp("2025-01-01"),
                         pd.Timestamp("2025-12-31"), format="DD.MM.YYYY", key=k("start"))
    days = e.slider("Süre (gün)", 1, 60, p.event_days, key=k("days"))
    temp = e.slider("Sıcaklık farkı (°C)", -10.0, 10.0, float(p.event_temp), 0.5, "%.1f", key=k("temp"))
    wind = pct(e, "Rüzgâr üretimi", "wind", 0, 100, p.event_wind)
    sun = pct(e, "Güneş üretimi", "sun", 0, 100, p.event_sun)
    gas = pct(e, "Devre dışı gaz santrali", "gas", 0, 100, p.gas_loss)
    coal = pct(e, "Devre dışı kömür santrali", "coal", 0, 100, p.coal_loss)
    imp = pct(e, "Kesilen ithalat", "imp", 0, 100, p.import_loss)
    y = sb.expander("Yıl geneli")
    growth = pct(y, "Talep değişimi", "growth", -20, 50, p.demand_growth)
    flat = y.slider("Ek sabit yük (GW)", 0.0, 10.0, float(p.flat_load_gw), 0.5, key=k("flat"),
                    help="Veri merkezi gibi gece gündüz çalışan yükler")
    warm = y.slider("Genel ısınma (°C)", 0.0, 4.0, float(p.warming), 0.5, key=k("warm"))
    hydro = pct(y, "Su geliri", "hydro", 20, 150, p.hydro)
    m = sb.expander("Önlemler")
    bat = m.slider("Batarya gücü (GW)", 0.0, 30.0, float(p.battery_gw), 1.0, key=k("bat"))
    hrs = m.slider("Batarya süresi (saat)", 1.0, 10.0, float(p.battery_hours), 1.0, key=k("hrs"))
    dr = m.slider("Talep azaltma (GW)", 0.0, 6.0, float(p.demand_response_gw), 0.5, key=k("dr"))
    drh = m.slider("Talep azaltma süresi (saat/gün)", 1.0, 24.0, float(p.demand_response_hours), 1.0, key=k("drh"))
    sadd = m.slider("Ek güneş (GW)", 0.0, 60.0, float(p.solar_add_gw), 5.0, key=k("sadd"))
    wadd = m.slider("Ek rüzgâr (GW)", 0.0, 40.0, float(p.wind_add_gw), 5.0, key=k("wadd"))
    return Scenario(name, growth, flat, warm, hydro, sadd, wadd, bat, hrs, dr, drh,
                    start.strftime("%m-%d"), days, temp, wind, sun, gas, coal, imp)


def dispatch_chart(r, trial, first):
    span = slice(first, min(first + 168, 8760))
    x = r.index[span]
    fig = go.Figure()
    for name, keys, color in SOURCES:
        fig.add_scatter(x=x, y=sum(r.series[k][trial, span] for k in keys), name=name, stackgroup="s",
                        mode="lines", line=dict(width=0), fillcolor=color, hovertemplate="%{y:.1f} GW")
    fig.add_scatter(x=x, y=r.unserved[trial, span], name="Karşılanamayan talep", stackgroup="s", mode="lines",
                    line=dict(width=0), fillcolor=CRITICAL, hovertemplate="%{y:.1f} GW")
    fig.add_scatter(x=x, y=r.series["demand"][trial, span], name="Talep", mode="lines",
                    line=dict(color=INK, width=2), hovertemplate="%{y:.1f} GW")
    fig.update_xaxes(tickformat="%d.%m", hoverformat="%d.%m %H:%M", dtick=86400000)
    # Başlık grafiğin dışında: lejant dar ekranda birkaç satıra çıkabiliyor
    style(fig, None, "GW", 520)
    fig.update_layout(margin=dict(t=10), legend=dict(y=1.02, yanchor="bottom", traceorder="normal"))
    return fig


def result_tab(sc):
    r, base = simulate(sc), simulate(Scenario())
    s, b, t = r.summary(), base.summary(), r.trials()
    n = len(t)
    if s["kesinti_olasiligi"] == 0:
        st.success(f"{n} denemenin hiçbirinde talep karşılanamaz duruma düşmedi.", icon=":material/check_circle:")
    else:
        st.error(f"{n} denemenin {int((t.kesinti_saati > 0).sum())} tanesinde talebin bir bölümü karşılanamadı.",
                 icon=":material/warning:")
    cols = st.columns(4)
    cols[0].metric("Kesinti olasılığı", f"%{tr(100 * s['kesinti_olasiligi'])}",
                   help="Yıl içinde en az bir saat açık veren denemelerin payı")
    cols[1].metric("Açık (GWh/yıl)", tr(s["ort_kesinti_gwh"], 1), help="Karşılanamayan enerji, denemelerin ortalaması")
    cols[2].metric("Maks. açık (GW)", tr(s["en_buyuk_acik_gw"], 1), help="Tüm denemelerin en kötü saati")
    cols[3].metric("Zirve talep (GW)", tr(s["ort_zirve_talep_gw"], 1),
                   f"{tr(s['ort_zirve_talep_gw'] - b['ort_zirve_talep_gw'], 1)}", delta_color="inverse",
                   help="Denemelerin ortalaması; alttaki fark bugünkü sisteme göre")

    # En kötü deneme: önce açık, açık yoksa en dar yedek
    worst = int(t.kesinti_gwh.argmax()) if t.kesinti_gwh.max() > 0 else int(r.series["margin"].min(axis=1).argmin())
    hour = int(r.series["margin"][worst].argmin())
    first = min(max(hour // 24 * 24 - 72, 0), 8760 - 168)
    st.markdown(f"**En zor hafta: talep nasıl karşılandı? ({r.weather_year[worst]} havası)**")
    st.plotly_chart(dispatch_chart(r, worst, first))

    with st.expander("Bu haftanın saatlik verisi (GW)"):
        span = slice(first, first + 168)
        hourly = {n: sum(r.series[k][worst, span] for k in keys) for n, keys, _ in SOURCES}
        st.dataframe(pd.DataFrame({"Talep": r.series["demand"][worst, span], **hourly,
                                   "Karşılanamayan": r.unserved[worst, span]}, index=r.index[span]).round(2))

    left, right = st.columns(2)
    by_year = t.groupby("hava_yili").kesinti_gwh.mean()
    fig = go.Figure(go.Bar(x=by_year.index, y=by_year, marker=dict(color="#257de0", cornerradius=4),
                           hovertemplate="%{y:.1f} GWh<extra></extra>"))
    left.plotly_chart(style(fig, "Hava yılına göre karşılanamayan enerji", "GWh, ortalama"))
    tight = (r.series["margin"] < 0.05 * r.series["demand"]).mean(axis=0)
    by_month = pd.Series(tight).groupby(np.asarray(r.index.month)).sum()
    fig = go.Figure(go.Bar(x=MONTHS, y=by_month, marker=dict(color="#257de0", cornerradius=4),
                           hovertemplate="%{y:.1f} saat<extra></extra>"))
    right.plotly_chart(style(fig, "Yedeğin %5'in altına indiği saatler", "Saat, ortalama"))
    with st.expander("Deneme sonuçları"):
        st.dataframe(t.round(2), hide_index=True)
        st.download_button("CSV indir", t.to_csv(index=False).encode("utf-8-sig"), "gridshield_denemeler.csv", "text/csv")


def measures_tab(sc):
    before, d = compare_measures(sc)
    if before < 0.05:
        st.info("Bu senaryoda kayda değer bir açık yok, karşılaştıracak bir şey kalmıyor. "
                "Soldan daha ağır bir kriz seç.", icon=":material/info:")
        return
    gw = st.segmented_control("Eklenecek güç", SIZES, default=5, format_func=lambda g: f"{g} GW", required=True)
    now = d[d.gw == gw].sort_values("acik_gwh")
    single = now[now.onlem != MIX]
    best, second = single.iloc[0], single.iloc[1]
    # Fark, önlemsiz açığın %3'ünden azsa sıralama anlamlı sayılmaz
    if second.acik_gwh - best.acik_gwh < 0.03 * before:
        text = f"{best.onlem} ve {second.onlem.lower()} başa baş: açığı %{tr(best.azalma_pct)} ve %{tr(second.azalma_pct)} azaltıyor."
    else:
        text = f"Tek başına en etkilisi {best.onlem.lower()}: açığı %{tr(best.azalma_pct)} azaltıyor."
    st.markdown(f"**{gw} GW eklenirse:** {text}")

    names = ["Önlem yok", *now.onlem[::-1]]
    values = [before, *now.acik_gwh[::-1]]
    fig = go.Figure(go.Bar(x=values, y=names, orientation="h", marker=dict(color="#257de0", cornerradius=4),
                           text=[tr(v, 1) for v in values], textposition="outside", cliponaxis=False,
                           hovertemplate="%{x:.1f} GWh<extra></extra>"))
    style(fig, "Önlemden sonra kalan açık (GWh/yıl)", None, 340)
    fig.update_layout(hovermode="closest", bargap=0.5, margin=dict(r=60))
    fig.update_xaxes(showgrid=True, gridcolor=GRID, rangemode="tozero")
    fig.update_yaxes(showgrid=False)
    st.plotly_chart(fig)

    table = d.pivot(index="onlem", columns="gw", values="azalma_pct").loc[now.onlem]
    table.columns = [f"{g} GW" for g in table.columns]
    table.index.name = "Açıktaki azalma (%)"
    st.dataframe(table.round(0))
    st.markdown(f"""
- Soldaki krize, varsa oradaki önlemlerin de üstüne eklenir. Batarya {tr(sc.battery_hours)} saatlik, talep azaltma günde en çok {tr(sc.demand_response_hours)} saatliktir.
- **Eşit güç, eşit maliyet demek değildir.** Tablo hangisinin daha ucuz olduğunu söylemez.
- Batarya elektrik üretmez, yalnızca saklar. Bütün gün açık varsa dolacak fazla enerji bulamaz.
- Güneş ve rüzgâr yıl boyunca enerji üretir; batarya ve talep azaltma yalnızca açık anında devreye girer.""")


def compare_tab():
    d = pd.DataFrame(json.loads((OUT / "scenarios.json").read_text(encoding="utf-8"))).T
    o = d.ort_kesinti_gwh.iloc[::-1]
    fig = go.Figure(go.Bar(x=o, y=o.index, orientation="h", marker=dict(color="#257de0", cornerradius=4),
                           text=[tr(v, 1) for v in o], textposition="outside", cliponaxis=False,
                           hovertemplate="%{x:.1f} GWh<extra></extra>"))
    style(fig, "Yılda ortalama karşılanamayan enerji (GWh)", None, 440)
    fig.update_layout(hovermode="closest", bargap=0.5, margin=dict(r=60))
    fig.update_xaxes(showgrid=True, gridcolor=GRID)
    fig.update_yaxes(showgrid=False)
    st.plotly_chart(fig)
    show = pd.DataFrame({
        "Kesinti olasılığı (%)": d.kesinti_olasiligi * 100, "Ortalama açık (GWh/yıl)": d.ort_kesinti_gwh,
        "Kötü yıl açığı, %95 (GWh)": d.p95_kesinti_gwh, "Kesinti saati (yıl ort.)": d.ort_kesinti_saati,
        "En büyük açık (GW)": d.en_buyuk_acik_gw, "Zirve talep (GW)": d.ort_zirve_talep_gw})
    st.dataframe(show.round(1))
    st.caption("Hazır ayarların önceden hesaplanmış sonuçlarıdır; soldaki değişiklikler bu tabloya yansımaz.")


def trust_tab():
    v = json.loads((OUT / "validation.json").read_text())
    h, d, w, s = v["demand_hourly"], v["demand_2025"], v["wind_2024_2025"], v["solar_2024_2025"]
    st.subheader("Model gerçeği ne kadar tutturuyor?")
    st.dataframe(pd.DataFrame([
        ("Saatlik talep, Ocak-Temmuz 2019", f"%{tr(h['test_mape'], 1)} hata", f"Geçen yılı kopyalasaydık %{tr(h['naive_mape'], 1)}"),
        ("Aylık talep dağılımı, 2025", f"%{tr(d['monthly_mape'], 1)} hata", "Yıllık toplam bilinerek"),
        ("Zirve talep, 2025", f"{tr(d['peak_model_gw'], 1)} GW", "Gerçekleşen 59 GW: model en sıcak günleri fazla buluyor"),
        ("Aylık rüzgâr, 2024-2025", f"%{tr(w['monthly_mape'], 1)} hata", f"%{tr(w['total_bias_pct'], 1)} fazla; simülasyonda düzeltildi"),
        ("Aylık güneş, 2024-2025", f"%{tr(s['monthly_mape'], 1)} hata", f"%{tr(s['total_bias_pct'], 1)} fazla; simülasyonda düzeltildi"),
    ], columns=["Ne sınandı?", "Sonuç", "Not"]), hide_index=True)
    st.markdown("""
**Sonuçları okurken**
- Model bir kesinti tahmini değil, senaryoları karşılaştırma aracıdır.
- Türkiye tek nokta sayılır; iletim hattı arızası ve bölgesel kesinti görülmez.
- Santral arıza, bakım ve sıcaklık kaybı oranları ölçüm değil, proje varsayımıdır.
- Su, haftanın en zor saatlerine yayılır. Açık bu yüzden küçük ama uzun görünebilir; kesinti saatinden çok GWh değerine bakın.

Kaynaklar: ENTSO-E Power Statistics, Ember, NASA POWER. Ayrıntılar `docs/YONTEM.md` dosyasında.""")


st.set_page_config("GridShield", ":material/bolt:", layout="wide")
st.title("GridShield")
st.write("Türkiye elektrik şebekesi sıcak dalgasına, kuraklığa veya yakıt kesintisine dayanır mı? "
         "Senaryoyu soldan seç; 20 yılın gerçek havası ve rastgele santral arızalarıyla 100 kez denensin.")
scenario = controls()
# Yalnızca açık sekme hesaplanır
tabs = st.tabs(["Sonuç", "Hangi önlem işe yarar?", "Senaryoları karşılaştır", "Modele ne kadar güvenilir?"],
               key="sekme", on_change="rerun")
for tab, show in zip(tabs, (lambda: result_tab(scenario), lambda: measures_tab(scenario), compare_tab, trust_tab)):
    if tab.open:
        with tab:
            show()
