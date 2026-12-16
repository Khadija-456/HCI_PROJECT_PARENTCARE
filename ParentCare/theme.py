"""Visual theme for Parent Care Companion (v6).
Kept in its own file so app.py stays readable. Everything here is presentation only."""
import base64, math


def _uri(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def _branch(x, y, length, angle, curve, n, leaf, fill, stem, lop, sop):
    """A leafy branch: a curved stem with paired leaves, drawn as SVG."""
    a = math.radians(angle)
    x2, y2 = x + length * math.cos(a), y + length * math.sin(a)
    cx = (x + x2) / 2 - curve * math.sin(a)
    cy = (y + y2) / 2 + curve * math.cos(a)
    out = [f'<path d="M{x:.0f} {y:.0f} Q{cx:.0f} {cy:.0f} {x2:.0f} {y2:.0f}" fill="none" '
           f'stroke="{stem}" stroke-opacity="{sop}" stroke-width="3" stroke-linecap="round"/>']

    def leaf_svg(px, py, deg, s):
        return (f'<g transform="translate({px:.0f} {py:.0f}) rotate({deg:.0f})">'
                f'<path d="M0 0 C{s*.25:.0f} {-s*.34:.0f} {s*.75:.0f} {-s*.34:.0f} {s:.0f} 0 '
                f'C{s*.75:.0f} {s*.34:.0f} {s*.25:.0f} {s*.34:.0f} 0 0Z" fill="{fill}" fill-opacity="{lop}"/>'
                f'<path d="M2 0 L{s*.9:.0f} 0" stroke="{stem}" stroke-opacity="{sop*.8:.2f}" stroke-width="1.4"/></g>')

    for i in range(n):
        t = (i + 1) / (n + 1)
        px = (1 - t) ** 2 * x + 2 * (1 - t) * t * cx + t ** 2 * x2
        py = (1 - t) ** 2 * y + 2 * (1 - t) * t * cy + t ** 2 * y2
        tx = 2 * (1 - t) * (cx - x) + 2 * t * (x2 - cx)
        ty = 2 * (1 - t) * (cy - y) + 2 * t * (y2 - cy)
        tang = math.degrees(math.atan2(ty, tx))
        s = leaf * (1.1 - 0.55 * t)
        out.append(leaf_svg(px, py, tang - 52, s))
        out.append(leaf_svg(px, py, tang + 52, s))
    out.append(leaf_svg(x2, y2, angle, leaf * .55))
    return "".join(out)


def _plus(x, y, s, col, op):
    return (f'<path d="M{x-s} {y}H{x+s}M{x} {y-s}V{y+s}" stroke="{col}" stroke-opacity="{op}" '
            f'stroke-width="3.5" stroke-linecap="round"/>')


def _heart(x, y, s, col, op):
    return (f'<path transform="translate({x} {y}) scale({s})" d="M0 7C-16 -6 -7 -18 0 -9C7 -18 16 -6 0 7Z" '
            f'fill="{col}" fill-opacity="{op}"/>')


def _rings(x, y, col, op, radii=(46, 78, 112)):
    return "".join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="none" stroke="{col}" stroke-opacity="{op/(1+i*.45):.2f}" stroke-width="1.6"/>'
                   for i, r in enumerate(radii))


def background_svg() -> str:
    G, D, A, C, S = "#10B981", "#0F766E", "#F59E0B", "#FB7185", "#38BDF8"
    parts = [
        '<defs><pattern id="dots" width="26" height="26" patternUnits="userSpaceOnUse">'
        f'<circle cx="2" cy="2" r="2.1" fill="{G}" fill-opacity=".26"/></pattern></defs>',
        # top-right botanical cluster
        _branch(1660, -30, 560, 158, 70, 9, 78, G, D, .20, .30),
        _branch(1640, 90, 380, 172, -50, 6, 58, "#34D399", D, .16, .24),
        # bottom-left cluster (warmer)
        _branch(340, 1050, 560, -24, -70, 9, 78, A, "#B45309", .17, .28),
        _branch(1680, 1060, 520, 206, 60, 8, 72, G, D, .16, .26),
        _branch(330, 1090, 300, -4, 40, 5, 52, G, D, .14, .22),
        # soft shapes
        _rings(1390, 190, G, .22), _rings(150, 800, A, .24, (60, 100, 142)),
        '<rect x="60" y="90" width="260" height="170" fill="url(#dots)"/>',
        '<rect x="1290" y="760" width="250" height="170" fill="url(#dots)"/>',
        # tiny care symbols
        _plus(520, 70, 11, D, .22), _plus(1180, 930, 10, D, .20), _plus(90, 470, 9, G, .26), _plus(1500, 520, 9, S, .30),
        _heart(950, 60, 1.3, C, .24), _heart(420, 930, 1.5, C, .22), _heart(1530, 380, 1.1, C, .24), _heart(60, 620, 1.2, C, .22),
        f'<circle cx="760" cy="960" r="7" fill="{S}" fill-opacity=".28"/>',
        f'<circle cx="1260" cy="70" r="6" fill="{A}" fill-opacity=".34"/>',
        f'<circle cx="330" cy="420" r="5" fill="{G}" fill-opacity=".3"/>',
    ]
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 1000" preserveAspectRatio="xMidYMid slice">{"".join(parts)}</svg>'


_CSS = r"""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@600;700;800&family=Noto+Naskh+Arabic:wght@400;600;700&family=Playfair+Display:wght@600;700&display=swap');
:root{
  --g1:#10B981; --g2:#059669; --g3:#0F766E; --deep:#0B3D2E; --ink:#10281D; --muted:#58706A;
  --mint:#E6F8EF; --sky:#0EA5E9; --amber:#F59E0B; --coral:#F43F5E; --violet:#8B5CF6;
  --line:rgba(16,185,129,.18); --card:rgba(255,255,255,.86);
}
/* ---------- fonts (DM Sans for Latin; Noto Naskh falls in automatically for Urdu letters) ---------- */
.stApp, .stApp div, .stApp p, .stApp label, .stApp li, .stApp input, .stApp textarea, .stApp button, .stApp b, .stApp small, .stApp h1, .stApp h2, .stApp h3, .stApp h4
{ font-family:'DM Sans','Noto Naskh Arabic',sans-serif; }
.stApp .page-title, .stApp .card-title, .stApp .big-num, .stApp .kpi-value, .stApp .chart-heading, .stApp .section-title, .stApp .brand, .stApp h1, .stApp h2, .stApp h3
{ font-family:'Plus Jakarta Sans','DM Sans','Noto Naskh Arabic',sans-serif; letter-spacing:-.3px; }
.stApp { font-size:16px; color:var(--ink); }

/* ---------- page background: gradient + soft colour glows + botanical line art ---------- */
.stApp {
  isolation:isolate;
  background:
    radial-gradient(ellipse 60% 50% at 100% 0%, rgba(16,185,129,.22), transparent 62%),
    radial-gradient(ellipse 55% 45% at 0% 100%, rgba(245,158,11,.17), transparent 62%),
    radial-gradient(ellipse 45% 40% at 55% 45%, rgba(14,165,233,.09), transparent 70%),
    linear-gradient(160deg, #F2FBF6 0%, #EAF6F1 45%, #F7FBF4 100%);
  background-attachment:fixed;
}
.stApp::before{
  content:""; position:fixed; inset:0; z-index:-1; pointer-events:none;
  background:url("__BG__") center/cover no-repeat;
}
[data-testid="stHeader"]{ background:transparent !important; }
[data-testid="stAppDeployButton"], .stDeployButton, #MainMenu, footer { visibility:hidden; }
.block-container{ max-width:1380px; padding-top:2.2rem; padding-bottom:3rem; }

/* ---------- sidebar: deep green gradient ---------- */
[data-testid="stSidebar"]{
  background:linear-gradient(185deg,#0B3D2E 0%,#0F5C45 52%,#14866A 100%) !important;
  border-right:none; box-shadow:6px 0 30px rgba(11,61,46,.18);
}
[data-testid="stSidebar"]::after{
  content:""; position:absolute; inset:auto -40px -40px auto; width:220px; height:220px; border-radius:50%;
  border:2px solid rgba(255,255,255,.08); box-shadow:0 0 0 28px rgba(255,255,255,.03), 0 0 0 56px rgba(255,255,255,.02); pointer-events:none;
}
[data-testid="stSidebar"] .brand{ color:#fff; font-size:20px; font-weight:800; padding:6px 4px 18px; display:flex; align-items:center; gap:11px; }
.brand-mark{ background:#fff; color:#059669; width:38px; height:38px; border-radius:13px; display:flex; align-items:center; justify-content:center; font-size:20px; font-weight:800; box-shadow:0 6px 16px rgba(0,0,0,.18); }
[data-testid="stSidebar"] .eyebrow{ color:#A7F3D0; }
[data-testid="stSidebar"] .stButton button{
  background:rgba(255,255,255,.08); border:1px solid rgba(255,255,255,.14); color:#E9FFF4; justify-content:flex-start;
  border-radius:14px; min-height:2.9rem; padding-left:14px; box-shadow:none;
}
[data-testid="stSidebar"] .stButton button > div, [data-testid="stSidebar"] .stButton button [data-testid="stButtonContent"]{ justify-content:flex-start !important; width:100%; text-align:left; gap:10px; }
[data-testid="stSidebar"] .stButton button span{ color:inherit !important; }
[data-testid="stSidebar"] .stButton button p{ color:inherit; font-size:15.5px; font-weight:600; }
[data-testid="stSidebar"] .stButton button:hover{ background:rgba(255,255,255,.17); border-color:rgba(255,255,255,.3); color:#fff; transform:translateX(3px); }
[data-testid="stSidebar"] .stButton button[kind="primary"], [data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-primary"]{
  background:#fff; color:#0B5D43; border-color:#fff; box-shadow:0 8px 20px rgba(0,0,0,.18);
}
[data-testid="stSidebar"] .stButton button[kind="primary"] p, [data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-primary"] p{ color:#0B5D43; font-weight:700; }
[data-testid="stSidebar"] label p{ color:#C9F5DE !important; font-weight:600; }
[data-testid="stSidebar"] .side-card{ background:rgba(255,255,255,.1); border:1px solid rgba(255,255,255,.16); border-radius:16px; padding:14px 15px; color:#E9FFF4; }
[data-testid="stSidebar"] .side-card b{ color:#fff; font-size:14px; }
[data-testid="stSidebar"] .side-card div{ font-size:13px; line-height:1.55; color:#CFF3E0; margin-top:3px; }

/* ---------- cards ---------- */
.card, [class*="st-key-card"]{
  background:var(--card); border:1px solid var(--line); border-radius:22px; padding:22px 24px;
  box-shadow:0 10px 34px rgba(15,92,69,.08), 0 1px 0 rgba(255,255,255,.9) inset; backdrop-filter:blur(10px);
  animation:fadeUp .45s ease both;
}
.card-title{ font-weight:800; font-size:18px; color:var(--ink); margin-bottom:4px; }
.chart-caption.fix{ min-height:44px; }
.chart-caption, .small-muted{ color:var(--muted); font-size:14px; line-height:1.55; }
.eyebrow{ color:var(--g2); text-transform:uppercase; letter-spacing:1.6px; font-size:11.5px; font-weight:800; }
.page-title{ font-size:32px; font-weight:800; color:var(--ink); margin:2px 0 0; line-height:1.15; }
.sub-title{ color:var(--muted); font-size:16px; margin-top:7px; line-height:1.55; }
.section-title{ font-size:22px; font-weight:800; color:var(--ink); margin:2px 0 12px; }
@keyframes fadeUp{ from{opacity:0; transform:translateY(10px);} to{opacity:1; transform:none;} }

/* ---------- pills ---------- */
.pill{ display:inline-flex; align-items:center; gap:6px; border-radius:30px; padding:5px 12px; font-size:12.5px; font-weight:700; }
.pill:before{ content:""; width:7px; height:7px; border-radius:50%; background:currentColor; }
.pill-green{ background:#D8F6E6; color:#047857; } .pill-orange{ background:#FEF0CC; color:#B45309; }
.pill-red{ background:#FFE1E6; color:#BE123C; } .pill-grey{ background:#ECF0F1; color:#5B6B70; }
.pill-blue{ background:#DDF1FD; color:#0369A1; }

/* ---------- greeting + status banner ---------- */
.date-chip{ background:linear-gradient(135deg,#fff,#E6F8EF); border:1px solid var(--line); border-radius:18px; padding:12px 18px; text-align:right; box-shadow:0 8px 22px rgba(15,92,69,.08); }
.date-chip b{ display:block; font-size:18px; color:var(--deep); margin-top:2px; }
.status{ display:flex; align-items:center; gap:16px; border-radius:22px; padding:18px 22px; color:#fff; position:relative; overflow:hidden; box-shadow:0 14px 34px rgba(0,0,0,.12); animation:fadeUp .45s ease both; }
.status:after{ content:""; position:absolute; right:-30px; top:-50px; width:190px; height:190px; border-radius:50%; background:rgba(255,255,255,.12); box-shadow:0 0 0 34px rgba(255,255,255,.07); }
.status.ok{ background:linear-gradient(120deg,#059669,#10B981 60%,#2DD4BF); }
.status.warn{ background:linear-gradient(120deg,#D97706,#F59E0B 60%,#FBBF24); }
.status.alert{ background:linear-gradient(120deg,#E11D48,#F43F5E 60%,#FB7185); }
.status .s-ico{ width:54px; height:54px; border-radius:18px; background:rgba(255,255,255,.22); display:flex; align-items:center; justify-content:center; font-size:28px; flex:0 0 54px; z-index:1; }
.status .s-title{ font-weight:800; font-size:20px; z-index:1; position:relative; }
.status .s-text{ font-size:15px; opacity:.95; margin-top:3px; z-index:1; position:relative; }

/* ---------- KPI tiles ---------- */
.kpi{ background:var(--card); border:1px solid var(--line); border-radius:22px; padding:18px 20px; box-shadow:0 10px 30px rgba(15,92,69,.08); backdrop-filter:blur(10px); animation:fadeUp .5s ease both; min-height:124px; transition:transform .2s ease, box-shadow .2s ease; }
.kpi:hover{ transform:translateY(-3px); box-shadow:0 16px 38px rgba(15,92,69,.14); }
.kpi-row{ display:flex; align-items:flex-end; justify-content:space-between; gap:10px; margin-top:4px; }
.kpi-ico{ width:46px; height:46px; border-radius:15px; display:flex; align-items:center; justify-content:center; font-size:22px; flex:0 0 46px; color:#fff; box-shadow:0 10px 20px rgba(0,0,0,.14); }
.kpi-ico.g{ background:linear-gradient(135deg,#34D399,#059669); } .kpi-ico.b{ background:linear-gradient(135deg,#38BDF8,#0284C7); }
.kpi-ico.r{ background:linear-gradient(135deg,#FB7185,#E11D48); } .kpi-ico.v{ background:linear-gradient(135deg,#A78BFA,#7C3AED); }
.kpi-ico.a{ background:linear-gradient(135deg,#FCD34D,#F59E0B); }
.kpi-label{ color:var(--muted); font-size:13.5px; font-weight:600; }
.kpi-value{ font-size:26px; white-space:nowrap; font-weight:800; color:var(--ink); line-height:1.15; }
.kpi-note{ color:var(--muted); font-size:13px; margin-top:1px; }

/* ---------- chart legends ---------- */
.legend{ display:flex; gap:16px; flex-wrap:wrap; justify-content:center; margin-top:2px; font-size:14px; color:var(--ink); font-weight:600; }
.legend i{ display:inline-block; width:11px; height:11px; border-radius:50%; margin-right:7px; }

/* ---------- journal / schedule rows ---------- */
.row{ display:flex; gap:14px; align-items:center; padding:13px 0; border-bottom:1px dashed rgba(16,185,129,.22); }
.row:last-child{ border-bottom:none; }
.row-ico{ width:44px; height:44px; border-radius:15px; display:flex; align-items:center; justify-content:center; font-size:20px; flex:0 0 44px; }
.row-ico.g{ background:#D8F6E6; } .row-ico.a{ background:#FEF0CC; } .row-ico.r{ background:#FFE1E6; } .row-ico.b{ background:#DDF1FD; }
.row-main{ flex:1; min-width:0; } .row-title{ font-weight:700; font-size:15.5px; color:var(--ink); }
.row-sub{ color:var(--muted); font-size:14px; margin-top:2px; } .row-time{ color:var(--muted); font-size:13px; font-weight:600; white-space:nowrap; }

/* ---------- notices / chat ---------- */
.notice{ background:linear-gradient(120deg,#FFF7E0,#FFF1CC); border:1px solid #FBE3A1; border-radius:16px; padding:14px 18px; color:#8A5A0B; font-size:15px; }
.chat-bubble{ padding:12px 16px; border-radius:18px; margin:6px 0; font-size:15.5px; max-width:82%; line-height:1.55; width:fit-content; animation:fadeUp .3s ease both; }
.chat-parent{ background:#fff; border:1px solid var(--line); color:var(--ink); border-bottom-left-radius:5px; }
.chat-bot{ background:linear-gradient(135deg,#10B981,#059669); color:#fff; border-bottom-right-radius:5px; margin-left:auto; box-shadow:0 8px 18px rgba(5,150,105,.25); }
.chat-who{ font-size:12.5px; color:var(--muted); margin-top:8px; font-weight:600; }

/* ---------- buttons + inputs ---------- */
div.stButton > button, .stFormSubmitButton > button{
  border-radius:14px; font-weight:700; font-size:15.5px; min-height:2.9rem; border:1px solid rgba(16,185,129,.28);
  background:rgba(255,255,255,.92); color:#0B5D43; transition:all .18s ease;
}
div.stButton > button:hover, .stFormSubmitButton > button:hover{ border-color:var(--g1); color:#047857; transform:translateY(-2px); box-shadow:0 10px 22px rgba(16,185,129,.18); }
div.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"], div.stButton > button[data-testid="stBaseButton-primary"], .stFormSubmitButton > button[data-testid="stBaseButton-primaryFormSubmit"]{
  background:linear-gradient(135deg,#10B981,#059669); border:none; color:#fff; box-shadow:0 10px 22px rgba(5,150,105,.28);
}
div.stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primary"]:hover{ color:#fff; filter:brightness(1.06); }
div.stButton > button[kind="primary"] p, .stFormSubmitButton > button[kind="primary"] p{ color:#fff; }
.stTextInput input, .stTextArea textarea, .stDateInput input, .stTimeInput input, .stSelectbox div[data-baseweb="select"] > div{
  border-radius:13px !important; background:#fff !important; font-size:16px !important; border-color:rgba(16,185,129,.25) !important;
}
.stTextInput label p, .stSelectbox label p, .stTimeInput label p{ font-weight:600; color:var(--ink); font-size:14.5px; }
[data-testid="stForm"]{ border:none !important; padding:0 !important; background:transparent !important; }
[data-testid="stAlert"]{ border-radius:16px; }
hr{ border-color:var(--line); }

/* ---------- welcome ---------- */
.welcome-hero{ position:relative; min-height:690px; border-radius:30px; overflow:hidden; display:flex; align-items:flex-start;
  padding:clamp(34px,6vw,84px); padding-top:clamp(52px,10vh,110px); box-shadow:0 26px 64px rgba(8,60,43,.30); background-size:cover; background-position:center; }
.welcome-copy{ max-width:600px; color:#fff; }
.welcome-copy .chip{ display:inline-block; background:rgba(255,255,255,.16); border:1px solid rgba(255,255,255,.3); backdrop-filter:blur(6px); color:#D1FAE5; font-size:12px; font-weight:800; letter-spacing:1.6px; padding:7px 14px; border-radius:30px; }
.welcome-copy h1{ color:#fff !important; font-family:'Playfair Display',serif !important; font-size:clamp(40px,5vw,66px) !important; line-height:1.05 !important; letter-spacing:-1.4px; margin:18px 0 16px !important; }
.welcome-copy p{ color:#ECFDF5; font-size:18px; line-height:1.7; max-width:560px; }
.welcome-copy .pick{ font-size:16px; font-weight:700; color:#fff; margin-top:26px; }
.st-key-welcome_actions{ margin-top:-168px; position:relative; z-index:6; padding:0 clamp(34px,6vw,84px); max-width:700px; }
.st-key-welcome_actions button{ min-height:3.3rem; font-size:16.5px; }
.st-key-welcome_actions button[kind="secondary"], .st-key-welcome_actions button[data-testid="stBaseButton-secondary"]{ background:rgba(255,255,255,.18); color:#fff; border:1px solid rgba(255,255,255,.55); backdrop-filter:blur(8px); }
.st-key-welcome_actions button[kind="secondary"] p, .st-key-welcome_actions button[data-testid="stBaseButton-secondary"] p{ color:#fff; }
.welcome-foot{ text-align:center; color:var(--muted); font-size:14px; margin-top:26px; }

/* ---------- role cards / setup ---------- */
.role-ico{ width:84px; height:84px; border-radius:28px; margin:2px auto 14px; display:flex; align-items:center; justify-content:center; font-size:42px; box-shadow:0 14px 28px rgba(0,0,0,.12); }
.role-ico.a{ background:linear-gradient(135deg,#A7F3D0,#34D399); } .role-ico.b{ background:linear-gradient(135deg,#FDE68A,#FBBF24); }
.role-title{ font-family:'Plus Jakarta Sans',sans-serif; font-size:22px; font-weight:800; margin:6px 0 8px; color:var(--ink); text-align:center; }
.role-desc{ font-size:15.5px; line-height:1.65; color:var(--muted); text-align:center; margin-bottom:14px; }
.digit-row{ display:flex; gap:10px; justify-content:center; margin:20px 0 14px; flex-wrap:wrap; }
.digit{ width:54px; height:68px; border-radius:16px; background:linear-gradient(160deg,#fff,#E6F8EF); border:1.5px solid rgba(16,185,129,.4); display:flex; align-items:center; justify-content:center; font-size:32px; font-weight:800; color:#047857; box-shadow:0 10px 20px rgba(16,185,129,.15); }

/* ---------- parent view ---------- */
.parent-hero{ border-radius:28px; padding:28px 30px; color:#fff; position:relative; overflow:hidden; background:linear-gradient(125deg,#047857 0%,#10B981 58%,#5EEAD4 100%); box-shadow:0 18px 40px rgba(5,150,105,.28); }
.parent-hero:after{ content:""; position:absolute; }
.parent-hero h2{ color:#fff !important; font-size:32px; margin:8px 0 6px; } .parent-hero p{ color:#ECFDF5; font-size:17px; margin:0; }
.ring{ --p:0; width:84px; height:84px; border-radius:50%; display:flex; align-items:center; justify-content:center; flex:0 0 84px;
  background:conic-gradient(#10B981 calc(var(--p)*1%), #D9EFE5 0); position:relative; }
.ring:before{ content:""; position:absolute; inset:9px; border-radius:50%; background:#fff; }
.ring b{ position:relative; font-size:20px; color:#047857; }
[class*="st-key-tile_"] button{ min-height:122px !important; border-radius:24px !important; border:none !important; box-shadow:0 14px 28px rgba(0,0,0,.15) !important; }
[class*="st-key-tile_"] button p{ font-size:21px !important; font-weight:800 !important; color:#fff !important; line-height:1.3; }
.st-key-tile_taken button{ background:linear-gradient(135deg,#34D399,#059669) !important; }
.st-key-tile_unwell button{ background:linear-gradient(135deg,#FCD34D,#F59E0B) !important; }
.st-key-tile_help button{ background:linear-gradient(135deg,#FB7185,#E11D48) !important; }
.st-key-tile_good button{ background:linear-gradient(135deg,#38BDF8,#0284C7) !important; }
[class*="st-key-tile_take_"] button{ background:linear-gradient(135deg,#34D399,#059669) !important; min-height:84px !important; }
[class*="st-key-tile_"] button:hover{ transform:translateY(-4px) scale(1.01) !important; filter:brightness(1.05); }

/* ---------- misc ---------- */
.foot{ text-align:center; color:var(--muted); font-size:13px; padding:26px 0 0; letter-spacing:.4px; }
@media (max-width:700px){
  .page-title{ font-size:26px; } .welcome-copy p{ font-size:16px; } .kpi-value{ font-size:26px; }
  .st-key-welcome_actions{ margin-top:-210px; } .welcome-hero{ min-height:760px; }
}
</style>
"""

_URDU_FLOW = """<style>
.stApp label, .stApp [data-testid="stForm"] label p, .role-desc, .role-title, .page-title, .sub-title{ direction:rtl; text-align:right; }
.role-desc, .role-title{ text-align:center; direction:rtl; }
.stApp, .stApp div, .stApp p, .stApp button{ line-height:1.9; }
</style>"""


def build_css() -> str:
    return _CSS.replace("__BG__", _uri(background_svg()))


def hero_css(b64_jpg: str | None) -> str:
    shade = "linear-gradient(95deg,rgba(6,44,32,.88) 0%,rgba(6,44,32,.62) 46%,rgba(6,44,32,.08) 100%)"
    img = f',url("data:image/jpeg;base64,{b64_jpg}")' if b64_jpg else ",linear-gradient(135deg,#0F766E,#10B981)"
    return f"<style>.welcome-hero{{background-image:{shade}{img};}}</style>"


def narrow_css(px: int) -> str:
    return f"<style>.block-container{{max-width:{px}px;}}</style>"


def urdu_flow_css() -> str:
    return _URDU_FLOW
