"""Şebeke Kalkanı arayüzü. Çalıştırma: streamlit run app.py"""
import json
import threading

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from gridshield.costs import BUDGETS, RESPONSE, RESPONSE_GW, compare_budget
from gridshield.data import OUT
from gridshield.measures import MIX, SIZES, compare
from gridshield.build_regions import GEO
from gridshield.regions import LINE_USE, assess, load_regions
from gridshield.scenarios import PRESETS
from gridshield.simulate import Scenario, run
from gridshield.theme import (AMBER, CRITICAL, CSS, FUEL, GRID, INK, MEASURE, MUTED, PANEL, PRESET_ICONS, RESERVE, hero,
                              verdict)

CLEAR = "rgba(0,0,0,0)"
SOURCES = [  # ad, seriler, renk (yığın sırası)
    ("Jeotermal ve biyokütle", ("firm",), FUEL["firm"]),
    ("Kömür", ("coal",), FUEL["coal"]),
    ("Doğal gaz", ("gas",), FUEL["gas"]),
    ("Hidrolik", ("hydro",), FUEL["hydro"]),
    ("Rüzgâr", ("wind",), FUEL["wind"]),
    ("Güneş", ("solar",), FUEL["solar"]),
    ("İthalat, batarya, talep azaltma", ("import", "battery", "response"), FUEL["flexible"]),
]
MONTHS = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]


TRIAL_NAMES = {"hava_yili": "Hava yılı", "kesinti_gwh": "Açık (GWh)", "kesinti_saati": "Açık veren saat",
               "en_buyuk_acik_gw": "En büyük açık (GW)", "en_uzun_kesinti_saat": "En uzun kesinti (saat)",
               "gergin_saat": "Yedeği %5'in altındaki saat", "zirve_talep_gw": "Zirve talep (GW)", "talep_twh": "Yıllık talep (TWh)"}


def tr(x, digits=0):
    return f"{x:,.{digits}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


@st.cache_resource
def queue():
    """Ağır hesaplar bütün ziyaretçiler için sırayla yapılır; yoksa sunucunun belleği yetmez."""
    return threading.Lock()


@st.cache_data(max_entries=3, show_spinner="Simülasyon çalışıyor…")
def simulate(sc):
    with queue():
        return run(sc)


@st.cache_data(max_entries=10, show_spinner="Önlemler tek tek deneniyor, birkaç saniye sürer…")
def compare_measures(sc):
    with queue():
        return compare(sc)


@st.cache_data(max_entries=20, show_spinner="Bütçe her önleme ayrı ayrı harcanıyor…")
def budget_measures(sc, budget, response_gw):
    with queue():
        return compare_budget(sc, budget, response_gw)


@st.cache_data(max_entries=10, show_spinner="Bölgeler ve hatlar hesaplanıyor, birkaç saniye sürer…")
def assess_regions(sc, line_use, region, share):
    with queue():
        return assess(sc, line_use, region, share)


@st.cache_data
def provinces():
    return json.loads(GEO.read_text(encoding="utf-8"))


def to_csv(df, index=False):
    """Türkçe Excel'in çift tıklayınca doğru açtığı biçim: noktalı virgülle ayrılır, ondalık virgüldür."""
    return df.to_csv(index=index, sep=";", decimal=",", date_format="%d.%m.%Y %H:%M").encode("utf-8-sig")


def table(df, file, index=False):
    """Tabloyu ve altında CSV indirme düğmesini gösterir."""
    st.dataframe(df, hide_index=not index)
    st.download_button("CSV indir", to_csv(df, index), f"sebeke_kalkani_{file}.csv", "text/csv", key=f"csv-{file}",
                       icon=":material/download:", on_click="ignore")


def style(fig, title, ytitle, height=380):
    fig.update_layout(
        title=dict(text=title or "", font=dict(size=16, color=INK), x=0, pad=dict(l=20)), height=height, separators=",.",
        font=dict(color=MUTED, size=13), plot_bgcolor=CLEAR, paper_bgcolor=CLEAR,
        hoverlabel=dict(bgcolor=PANEL, bordercolor=GRID, font=dict(color=INK)),
        margin=dict(l=20, r=24, t=60, b=20), legend=dict(orientation="h", y=-0.15), hovermode="x unified")
    fig.update_yaxes(title=ytitle, gridcolor=GRID, zeroline=False, rangemode="tozero")
    fig.update_xaxes(showgrid=False)
    return fig


def controls(name):
    sb = st.sidebar
    sb.header("İnce ayar")
    sb.caption("Seçtiğin krizin ayrıntılarını buradan değiştir.")
    p = PRESETS[name]
    k = lambda f: f"{name}-{f}"  # hazır senaryo değişince ayarlar onun değerlerine döner
    pct = lambda box, label, f, lo, hi, val, **kw: box.slider(label, lo, hi, round(val * 100), 5, "%d%%", key=k(f), **kw) / 100
    e = sb.expander("Olay", expanded=True)
    start = e.date_input("Başlangıç", pd.Timestamp(f"2025-{p.event_start}"), pd.Timestamp("2025-01-01"),
                         pd.Timestamp("2025-12-31"), format="DD.MM.YYYY", key=k("start"))
    days = e.slider("Süre (gün)", 1, 60, p.event_days, key=k("days"))
    temp = e.slider("Sıcaklık farkı (°C)", -10.0, 10.0, float(p.event_temp), 0.5, "%.1f", key=k("temp"))
    limit = e.toggle("Klima talebi sınıra dayansın", True, key=k("limit"),
                     help="Açıkken, hissedilen sıcaklık 33 °C'yi geçince talep artmaz: klimalar zaten tam güçte sayılır. "
                          "2023-2025 zirveleri bunu gösteriyor ama ölçüm az. Kapatınca daha kötümser sonucu görürsün.")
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
                    start.strftime("%m-%d"), days, temp, wind, sun, gas, coal, imp, limit)


def dispatch_chart(r, trial, first):
    span = slice(first, min(first + 168, 8760))
    x = r.index[span]
    fig = go.Figure()
    for name, keys, color in SOURCES:
        fig.add_scatter(x=x, y=sum(r.series[k][trial, span] for k in keys), name=name, stackgroup="s",
                        mode="lines", line=dict(width=1, color=PANEL), fillcolor=color, hovertemplate="%{y:.1f} GW")
    fig.add_scatter(x=x, y=r.unserved[trial, span], name="Karşılanamayan talep", stackgroup="s", mode="lines",
                    line=dict(width=0), fillcolor=CRITICAL, hovertemplate="%{y:.1f} GW")
    fig.add_scatter(x=x, y=r.series["demand"][trial, span], name="Talep", mode="lines",
                    line=dict(color=INK, width=2), hovertemplate="%{y:.1f} GW")
    fig.update_xaxes(tickformat="%d.%m", hoverformat="%d.%m %H:%M", dtick=86400000)
    # Başlık grafiğin dışında: lejant dar ekranda birkaç satıra çıkabiliyor
    style(fig, None, "GW", 520)
    fig.update_layout(margin=dict(t=24), legend=dict(y=1.02, yanchor="bottom", traceorder="normal"))
    return fig


def result_tab(sc):
    r, base = simulate(sc), simulate(Scenario())
    s, b, t = r.summary(), base.summary(), r.trials()
    st.html(verdict((t.kesinti_saati > 0).tolist(), t.hava_yili.tolist()))
    cols = st.columns(4)
    cols[0].metric("Kesinti olasılığı", f"%{tr(100 * s['kesinti_olasiligi'])}",
                   help="Yıl içinde en az bir saat açık veren denemelerin payı", border=True, height="stretch", icon=":material/power_off:")
    cols[1].metric("Açık (GWh/yıl)", tr(s["ort_kesinti_gwh"], 1), help="Karşılanamayan enerji, denemelerin ortalaması",
                   border=True, height="stretch", icon=":material/battery_alert:")
    cols[2].metric("Maks. açık (GW)", tr(s["en_buyuk_acik_gw"], 1), help="Tüm denemelerin en kötü saati", border=True, height="stretch",
                   icon=":material/warning:")
    cols[3].metric("Zirve talep (GW)", tr(s["ort_zirve_talep_gw"], 1),
                   f"{tr(s['ort_zirve_talep_gw'] - b['ort_zirve_talep_gw'], 1)}", delta_color="inverse",
                   help="Denemelerin ortalaması; alttaki fark bugünkü sisteme göre", border=True, height="stretch",
                   icon=":material/trending_up:")

    # En kötü deneme: önce açık, açık yoksa en dar yedek
    worst = int(t.kesinti_gwh.argmax()) if t.kesinti_gwh.max() > 0 else int(r.series["margin"].min(axis=1).argmin())
    hour = int(r.series["margin"][worst].argmin())
    first = min(max(hour // 24 * 24 - 72, 0), 8760 - 168)
    st.subheader(f"En zor hafta: talep nasıl karşılandı? ({r.weather_year[worst]} havası)")
    st.plotly_chart(dispatch_chart(r, worst, first))

    with st.expander("Bu haftanın saatlik verisi (GW)"):
        span = slice(first, first + 168)
        hourly = {n: sum(r.series[k][worst, span] for k in keys) for n, keys, _ in SOURCES}
        week = pd.DataFrame({"Talep": r.series["demand"][worst, span], **hourly, "Karşılanamayan": r.unserved[worst, span]}).round(2)
        week.insert(0, "Saat", r.index[span])
        table(week, "en_zor_hafta")

    left, right = st.columns(2)
    by_year = t.groupby("hava_yili").kesinti_gwh.mean()
    fig = go.Figure(go.Bar(x=by_year.index, y=by_year, marker=dict(color=CRITICAL, cornerradius=4),
                           hovertemplate="%{y:.1f} GWh<extra></extra>"))
    left.plotly_chart(style(fig, "Hava yılına göre karşılanamayan enerji", "GWh, ortalama"))
    tight = (r.series["margin"] < 0.05 * r.series["demand"]).mean(axis=0)
    by_month = pd.Series(tight).groupby(np.asarray(r.index.month)).sum()
    fig = go.Figure(go.Bar(x=MONTHS, y=by_month, marker=dict(color=AMBER, cornerradius=4),
                           hovertemplate="%{y:.1f} saat<extra></extra>"))
    right.plotly_chart(style(fig, "Yedeğin %5'in altına indiği saatler", "Saat, ortalama"))
    with st.expander("Deneme sonuçları"):
        table(t.rename(columns=TRIAL_NAMES).round(2), "denemeler")


def measures_tab(sc):
    by = st.segmented_control("Neye göre karşılaştırılsın?", ["Eşit güç", "Eşit bütçe"], default="Eşit güç", required=True)
    (power_view if by == "Eşit güç" else budget_view)(sc)


def nothing_to_compare(before):
    if before < 0.05:
        st.info("Bu senaryoda kayda değer bir açık yok, karşılaştıracak bir şey kalmıyor. "
                "Soldan daha ağır bir kriz seç.", icon=":material/info:")
        return True


def budget_view(sc):
    c = st.columns(2)
    budget = c[0].segmented_control("Yıllık bütçe (milyon $)", BUDGETS, default=200, required=True)
    limit = c[1].selectbox("Bulunabilen talep azaltma", list(RESPONSE_GW), format_func=lambda k: f"{k}: {tr(RESPONSE_GW[k], 1)} GW",
                           help="Talep azaltma parayla sınırsız alınamaz; katılmaya razı tesis gerekir")
    before, d = budget_measures(sc, budget, RESPONSE_GW[limit])
    if nothing_to_compare(before):
        return
    d = d.sort_values("azalma_kotu", ascending=False)
    best, rest = d.iloc[0], d.iloc[1:]
    rivals = rest[rest.azalma_iyi > best.azalma_kotu - 3].onlem.str.lower().tolist()
    span = lambda a, b, n=0: tr(a, n) if tr(a, n) == tr(b, n) else f"{tr(min(a, b), n)}-{tr(max(a, b), n)}"
    if rivals:
        text = f"kesin bir birinci yok. {best.onlem} ile {' ve '.join(rivals)} arasındaki sıra, gerçek maliyete göre değişir."
    else:
        text = f"en etkilisi {best.onlem.lower()}, açığı %{span(best.azalma_iyi, best.azalma_kotu)} azaltıyor."
    st.markdown(f"**Yılda {tr(budget)} milyon dolarla:** {text}")

    fig = go.Figure()
    for row in d[::-1].itertuples():
        fig.add_scatter(x=[row.azalma_kotu, row.azalma_iyi], y=[row.onlem] * 2, mode="lines+markers", showlegend=False,
                        line=dict(color=MEASURE[row.onlem], width=8), marker=dict(size=13, color=MEASURE[row.onlem]),
                        hovertemplate="%%{x:.0f}<extra></extra>")
        fig.add_annotation(x=row.azalma_iyi, y=row.onlem, text=f"%{span(row.azalma_kotu, row.azalma_iyi)}",
                           showarrow=False, xanchor="left", xshift=12)
    style(fig, "Açıktaki azalma (%)", None, 300)
    fig.update_layout(hovermode="closest")
    fig.update_xaxes(showgrid=True, gridcolor=GRID, range=[-2, 115], tickvals=[0, 25, 50, 75, 100])
    fig.update_yaxes(showgrid=False)
    st.plotly_chart(fig)

    table(pd.DataFrame({
        "Önlem": d.onlem, "Alınan güç (GW)": [span(a, b, 1) for a, b in zip(d.gw_kotu, d.gw_iyi)],
        "Kalan açık (GWh/yıl)": [span(a, b, 1) for a, b in zip(d.acik_iyi, d.acik_kotu)],
        "Harcanan (milyon $/yıl)": [span(a, b) for a, b in zip(d.maliyet_iyi, d.maliyet_kotu)],
        "Gaz tasarrufu (milyon $/yıl)": [span(max(a, 0), max(b, 0)) for a, b in zip(d.yakit_kotu, d.yakit_iyi)],
    }), "onlemler_butce")
    st.markdown(f"""
- **Aralık neden var?** Aynı önlem için kaynaklar farklı maliyet veriyor. Sol uç pahalı, sağ uç ucuz maliyettir.
- **Gaz tasarrufu:** Güneş ve rüzgâr yıl boyunca gaz yakmayı azaltır, batarya ve talep azaltma azaltmaz. Tutar bütçeden düşülmez, ayrı gösterilir.
- **{RESPONSE}** TEİAŞ'ın 2026 ihale koşullarıyla hesaplanır: temmuz-eylül, 18.00-22.00, en çok 35 gün. Kışın ve gündüz işe yaramaz; bütçenin artanı harcanmaz.
- Şebeke bağlantısı, arazi ve kurulum süresi sınırı yoktur. Sonuçlar yatırım tavsiyesi değildir.""")


def power_view(sc):
    before, d = compare_measures(sc)
    if nothing_to_compare(before):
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
    fig = go.Figure(go.Bar(x=values, y=names, orientation="h", marker=dict(color=[MEASURE[n] for n in names], cornerradius=4),
                           text=[tr(v, 1) for v in values], textposition="outside", cliponaxis=False,
                           hovertemplate="%{x:.1f} GWh<extra></extra>"))
    style(fig, "Önlemden sonra kalan açık (GWh/yıl)", None, 340)
    fig.update_layout(hovermode="closest", bargap=0.5, margin=dict(r=60))
    fig.update_xaxes(showgrid=True, gridcolor=GRID, rangemode="tozero")
    fig.update_yaxes(showgrid=False)
    st.plotly_chart(fig)

    cuts = d.pivot(index="onlem", columns="gw", values="azalma_pct").loc[now.onlem]
    cuts.columns = [f"{g} GW" for g in cuts.columns]
    cuts.index.name = "Açıktaki azalma (%)"
    table(cuts.round(0), "onlemler_guc", index=True)
    st.markdown(f"""
- Soldaki krize, varsa oradaki önlemlerin de üstüne eklenir. Batarya {tr(sc.battery_hours)} saatlik, talep azaltma günde en çok {tr(sc.demand_response_hours)} saatliktir.
- **Eşit güç, eşit maliyet demek değildir.** Maliyet için yukarıdan "Eşit bütçe"yi seç.
- Batarya elektrik üretmez, yalnızca saklar. Bütün gün açık varsa dolacak fazla enerji bulamaz.
- Güneş ve rüzgâr yıl boyunca enerji üretir; batarya ve talep azaltma yalnızca açık anında devreye girer.""")


def region_map(r, table):
    g, geo, w = load_regions(), provinces(), r.worst
    ids = [f["id"] for f in geo["features"]]
    of = [f["properties"]["bolge"] for f in geo["features"]]
    t = table.set_index("bolge")
    pct = lambda v: ("-%" if round(v) < 0 else "%") + tr(abs(v))
    fig = go.Figure(go.Choropleth(
        geojson=geo, locations=ids, z=[t.yedek_pct[b] for b in of], zmin=0, zmax=200, reversescale=True,
        colorscale=RESERVE, marker=dict(line=dict(color=PANEL, width=0.7)),
        colorbar=dict(title=dict(text="Yedek (%)", side="top"), orientation="h", thickness=10, len=0.6, y=0, yanchor="top", tickvals=[0, 50, 100, 150, 200],
                      ticktext=["0", "50", "100", "150", "200+"]),
        customdata=[[b, pct(t.yedek_pct[b]), tr(t.acik_gwh[b], 1)] for b in of],
        hovertemplate="<b>%{customdata[0]}</b><br>En dar saatte yedek: %{customdata[1]}<br>Açık: %{customdata[2]} GWh/yıl<extra></extra>"))
    seen = set()
    for (a, b, _), flow, limit in zip(g["corridors"], w["flow"], w["limit"]):
        full = abs(flow) > 0.99 * limit
        ends = g["centre"][[a, b]]
        fig.add_scattergeo(lat=ends[:, 0], lon=ends[:, 1], mode="lines", hoverinfo="skip",
                           line=dict(color="#ff5a5f" if full else "#c9d4fa", width=1 + 1.2 * abs(flow)),
                           name="Sınıra dayanan hatlar" if full else "Hatlar (kalınlık: akış)",
                           legendgroup=str(full), showlegend=full not in seen)
        seen.add(full)
    fig.add_scattergeo(lat=g["centre"][:, 0], lon=g["centre"][:, 1], mode="markers+text", hoverinfo="skip", showlegend=False,
                       marker=dict(size=9, color=INK, line=dict(color=PANEL, width=2)),
                       text=[f"<b>{n.removesuffix(' Anadolu') if n != 'İç Anadolu' else n}<br>{pct(t.yedek_pct[n])}</b>" for n in g["names"]],
                       textposition=["bottom center" if n in ("Akdeniz", "Güneydoğu Anadolu") else "top center" for n in g["names"]],
                       textfont=dict(color="#ffffff", size=12, shadow="0 0 4px #0b1126, 0 0 4px #0b1126, 0 0 7px #0b1126"))
    fig.update_geos(visible=False, bgcolor=CLEAR, projection_type="mercator",
                    lonaxis_range=[25.4, 45.1], lataxis_range=[35.4, 43.3])
    fig.update_layout(height=490, margin=dict(l=0, r=0, t=46, b=76), paper_bgcolor=CLEAR, font=dict(color=MUTED, size=13),
                      legend=dict(orientation="h", y=1, yanchor="bottom"))
    return fig


def regions_tab(sc):
    names = load_regions()["names"]
    c = st.columns(3)
    region = c[0].selectbox("Santralleri devre dışı kalan bölge", ["Yok", *names])
    share = c[1].slider("Devre dışı kömür ve gaz", 0, 100, 50, 5, "%d%%", disabled=region == "Yok",
                        help="Soldaki olay süresince geçerlidir") / 100
    use = c[2].slider("Hatların kullanılabilen payı", 40, 100, round(100 * LINE_USE), 5, "%d%%",
                      help="Hatlar, biri devre dışı kalırsa diğerleri yükü taşıyabilsin diye tam kapasiteyle kullanılmaz") / 100
    r = assess_regions(sc, use, None if region == "Yok" else region, share if region != "Yok" else 0.0)
    t = r.table().sort_values("yedek_pct")
    total = t.acik_gwh.sum()
    by_lines = max(total - r.national_gwh, 0)
    if total < 0.05:
        st.success("Hiçbir bölgede kayda değer açık yok.", icon=":material/check_circle:")
    elif by_lines > 0.05 * total:
        hit = t.loc[t.acik_gwh.idxmax(), "bolge"]
        st.error(f"Yılda ortalama {tr(total, 1)} GWh açık var. Bunun {tr(by_lines, 1)} GWh'lik kısmında ülkede yeterli "
                 f"elektrik var, ama hatlar taşımaya yetmiyor. En çok etkilenen: {hit}.", icon=":material/warning:")
    else:
        st.error(f"Yılda ortalama {tr(total, 1)} GWh açık var. Asıl sorun hatlar değil, ülke genelinde üretimin yetmemesi: "
                 "açık bütün bölgelere yayılıyor.", icon=":material/warning:")
    st.markdown("**Hangi bölge daha kırılgan?** Parlayan bölgenin en dar saatte yedeği daha az")
    st.plotly_chart(region_map(r, t), config={"displayModeBar": False})
    w = r.worst
    st.caption(f"Yedek: bölgenin kendi üretimi ve gelen hatların, talebini aşan kısmı. Hatlar en zor saati gösterir: "
               f"{w['time']:%d.%m %H:%M}, {w['weather_year']} havası. İl sınırları © OpenStreetMap katkıcıları, geoBoundaries.")
    table(pd.DataFrame({"Bölge": t.bolge, "Yedek (%)": t.yedek_pct.round(0), "Açık (GWh/yıl)": t.acik_gwh.round(1),
                               "Açık veren saat (yıl ort.)": t.acik_saat.round(1),
                               "Açık olasılığı (%)": (100 * t.olasilik).round(0)}), "bolgeler")
    with st.expander("En zor saatte bölgeler arası akış"):
        table(pd.DataFrame([
            (names[a if f >= 0 else b], names[b if f >= 0 else a], round(abs(f), 1), round(m, 1), round(100 * abs(f) / m))
            for (a, b, _), f, m in zip(load_regions()["corridors"], w["flow"], w["limit"])],
            columns=["Nereden", "Nereye", "Akış (GW)", "Sınır (GW)", "Doluluk (%)"])
            .sort_values("Doluluk (%)", ascending=False), "bolgeler_arasi_akis")
    st.markdown("""
- Bu bir yer tahmini değil, **hangi bölgenin hatlara ne kadar bağımlı olduğunun** göstergesidir.
- Hatlar ve santrallerin bölgelere dağılımı 2016 verisidir; sonradan yapılan hatlar yoktur. Güneşin ve ithalatın dağılımı varsayımdır.
- Yalnızca bölgeler arası hatlar sınanır; bölge içindeki hat ve trafo arızaları görülmez.""")


def compare_tab():
    d = pd.DataFrame(json.loads((OUT / "scenarios.json").read_text(encoding="utf-8"))).T
    o = d.ort_kesinti_gwh.iloc[::-1]
    fig = go.Figure(go.Bar(x=o, y=o.index, orientation="h", marker=dict(color=AMBER, cornerradius=4),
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
    show.index.name = "Senaryo"
    table(show.astype(float).round(1), "senaryolar", index=True)
    st.caption("Hazır ayarların önceden hesaplanmış sonuçlarıdır; soldaki değişiklikler bu tabloya yansımaz.")


def trust_tab():
    v = json.loads((OUT / "validation.json").read_text())
    h, d, w, s = v["demand_hourly"], v["demand_2025"], v["wind_2024_2025"], v["solar_2024_2025"]
    st.subheader("Model gerçeği ne kadar tutturuyor?")
    st.dataframe(pd.DataFrame([
        ("Saatlik talep, Ocak-Temmuz 2019", f"%{tr(h['test_mape'], 1)} hata", f"Geçen yılı kopyalasaydık %{tr(h['naive_mape'], 1)}"),
        ("Aylık talep dağılımı, 2025", f"%{tr(d['monthly_mape'], 1)} hata", "Yıllık toplam bilinerek"),
        ("Zirve talep, 2025", f"{tr(d['peak_model_gw'], 1)} GW", f"Gerçekleşen {tr(d['peak_teias_gw'], 1)} GW (TEİAŞ, 28 Temmuz)"),
        ("Aylık zirve talep, 14 ay", f"%{tr(v['peaks']['monthly_mape_held_out'], 1)} hata",
         f"Sınanan ay ayarda kullanılmadı; en kötüsü Haziran 2025, %{tr(v['peaks']['monthly_error_pct']['2025-06'], 1)} fazla"),
        ("Aylık rüzgâr, 2024-2025", f"%{tr(w['monthly_mape'], 1)} hata", f"%{tr(w['total_bias_pct'], 1)} fazla; simülasyonda düzeltildi"),
        ("Aylık güneş, 2024-2025", f"%{tr(s['monthly_mape'], 1)} hata", f"%{tr(s['total_bias_pct'], 1)} fazla; simülasyonda düzeltildi"),
    ], columns=["Ne sınandı?", "Sonuç", "Not"]), hide_index=True)
    st.markdown("""
**Sonuçları okurken**
- Model bir kesinti tahmini değil, senaryoları karşılaştırma aracıdır.
- "Bölgeler" dışındaki sekmelerde Türkiye tek nokta sayılır, hat sınırları görülmez.
- Aşırı sıcakta klima talebinin sınıra dayandığı az sayıda güne bakılarak bulundu. Sıcak dalgasını iki türlü de dene: soldaki "Klima talebi sınıra dayansın" düğmesi.
- Santral arıza, bakım ve sıcaklık kaybı oranları ölçüm değil, proje varsayımıdır.
- Su, haftanın en zor saatlerine yayılır. Açık bu yüzden küçük ama uzun görünebilir; kesinti saatinden çok GWh değerine bakın.

Kaynaklar: ENTSO-E Power Statistics, Ember, NASA POWER, TEİAŞ (İSO Enerji Masası bültenleri); bölgeler için Peker, Kocaman ve Kara (2018), WRI, geoBoundaries. Ayrıntılar `docs/YONTEM.md` dosyasında.""")


st.set_page_config("Şebeke Kalkanı", ":material/bolt:", layout="wide")
st.html(CSS)
top = st.container()  # manzara senaryoya bağlı; seçimlerden sonra doldurulur
preset = st.pills("Hangi krizi deneyelim?", list(PRESETS), default="Aşırı sıcak dalgası", required=True, key="kriz",
                  format_func=lambda n: f":material/{PRESET_ICONS[n]}: {n}")
scenario = controls(preset)
top.html(hero(scenario))
# Yalnızca açık sekme hesaplanır
tabs = st.tabs(["Sonuç", "Hangi önlem işe yarar?", "Bölgeler", "Senaryoları karşılaştır", "Modele ne kadar güvenilir?"],
               key="sekme", on_change="rerun")
for tab, show in zip(tabs, (lambda: result_tab(scenario), lambda: measures_tab(scenario), lambda: regions_tab(scenario), compare_tab, trust_tab)):
    if tab.open:
        with tab:
            show()
