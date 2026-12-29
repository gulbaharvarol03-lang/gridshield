"""Arayüzün görünümü: renkler, krize göre değişen manzara ve deneme pencereleri."""
import base64
import random

INK, MUTED, GRID, PANEL = "#eef2ff", "#a9b4d9", "#2a3766", "#121a35"
CRITICAL, AMBER = "#e5484d", "#ffb43a"
FUEL = {"firm": "#2fa35a", "coal": "#8b74f0", "gas": "#e8703a", "hydro": "#3f8cf0", "wind": "#14ab90",
        "solar": "#c99208", "flexible": "#c26be0"}
MEASURE = {"Güneş": FUEL["solar"], "Rüzgâr": FUEL["wind"], "Batarya": FUEL["flexible"], "Talep azaltma": "#7f93d6",
           "Karışım (dördü eşit)": "#5d6da6", "Önlem yok": CRITICAL}
# Kırılgan bölge parlar, güvendeki bölge zemine karışır
RESERVE = [[0, "#2b3a6b"], [0.5, "#92724f"], [1, "#ffb43a"]]

PRESET_ICONS = {
    "Bugünkü sistem": "bolt", "Aşırı sıcak dalgası": "sunny", "Kuraklık": "water_drop", "Kış gaz kesintisi": "ac_unit",
    "Rüzgârsız ve kapalı kış": "cloud", "Talep sıçraması": "trending_up", "Birleşik yaz krizi": "local_fire_department",
    "Birleşik kriz + önlemler": "shield"}

# Gökyüzü (üst, orta, ufuk) ve tepeler
MOODS = {
    "sicak": ("#2b0f3f", "#b5344b", "#ffb347", "#3a1638"),
    "soguk": ("#0b1a3c", "#2d5c94", "#b7daf0", "#16294d"),
    "kapali": ("#151b2e", "#3b4966", "#8595ae", "#1c2438"),
    "talep": ("#160f40", "#5a2b9d", "#f06ba8", "#21134a"),
    "kurak": ("#371a20", "#a65f2e", "#f3c56d", "#3f2320"),
    "sakin": ("#0a1740", "#1f5da6", "#62cfc6", "#0f2450"),
}


def mood(sc):
    if sc.event_temp > 0 or sc.warming > 0:
        return "sicak"
    if sc.event_temp < 0:
        return "soguk"
    if sc.event_sun < 0.7 or sc.event_wind < 0.5:
        return "kapali"
    if sc.demand_growth >= 0.05 or sc.flat_load_gw > 0:
        return "talep"
    return "kurak" if sc.hydro < 0.85 else "sakin"


CSS = f"""<style>
.stMainBlockContainer {{ padding-top: 1.5rem; max-width: 1240px; }}
.stAppHeader {{ background: transparent; }}
[data-testid="stPlotlyChart"], .gs-verdict {{
  background: {PANEL}; border: 1px solid {GRID}; border-radius: 16px; box-sizing: border-box; overflow: hidden; }}
[data-testid="stMetric"] {{ background: {PANEL}; border-radius: 16px; border-top: 3px solid {AMBER}; }}
[data-testid="stColumn"]:nth-child(1) [data-testid="stMetric"] {{ border-top-color: {CRITICAL}; }}
[data-testid="stColumn"]:nth-child(2) [data-testid="stMetric"] {{ border-top-color: {FUEL["gas"]}; }}
[data-testid="stColumn"]:nth-child(3) [data-testid="stMetric"] {{ border-top-color: {FUEL["flexible"]}; }}
[data-testid="stColumn"]:nth-child(4) [data-testid="stMetric"] {{ border-top-color: {FUEL["wind"]}; }}
[data-testid="stMetricValue"] {{ font-weight: 700; }}
.stTabs [role="tab"] p {{ font-size: 1rem; font-weight: 600; }}
/* Grafik araç çubuğu telefonda başlığın üstüne biniyordu */
[data-testid="stPlotlyChart"] .modebar-container {{ display: none; }}
.gs-hero {{ position: relative; height: 330px; border-radius: 22px; overflow: hidden; isolation: isolate; }}
.gs-hero img {{ position: absolute; inset: 0; width: 100%; height: 100%; max-width: none; object-fit: cover; object-position: right bottom; }}
.gs-hero::after {{ content: ""; position: absolute; inset: 0;
  background: linear-gradient(100deg, rgba(8,12,30,.78) 0%, rgba(8,12,30,.45) 38%, rgba(8,12,30,0) 65%); }}
.gs-copy {{ position: absolute; z-index: 1; left: clamp(20px, 4vw, 44px); top: clamp(22px, 4vw, 40px); max-width: 25rem; color: #fff; }}
.gs-copy h1 {{ font-size: clamp(2.5rem, 6vw, 4rem); line-height: 1; font-weight: 800; letter-spacing: -.035em; margin: 0 0 .8rem; padding: 0; color: #fff; }}
.gs-copy p {{ font-size: 1.08rem; line-height: 1.5; margin: 0; text-shadow: 0 1px 8px rgba(8,12,30,.7); }}
.gs-verdict {{ display: grid; grid-template-columns: minmax(230px, 1fr) minmax(0, 1.7fr); gap: 28px; padding: 22px 26px; align-items: center; }}
.gs-verdict strong {{ display: block; font-size: 1.55rem; line-height: 1.25; font-weight: 700; margin-bottom: .5rem; color: {INK}; }}
.gs-verdict small {{ font-size: .9rem; line-height: 1.5; color: {MUTED}; }}
.gs-windows {{ display: grid; grid-template-columns: repeat(20, 1fr); gap: 4px; }}
.gs-windows i {{ display: block; height: 20px; border-radius: 3px; background: #ffd069; box-shadow: 0 0 9px rgba(255,190,80,.42); }}
.gs-windows i.off {{ background: #2a1730; box-shadow: inset 0 0 0 1.5px {CRITICAL}; }}
.gs-years {{ display: flex; justify-content: space-between; margin-top: 7px; font-size: .82rem; color: {MUTED}; }}
@media (max-width: 760px) {{
  .gs-hero {{ height: 410px; }}
  .gs-hero img {{ top: auto; height: 235px; object-position: 89% bottom;
    -webkit-mask-image: linear-gradient(transparent, #000 35%); mask-image: linear-gradient(transparent, #000 35%); }}
  .gs-hero::after {{ display: none; }}
  .gs-verdict {{ grid-template-columns: 1fr; gap: 18px; padding: 18px; }}
}}
</style>"""

# Manzara gömülü resimdir (Streamlit sayfadaki SVG'yi siler); hareket kuralları bu yüzden resmin içindedir
MOTION = """<style>
.gs-blade { transform-box: view-box; animation: gs-spin linear infinite; }
.gs-current { animation: gs-flow 5s linear infinite; }
.gs-snow { animation: gs-fall 9s linear infinite; }
@keyframes gs-spin { to { transform: rotate(360deg); } }
@keyframes gs-flow { to { stroke-dashoffset: -480; } }
@keyframes gs-fall { to { transform: translateY(300px); } }
@media (prefers-reduced-motion: reduce) { .gs-blade, .gs-current, .gs-snow { animation: none; } }
</style>"""


def turbine(x, y, size, wind):
    blade = f"M{x} {y} q{size * .07:.1f} {-size * .3:.1f} 0 {-size * .62:.1f} q{-size * .09:.1f} {size * .3:.1f} 0 {size * .62:.1f}"
    blades = "".join(f'<path d="{blade}" transform="rotate({a} {x} {y})"/>' for a in (15, 135, 255))
    # Rüzgâr azaldıkça pervane yavaşlar
    spin = f"transform-origin:{x}px {y}px;animation-duration:{7 / max(wind, .08):.0f}s"
    return (f'<path d="M{x - 2} {y} L{x + 2} {y} L{x + 4} {y + size} L{x - 4} {y + size} Z"/>'
            f'<g class="gs-blade" style="{spin}">{blades}</g><circle cx="{x}" cy="{y}" r="4"/>')


def pylon(x, y, h):
    w = h * .16
    arms = "".join(f"M{x - w * k:.0f} {y + h * d:.0f} H{x + w * k:.0f} " for k, d in ((1.5, .16), (1.9, .3)))
    return (f'<path d="M{x - w:.0f} {y + h} L{x - 3} {y} H{x + 3} L{x + w:.0f} {y + h} '
            f'M{x - w * .75:.0f} {y + h * .75:.0f} L{x + w * .45:.0f} {y + h * .45:.0f} M{x + w * .75:.0f} {y + h * .75:.0f} '
            f'L{x - w * .45:.0f} {y + h * .45:.0f} {arms}"/>')


def hero(sc):
    """Seçilen krize göre gökyüzü, güneş, rüzgâr ve şehir değişir. Yalnızca süstür, veri taşımaz."""
    m = mood(sc)
    top, mid, low, hill = MOODS[m]
    rng = random.Random(4)
    sun = {"sicak": 62, "kurak": 50, "kapali": 0, "soguk": 26}.get(m, 34)
    sky = "".join(f'<circle cx="{rng.randint(0, 1200)}" cy="{rng.randint(5, 130)}" r="{rng.choice((.8, 1.2, 1.6))}"/>' for _ in range(60))
    snow = "" if m != "soguk" else '<g class="gs-snow" fill="#fff" opacity=".75">' + "".join(
        f'<circle cx="{rng.randint(0, 1200)}" cy="{rng.randint(-300, 300)}" r="{rng.choice((1.5, 2, 2.6))}"/>' for _ in range(150)) + "</g>"
    clouds = "" if m not in ("kapali", "soguk") else '<g fill="#dfe7f5" opacity=".22">' + "".join(
        f'<ellipse cx="{x}" cy="{y}" rx="{r}" ry="{r * .22:.0f}"/>' for x, y, r in
        ((620, 70, 150), (720, 88, 190), (930, 60, 170), (1060, 82, 160), (380, 95, 150))) + "</g>"
    houses, lights, x = "", "", 690
    while x < 1010:
        w, h = rng.randint(22, 40), rng.randint(34, 108)
        houses += f'<rect x="{x}" y="{268 - h}" width="{w}" height="{h + 40}"/>'
        lights += "".join(f'<rect x="{a}" y="{b}" width="4" height="6"/>' for a in range(x + 5, x + w - 6, 9)
                          for b in range(276 - h, 262, 12) if rng.random() < .62)
        x += w + 2
    wires = "".join(f"M-20 {y} Q150 {y + 44} 330 {y} Q500 {y + 44} 650 {y} Q850 {y + 48} 1050 {y} Q1140 {y + 30} 1230 {y - 4} "
                    for y in (162, 183))
    panels = "".join(f'<path d="M{a} 292 l16 -22 h42 l-10 22 z"/>' for a in range(400, 640, 58))
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 300" width="1200" height="300" preserveAspectRatio="xMaxYMax slice">{MOTION}
<defs><linearGradient id="gs-sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{top}"/><stop offset=".55" stop-color="{mid}"/><stop offset=".95" stop-color="{low}"/></linearGradient>
<radialGradient id="gs-glow"><stop offset="0" stop-color="#fff1c4" stop-opacity=".85"/><stop offset="1" stop-color="#ffcf70" stop-opacity="0"/></radialGradient></defs>
<rect width="1200" height="300" fill="url(#gs-sky)"/><g fill="#fff" opacity=".6">{sky}</g>
<circle cx="860" cy="150" r="{sun * 2.6:.0f}" fill="url(#gs-glow)"/><circle cx="860" cy="150" r="{sun}" fill="#fff0c2"/>{clouds}
<path d="M0 236 Q170 178 340 226 T700 214 T1010 226 T1200 196 V300 H0 Z" fill="{hill}" opacity=".62"/>
<g fill="#f3f6ff">{turbine(1088, 118, 118, sc.event_wind)}{turbine(1150, 150, 92, sc.event_wind)}</g>
<g fill="#0d1430">{houses}</g><g fill="#ffd069">{lights}</g>
<path d="M0 272 Q260 244 520 268 T1200 262 V300 H0 Z" fill="#0a1029"/>
<g fill="#24427e" stroke="#7fb0ff" stroke-width="1">{panels}</g>
<g fill="none" stroke="#0a1029" stroke-width="3">{pylon(330, 134, 160)}{pylon(650, 134, 160)}{pylon(1050, 134, 160)}</g>
<path d="{wires}" fill="none" stroke="#0a1029" stroke-width="1.6"/>
<path class="gs-current" d="{wires}" fill="none" stroke="#fff3b8" stroke-width="3" stroke-linecap="round" stroke-dasharray="14 146"/>{snow}</svg>"""
    image = base64.b64encode(svg.encode()).decode()
    return f"""<div class="gs-hero" style="background:{top}"><img alt="" src="data:image/svg+xml;base64,{image}"><div class="gs-copy"><h1>Şebeke Kalkanı</h1><p>Türkiye'nin elektriği sıcak dalgasına, kuraklığa veya yakıt kesintisine dayanır mı? Bir kriz seç, 20 yılın gerçek havasıyla 100 kez deneyelim.</p></div></div>"""


def verdict(short, years):
    """Her pencere bir deneme: sütunlar hava yılı, satırlar aynı yılın farklı arıza denemeleri."""
    n, bad, cols = len(short), int(sum(short)), len(set(years))
    per = n // cols
    cells = "".join(f'<i class="{"off" if short[c * per + r] else ""}" title="{years[c * per + r]} havası: '
                    f'{"elektrik yetmedi" if short[c * per + r] else "elektrik yetti"}"></i>' for r in range(per) for c in range(cols))
    title = f"{n} denemenin {bad} tanesinde elektrik yetmedi." if bad else f"{n} denemenin hepsinde elektrik yetti."
    note = "Kırmızı çerçeveli sönük pencerelerde talebin bir bölümü karşılanamadı." if bad else "Hiçbir pencere sönmedi."
    return (f'<div class="gs-verdict"><div><strong>{title}</strong><small>Her pencere bir deneme, her sütun bir yılın havası. {note}</small></div>'
            f'<div role="img" aria-label="{title}"><div class="gs-windows">{cells}</div>'
            f'<div class="gs-years"><span>{years[0]}</span><span>{years[-1]}</span></div></div></div>')
