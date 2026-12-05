import numpy as np
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

st.set_page_config(page_title="Hour to Crore · XYZ Steel", layout="wide",
                   initial_sidebar_state="collapsed")

NAVY = "#0F2B46"
STEEL = "#3E6A93"
TEAL = "#1C9AA3"
MOLTEN = "#F26B1D"
GOLD = "#E8B400"
RED = "#E5484D"
GREEN = "#22A06B"
SLATE = "#5B6B7C"
GRID = "#E3E9EF"
PANEL = "#0B1D30"

# ------------------------------------------------------------------------------------
# MODEL (calibrated to the ARTHA deck and Excel model: FY18 EBITDA 195, ask 1,636)
# ------------------------------------------------------------------------------------
CM = 0.204                      # contribution margin
LINK = 5 / 115                  # scrap points per breakdown hour (Plant A to Plant B)
PL = {
    "A": dict(bd=95, rej=4.0, perf=0.8520, rev=502.45, tbd=72, trej=2.5, tperf=0.88),
    "B": dict(bd=210, rej=9.0, perf=0.8378, rev=355.39, tbd=125, trej=4.5, tperf=0.87),
    "C": dict(bd=165, rej=7.0, perf=0.8509, rev=392.16, tbd=100, trej=3.5, tperf=0.88),
}
for p in PL.values():
    p["vol"] = 12 * p["rev"] / (12 * (720 - p["bd"])) * CM          # EBITDA a year per hour a month
    p["sscut"] = (p["rej"] - LINK * (p["bd"] - p["tbd"])) - p["trej"]  # Six Sigma cut beyond the link

Q_PLAN, MAINT_PLAN, COATED, ENERGY, PACK = 18.593, 6.199, 12.214, 16.285, 9.500
BASE18 = 132.196
HRS_PLAN = sum(p["bd"] - p["tbd"] for p in PL.values())
Q_DEN = sum(p["rev"] * (p["rej"] - p["trej"]) for p in PL.values())
U_PLAN = sum((p["bd"] - p["tbd"]) * p["vol"] for p in PL.values())
MARKET = BASE18 - U_PLAN - 90
FP98 = [8.810, 75.751, 104.151, 85.226, 100.232]
FA = [20.210, 23.995, 16.834, 19.596, 22.444]
E20_PLAN, E20_ASIS = 254.6, 110.408


def plant_state(bd, ss, interlock):
    out = {}
    for k, p in PL.items():
        rej = max(0.5, p["rej"] - LINK * (p["bd"] - bd[k]) - ss * p["sscut"])
        perf = p["tperf"] if interlock else p["perf"]
        oee = (1 - bd[k] / 720) * (1 - rej / 100) * perf
        out[k] = dict(bd=bd[k], rej=rej, perf=perf, oee=oee)
    return out


def ebitda18(bd, ss, interlock, energy, pack):
    stt = plant_state(bd, ss, interlock)
    uptime = sum((p["bd"] - bd[k]) * p["vol"] for k, p in PL.items())
    quality = Q_PLAN * sum(p["rev"] * (p["rej"] - stt[k]["rej"]) for k, p in PL.items()) / Q_DEN
    maint = MAINT_PLAN * sum(p["bd"] - bd[k] for k, p in PL.items()) / HRS_PLAN
    parts = {"Market growth": MARKET, "More running hours": uptime, "Less scrap": quality,
             "Lower repair cost": maint, "Grade-speed interlock": COATED * interlock,
             "Energy programme": ENERGY * energy, "Packaging and buying": PACK * pack}
    return 90 + sum(parts.values()), parts, stt


def hour_value(k):
    p = PL[k]
    return p["vol"] + Q_PLAN * p["rev"] * LINK / Q_DEN + MAINT_PLAN / HRS_PLAN


def syn_pv(run, w, mult):
    ph = [0.3, 0.7, 1.0]
    return sum(run * f / (1 + w) ** (i + 1) for i, f in enumerate(ph)) + run * mult / (1 + w) ** 3 - 70 / (1 + w)


def board(e18, w, mult, real, share, wc):
    pvf = sum(c / (1 + w) ** (i + 1) for i, c in enumerate(FP98[:3])) - (wc - 88) / 365 * 1250 / (1 + w) ** 2
    s_now = syn_pv(87.3 * real, w, mult)
    s_18 = syn_pv(76.3 * real, w, mult)
    sell_now = 90 * mult + s_now * share
    floor18 = e18 * mult
    ask18 = floor18 + s_18 * share
    ceil18 = floor18 + s_18
    wait = pvf + ask18 / (1 + w) ** 3
    be = ((sell_now - pvf) * (1 + w) ** 3 - s_18 * share) / mult
    keep_asis = sum(c / (1 + w) ** (i + 1) for i, c in enumerate(FA)) + E20_ASIS * mult / (1 + w) ** 5
    keep_plan = (sum(c / (1 + w) ** (i + 1) for i, c in enumerate(FP98)) + E20_PLAN * e18 / 195 * mult / (1 + w) ** 5
                 - (wc - 88) / 365 * 1250 / (1 + w) ** 2)
    return dict(sell_now=sell_now, floor18=floor18, ask18=ask18, ceil18=ceil18, wait=wait, be=be,
                keep_asis=keep_asis, keep_plan=keep_plan, gap=wait - sell_now)


# ------------------------------------------------------------------------------------
# STATE
# ------------------------------------------------------------------------------------
PRESETS = {
    "Nothing improves": dict(bdA=95, bdB=210, bdC=165, ss=0, il=False, en=False, pk=False, wc=126),
    "Half way": dict(bdA=84, bdB=168, bdC=133, ss=50, il=True, en=False, pk=False, wc=107),
    "Our plan": dict(bdA=72, bdB=125, bdC=100, ss=100, il=True, en=True, pk=True, wc=88),
}
BOARD0 = dict(dl=100, w=12.5, mult=7.6, real=100, share=33)
for k, v in {**PRESETS["Our plan"], **BOARD0}.items():
    st.session_state.setdefault(k, v)


def set_preset(name):
    for k, v in PRESETS[name].items():
        st.session_state[k] = v


def stress():
    st.session_state.update(dl=80, w=15.0, mult=7.6, real=80, share=33)


def reset_board():
    st.session_state.update(**BOARD0)


S = st.session_state
BD = {"A": S.bdA, "B": S.bdB, "C": S.bdC}
E18, PARTS, STT = ebitda18(BD, S.ss / 100, S.il, S.en, S.pk)
E18x = E18 * S.dl / 100
SHARE = 1 / 3 if S.share == 33 else S.share / 100
BRD = board(E18x, S.w / 100, S.mult, S.real / 100, SHARE, S.wc)
HV_B = hour_value("B") * S.mult

# ------------------------------------------------------------------------------------
# STYLE
# ------------------------------------------------------------------------------------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Montserrat:wght@500;600;700;800;900&family=Inter:wght@400;500;600;700&display=swap');
header[data-testid="stHeader"], #MainMenu, footer {display:none !important;}
.stApp {background:#F2F5F8;}
.block-container {padding-top:1rem; padding-bottom:2rem; max-width:1440px;}
.stApp, .stApp p, .stApp li, .stApp label, .stApp span {font-family:'Inter',sans-serif; color:#0F2B46;}
h1,h2,h3,h4 {font-family:'Montserrat',sans-serif !important; color:#0F2B46 !important;}

.topbar {background:linear-gradient(105deg,#0B1D30 0%,#0F2B46 45%,#3E6A93 100%); border-radius:20px;
  padding:18px 26px 16px; display:flex; align-items:center; justify-content:space-between; margin-bottom:14px;
  box-shadow:0 10px 28px rgba(11,29,48,.22); position:relative; overflow:hidden;}
.topbar::after {content:""; position:absolute; left:0; right:0; bottom:0; height:5px;
  background:linear-gradient(90deg,#F26B1D,#E8B400 50%,#F26B1D);}
.brand {font-family:'Montserrat'; font-weight:900; font-size:1.75rem; color:#fff !important; letter-spacing:1.5px;}
.brand span {color:#F59A5B !important;}
.brand small {display:block; font-weight:500; font-size:.82rem; letter-spacing:.5px; color:#C9D8E6 !important; margin-top:2px;}
.live {font-family:'Montserrat'; font-weight:700; font-size:.78rem; color:#fff !important; background:rgba(255,255,255,.12);
  padding:8px 15px; border-radius:30px; letter-spacing:1.2px; border:1px solid rgba(255,255,255,.18);}
.live b {color:#5BE3A0 !important; animation:blink 1.4s infinite;}
@keyframes blink {50% {opacity:.25;}}

.kpi {background:#fff; border-radius:16px; padding:13px 18px 12px; box-shadow:0 3px 14px rgba(15,43,70,.07);
  border-top:4px solid #1C9AA3; height:100%;}
.kpi .l {font-size:.74rem; font-weight:700; color:#5B6B7C !important; text-transform:uppercase; letter-spacing:.7px;}
.kpi .v {font-family:'Montserrat'; font-weight:800; font-size:1.85rem; color:#0F2B46 !important; line-height:1.15;}
.kpi .s {font-size:.8rem; color:#5B6B7C !important;}
.kpi.hot {background:linear-gradient(135deg,#F26B1D 0%,#D9480F 100%); border-top-color:#E8B400;}
.kpi.hot .l, .kpi.hot .v, .kpi.hot .s {color:#fff !important;}

[data-testid="stTab"] {height:46px; border-radius:12px; padding:0 24px !important; margin-right:8px; background:#fff;
  box-shadow:0 2px 8px rgba(15,43,70,.06);}
[data-testid="stTab"] p {font-family:'Montserrat' !important; font-weight:700; font-size:.98rem; color:#5B6B7C !important;}
[data-testid="stTab"][aria-selected="true"] {background:#0F2B46 !important;}
[data-testid="stTab"][aria-selected="true"] p {color:#fff !important;}
[data-baseweb="tab-highlight"], [data-baseweb="tab-border"], .react-aria-SelectionIndicator {display:none !important;}
[data-testid="stTabs"] [role="tablist"] {border-bottom:none !important; gap:0;}
[data-testid="stSlider"] [role="group"] > div:first-child {filter:hue-rotate(22deg) saturate(1.15);}
[data-testid="stCheckbox"] label > div:first-of-type {filter:hue-rotate(22deg) saturate(1.15);}

[class*="st-key-card"] {background:#fff; border:none !important; padding:18px 20px; border-radius:18px;
  box-shadow:0 3px 14px rgba(15,43,70,.07);}
[class*="st-key-dark"] {background:#0B1D30; border-radius:20px; padding:16px 18px 6px; box-shadow:0 10px 30px rgba(11,29,48,.25);}
.ctl {font-family:'Montserrat'; font-weight:800; font-size:.8rem; letter-spacing:1px; color:#3E6A93 !important;
  text-transform:uppercase; margin:6px 0 2px;}
.h {font-family:'Montserrat'; font-weight:800; font-size:1.08rem; color:#0F2B46 !important; margin:0 0 2px;}
.sub {font-size:.84rem; color:#5B6B7C !important; margin-bottom:6px;}

.dh {display:flex; justify-content:space-between; align-items:flex-end; margin-bottom:4px;}
.dh .t {font-family:'Montserrat'; font-weight:800; color:#fff !important; font-size:1.05rem; letter-spacing:.8px;}
.dh .t small {display:block; font-family:'Inter'; font-weight:500; color:#8FA6BC !important; font-size:.8rem; letter-spacing:0;}
.legend {display:flex; gap:16px; flex-wrap:wrap; font-size:.8rem;}
.legend span {color:#C9D8E6 !important;}
.legend i {display:inline-block; width:12px; height:12px; border-radius:3px; margin-right:6px; vertical-align:-1px;}

.road {display:flex; gap:0; margin-top:12px;}
.road div {flex:1; padding:10px 12px; background:#fff; border-top:4px solid #C9D3DD; font-size:.8rem; color:#5B6B7C !important;}
.road div b {display:block; font-family:'Montserrat'; color:#0F2B46 !important; font-size:.88rem;}
.road div:first-child {border-radius:14px 0 0 14px;} .road div:last-child {border-radius:0 14px 14px 0;}

.hero {background:linear-gradient(135deg,#0F2B46 0%,#16395C 60%,#1E4A73 100%); border-radius:20px; padding:20px 24px;
  display:flex; gap:22px; align-items:center; box-shadow:0 10px 28px rgba(15,43,70,.22); position:relative; overflow:hidden;}
.hero .big {font-family:'Montserrat'; font-weight:900; font-size:3.4rem; line-height:1; color:#F59A5B !important; white-space:nowrap;}
.hero .big small {font-size:1.2rem; color:#F59A5B !important;}
.hero .txt {color:#fff !important; font-size:1.02rem; line-height:1.4;}
.hero .txt b {color:#fff !important; font-family:'Montserrat';}
.hero .chips {display:flex; gap:8px; margin-top:8px; flex-wrap:wrap;}
.hero .chips span {background:rgba(255,255,255,.1); border:1px solid rgba(255,255,255,.18); border-radius:20px;
  padding:4px 11px; font-size:.78rem; color:#DCE7F1 !important;}

.chain {display:flex; align-items:stretch; gap:6px; margin:14px 0 6px;}
.lk {flex:1; background:#fff; border-radius:16px; padding:12px 14px; box-shadow:0 3px 14px rgba(15,43,70,.07);
  border-bottom:4px solid #1C9AA3;}
.lk .n {font-size:.7rem; font-weight:700; letter-spacing:.7px; color:#5B6B7C !important; text-transform:uppercase;}
.lk .v {font-family:'Montserrat'; font-weight:800; font-size:1.5rem; color:#0F2B46 !important; line-height:1.2;}
.lk .d {font-size:.78rem; font-weight:600;}
.arw {display:flex; align-items:center; font-size:1.4rem; color:#F26B1D !important; font-weight:900;}

.verdict {border-radius:20px; padding:18px 26px; display:flex; justify-content:space-between; align-items:center;
  box-shadow:0 10px 28px rgba(15,43,70,.18); margin-bottom:14px;}
.verdict .a {font-family:'Montserrat'; font-weight:900; font-size:1.7rem; color:#fff !important; letter-spacing:.5px;}
.verdict .a small {display:block; font-family:'Inter'; font-weight:500; font-size:.9rem; color:rgba(255,255,255,.85) !important; letter-spacing:0;}
.verdict .b {text-align:right; font-family:'Montserrat'; font-weight:900; font-size:2.3rem; color:#fff !important; line-height:1;}
.verdict .b small {display:block; font-family:'Inter'; font-weight:600; font-size:.78rem; color:rgba(255,255,255,.85) !important;
  letter-spacing:.6px; text-transform:uppercase; margin-top:4px;}

div.stButton > button {border-radius:12px; font-family:'Montserrat'; font-weight:700; border:1.5px solid #D5DEE7; min-height:42px;}
div.stButton > button p {font-family:'Montserrat' !important; font-weight:700;}
div.stButton > button[kind="primary"] {background:#F26B1D; border-color:#F26B1D;}
div.stButton > button[kind="primary"] p {color:#fff !important;}
[data-testid="stSlider"] label p, [data-testid="stCheckbox"] label p {font-weight:600; font-size:.88rem;}
</style>
""", unsafe_allow_html=True)


def kpi(col, label, value, sub="", color=TEAL, hot=False):
    col.markdown(f"<div class='kpi{' hot' if hot else ''}' style='border-top-color:{color}'><div class='l'>{label}</div>"
                 f"<div class='v'>{value}</div><div class='s'>{sub}</div></div>", unsafe_allow_html=True)


def cr(x):
    return f"₹{x:,.0f} Cr"


def clean(fig, h, dark=False):
    ink = "#E6EEF5" if dark else NAVY
    fig.update_layout(height=h, margin=dict(l=8, r=8, t=10, b=8), paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", font=dict(family="Inter", color=ink, size=13), showlegend=False)
    return fig


CFG = {"displayModeBar": False}

# ------------------------------------------------------------------------------------
# HEADER + LIVE STRIP
# ------------------------------------------------------------------------------------
st.markdown("""<div class='topbar'><div class='brand'>HOUR <span>TO</span> CRORE
<small>XYZ Steel turnaround console · Team ARTHA · IMT Hyderabad Episteme</small></div>
<div class='live'><b>●</b> LIVE MODEL</div></div>""", unsafe_allow_html=True)

wait_wins = BRD["gap"] >= 0
k1, k2, k3, k4 = st.columns(4)
kpi(k1, "1 hour of Plant B downtime", f"₹{HV_B:.1f} Cr", "off the FY18 sale price, per hour a month", hot=True)
kpi(k2, "FY18 EBITDA", cr(E18x), f"{E18x / 1596.6 * 100:.1f}% margin · today ₹90 Cr at 7.2%", color=STEEL)
kpi(k3, "Price we ask GSC in FY18", cr(BRD["ask18"]), f"in today's money {cr(BRD['wait'])}", color=GOLD)
kpi(k4, "Board call", "Wait, sell FY18" if wait_wins else "Sell now",
    f"{'+' if wait_wins else '−'}{cr(abs(BRD['gap']))} against selling today", color=GREEN if wait_wins else RED)
st.write("")

tab1, tab2, tab3 = st.tabs(["Plant floor", "Hour to Crore", "Board call"])

# ====================================================================================
# 1. PLANT FLOOR: 24 months of the turnaround, played live
# ====================================================================================
with tab1:
    N = 72
    rng = np.random.default_rng(7)
    RANK = {k: rng.permutation(N) / N for k in PL}
    START = {"B": 0, "C": 6, "A": 12}

    def ease(x):
        x = min(max(x, 0.0), 1.0)
        return x * x * (3 - 2 * x)

    def month_state(m):
        s = {}
        for k, p in PL.items():
            t = ease((m - START[k]) / 12)
            bd = p["bd"] - t * (p["bd"] - p["tbd"])
            rej = p["rej"] - LINK * (p["bd"] - bd) - ease((m - 3) / 18) * p["sscut"]
            perf = p["perf"] + ease((m - 2) / 14) * (p["tperf"] - p["perf"])
            s[k] = dict(bd=bd, rej=rej, perf=perf, oee=(1 - bd / 720) * (1 - rej / 100) * perf)
        return s

    def grid(s):
        z = []
        for k in ["C", "B", "A"]:
            v = s[k]
            stop = round(v["bd"] / 10)
            run = N - stop
            scrap = round(run * v["rej"] / 100)
            slow = round((run - scrap) * (1 - v["perf"]))
            c1, c2, c3 = stop / N, (stop + scrap) / N, (stop + scrap + slow) / N
            r = RANK[k]
            z.append(np.where(r < c1, 3, np.where(r < c2, 2, np.where(r < c3, 1, 0))).tolist())
        return z

    months = list(range(25))
    states = [month_state(m) for m in months]
    avg = [np.mean([s[k]["oee"] for k in PL]) * 100 for s in states]
    CS = [[0, "#1FBF8F"], [0.25, "#1FBF8F"], [0.25, "#4C6A88"], [0.5, "#4C6A88"],
          [0.5, "#F5A524"], [0.75, "#F5A524"], [0.75, "#F0464B"], [1, "#F0464B"]]

    def stage(m):
        live = [k for k in ["B", "C", "A"] if m >= START[k]]
        return "TPM live in Plant " + ", ".join(live) if live else "Starting TPM"

    def notes(m, s):
        ann = [dict(text=f"<b>MONTH {m}</b>  ·  {stage(m)}", x=0, y=1.07, xref="paper", yref="paper",
                    showarrow=False, xanchor="left", font=dict(family="Montserrat", size=15, color="#FFFFFF"))]
        for i, k in enumerate(["C", "B", "A"]):
            v = s[k]
            ann.append(dict(text=f"<b>{v['oee'] * 100:.0f}%</b> OEE · {v['bd']:.0f} h stopped · {v['rej']:.1f}% scrap",
                            x=1.0, xref="paper", y=i, yref="y", xanchor="left", showarrow=False,
                            font=dict(size=12, color="#C9D8E6"), xshift=10))
        for txt, x in [("<b>OEE BY PLANT</b>  ·  grey tick = today", 0), ("<b>AVERAGE OEE, MONTH BY MONTH</b>", 0.47)]:
            ann.append(dict(text=txt, x=x, xref="paper", y=0.5, yref="paper", showarrow=False, xanchor="left",
                            font=dict(family="Montserrat", size=12, color="#8FA6BC")))
        return ann

    fig = make_subplots(rows=2, cols=2, specs=[[{"colspan": 2}, None], [{}, {}]], row_heights=[0.45, 0.55],
                        vertical_spacing=0.13, horizontal_spacing=0.08, column_widths=[0.42, 0.58])
    s0 = states[0]
    fig.add_trace(go.Heatmap(z=grid(s0), y=["Plant C", "Plant B", "Plant A"], colorscale=CS, zmin=-0.5, zmax=3.5,
                             showscale=False, xgap=3, ygap=7, hoverinfo="skip"), 1, 1)
    plants = ["Plant A", "Plant B", "Plant C"]
    fig.add_trace(go.Bar(x=plants, y=[s0[k]["oee"] * 100 for k in PL], marker_color="#1FBF8F",
                         text=[f"{s0[k]['oee'] * 100:.0f}%" for k in PL], textposition="outside",
                         textfont=dict(color="#FFFFFF", size=14, family="Montserrat"), width=0.55, hoverinfo="skip"), 2, 1)
    fig.add_trace(go.Scatter(x=[0], y=[avg[0]], mode="lines+markers", line=dict(color="#F59A5B", width=4, shape="spline"),
                             marker=dict(size=[12], color="#F59A5B"), hoverinfo="skip"), 2, 2)
    fig.add_trace(go.Scatter(x=plants, y=[71, 54, 61], mode="markers",
                             marker=dict(symbol="line-ew-open", size=46, line=dict(width=3, color="#8FA6BC")),
                             hoverinfo="skip"), 2, 1)
    fig.add_hline(y=73, line=dict(color="#5BE3A0", dash="dot", width=2), row=2, col=2)

    frames = []
    for m, s in zip(months, states):
        frames.append(go.Frame(name=str(m), traces=[0, 1, 2], layout=dict(annotations=notes(m, s) + [
            dict(text="Target 73%", x=0.02, xref="x3 domain", y=74.5, yref="y3", showarrow=False, xanchor="left",
                 font=dict(color="#5BE3A0", size=12))]),
            data=[go.Heatmap(z=grid(s)),
                  go.Bar(y=[s[k]["oee"] * 100 for k in PL], text=[f"{s[k]['oee'] * 100:.0f}%" for k in PL]),
                  go.Scatter(x=months[:m + 1], y=avg[:m + 1],
                             marker=dict(size=[0] * m + [12], color="#F59A5B"))]))
    fig.frames = frames
    fig.update_layout(annotations=notes(0, s0) + [dict(text="Target 73%", x=0.02, xref="x3 domain", y=74.5, yref="y3",
                                                       showarrow=False, xanchor="left",
                                                       font=dict(color="#5BE3A0", size=12))])
    fig.update_xaxes(visible=False, row=1, col=1)
    fig.update_yaxes(tickfont=dict(family="Montserrat", size=13, color="#FFFFFF"), row=1, col=1)
    fig.update_yaxes(range=[0, 92], showgrid=True, gridcolor="#1C3550", ticksuffix="%", tickfont=dict(color="#8FA6BC"),
                     row=2, col=1)
    fig.update_xaxes(tickfont=dict(family="Montserrat", color="#FFFFFF", size=13), row=2, col=1)
    fig.update_yaxes(range=[58, 77], showgrid=True, gridcolor="#1C3550", ticksuffix="%", tickfont=dict(color="#8FA6BC"),
                     row=2, col=2)
    fig.update_xaxes(range=[-0.5, 24.5], showgrid=False, tickvals=[0, 6, 12, 18, 24],
                     ticktext=["M0", "M6", "M12", "M18", "M24"], tickfont=dict(color="#8FA6BC"), row=2, col=2)
    clean(fig, 610, dark=True)
    fig.update_layout(margin=dict(l=8, r=245, t=34, b=96),
                      updatemenus=[dict(type="buttons", direction="left", x=0, y=-0.1, xanchor="left", yanchor="top",
                                        bgcolor="#F26B1D", bordercolor="#F26B1D", font=dict(color="#0B1D30", size=14,
                                                                                            family="Montserrat"),
                                        pad=dict(r=8, t=4), showactive=False,
                                        buttons=[dict(label="▶  Play 24 months", method="animate",
                                                      args=[None, dict(frame=dict(duration=420, redraw=True),
                                                                       transition=dict(duration=200), fromcurrent=False,
                                                                       mode="immediate")]),
                                                 dict(label="❚❚ Pause", method="animate",
                                                      args=[[None], dict(frame=dict(duration=0, redraw=False),
                                                                         mode="immediate")])])],
                      sliders=[dict(active=0, x=0.25, y=-0.07, len=0.75, xanchor="left", yanchor="top",
                                    pad=dict(t=0, b=0), bgcolor="#1C3550", activebgcolor="#F26B1D",
                                    bordercolor="#1C3550", tickcolor="#8FA6BC", font=dict(color="#8FA6BC", size=11),
                                    currentvalue=dict(visible=False),
                                    steps=[dict(method="animate", label=str(m) if m % 3 == 0 else "",
                                                args=[[str(m)], dict(mode="immediate", frame=dict(duration=0, redraw=True),
                                                                     transition=dict(duration=0))]) for m in months])])

    c1, c2, c3, c4 = st.columns(4)
    s24 = states[-1]
    kpi(c1, "Average OEE", f"{avg[0]:.0f}% → {avg[-1]:.0f}%", "today → month 24", color=TEAL)
    kpi(c2, "Plant B OEE", f"{states[0]['B']['oee'] * 100:.0f}% → {s24['B']['oee'] * 100:.0f}%",
        "worst plant fixed first", color=MOLTEN)
    kpi(c3, "Breakdown hours", f"{sum(PL[k]['bd'] for k in PL)} → {sum(PL[k]['tbd'] for k in PL)}",
        "all plants, per month", color=RED)
    kpi(c4, "Line speed", "about 85%", "same in all three plants today", color=STEEL)
    st.write("")

    with st.container(key="dark_floor"):
        st.markdown("""<div class='dh'><div class='t'>LINE MONITOR · ONE MONTH, THREE PLANTS
<small>Each block is 10 running hours of a 720-hour month. The green share is the plant's OEE.</small></div>
<div class='legend'><span><i style='background:#1FBF8F'></i>Good output</span><span><i style='background:#4C6A88'></i>Running slow</span>
<span><i style='background:#F5A524'></i>Scrap</span><span><i style='background:#F0464B'></i>Stopped</span></div></div>""",
                    unsafe_allow_html=True)
        st.plotly_chart(fig, config=CFG, key="floor")

    st.markdown("""<div class='road'>
<div style='border-top-color:#F26B1D'><b>Month 0</b>TPM and the grade-speed interlock in Plant B</div>
<div style='border-top-color:#F5A524'><b>Month 3</b>Six Sigma on scrap in all plants</div>
<div style='border-top-color:#3E6A93'><b>Month 6</b>TPM rolls to Plant C</div>
<div style='border-top-color:#1C9AA3'><b>Month 12</b>TPM in Plant A, FY17 checkpoint</div>
<div style='border-top-color:#22A06B'><b>Month 24</b>Audited proof, data room opens</div>
<div style='border-top-color:#0F2B46'><b>Month 36</b>Sale to GSC closes</div></div>""", unsafe_allow_html=True)

# ====================================================================================
# 2. HOUR TO CRORE: from a stopped line to the sale price
# ====================================================================================
with tab2:
    left, right = st.columns([0.3, 0.7], gap="medium")
    with left:
        with st.container(key="card_ctl"):
            st.markdown("<div class='h'>Run the plant</div><div class='sub'>Pick a starting point, then move any lever</div>",
                        unsafe_allow_html=True)
            b1, b2, b3 = st.columns(3)
            for col, name, lab in [(b1, "Nothing improves", "Nothing"), (b2, "Half way", "Half way"),
                                   (b3, "Our plan", "Our plan")]:
                col.button(lab, key=f"p_{lab}", on_click=set_preset, args=(name,), width="stretch",
                           type="primary" if name == "Our plan" else "secondary")
            st.markdown("<div class='ctl'>Breakdown hours a month</div>", unsafe_allow_html=True)
            st.slider("Plant B (today 210)", 60, 210, key="bdB", step=5)
            st.slider("Plant C (today 165)", 50, 165, key="bdC", step=5)
            st.slider("Plant A (today 95)", 40, 95, key="bdA", step=1)
            st.markdown("<div class='ctl'>Other levers</div>", unsafe_allow_html=True)
            st.slider("Six Sigma on scrap (% delivered)", 0, 100, key="ss", step=10)
            st.toggle("Grade-speed interlock on galvanizing", key="il")
            st.toggle("Energy programme", key="en")
            st.toggle("Packaging and buying discipline", key="pk")
            st.markdown("<div class='ctl'>Cash</div>", unsafe_allow_html=True)
            st.slider("Working capital days (today 126)", 70, 126, key="wc", step=1)

    with right:
        st.markdown(f"""<div class='hero'><div class='big'>₹{HV_B:.1f}<small> Cr</small></div>
<div class='txt'>Every breakdown hour a month taken out of <b>Plant B</b> adds this much to the FY18 sale price.
It comes from more running hours, less scrap from stoppages and lower repair cost, then multiplied by the peer multiple.
<div class='chips'><span>₹{hour_value('B'):.2f} Cr EBITDA a year per hour</span><span>× {S.mult:.1f} peer multiple</span>
<span>Plant B has {PL['B']['bd'] - PL['B']['tbd']} hours a month to remove: about ₹{HV_B * (PL['B']['bd'] - PL['B']['tbd']):,.0f} Cr</span></div></div></div>""", unsafe_allow_html=True)

        bd_now = sum(BD.values())
        oee_now = np.mean([STT[k]["oee"] for k in PL]) * 100
        rej_now = sum(PL[k]["rev"] * STT[k]["rej"] for k in PL) / sum(PL[k]["rev"] for k in PL)
        rej_0 = sum(PL[k]["rev"] * PL[k]["rej"] for k in PL) / sum(PL[k]["rev"] for k in PL)

        def link(name, val, delta, good, color):
            c = GREEN if good else (SLATE if good is None else RED)
            return (f"<div class='lk' style='border-bottom-color:{color}'><div class='n'>{name}</div>"
                    f"<div class='v'>{val}</div><div class='d' style='color:{c} !important'>{delta}</div></div>")

        chain = [
            link("Stopped hours", f"{bd_now:.0f} h", f"{bd_now - 470:+.0f} h a month vs today", bd_now < 470 or None, RED),
            link("Average OEE", f"{oee_now:.0f}%", f"{oee_now - 62:+.1f} pts vs today", oee_now > 62.05 or None, TEAL),
            link("Scrap", f"{rej_now:.1f}%", f"{rej_now - rej_0:+.1f} pts vs today", rej_now < rej_0 - 0.05 or None, GOLD),
            link("FY18 EBITDA", cr(E18), f"{E18 / 1596.6 * 100:.1f}% margin", True, STEEL),
            link("FY18 price", cr(BRD["ask18"]), f"floor {cr(BRD['floor18'])}", True, MOLTEN),
        ]
        st.markdown("<div class='chain'>" + "<div class='arw'>›</div>".join(chain) + "</div>", unsafe_allow_html=True)

        g1, g2 = st.columns([0.56, 0.44], gap="medium")
        with g1:
            with st.container(key="card_wf"):
                st.markdown("<div class='h'>From ₹90 Cr today to FY18</div>"
                            "<div class='sub'>Where each crore of FY18 EBITDA comes from</div>", unsafe_allow_html=True)
                names = ["FY15"] + list(PARTS.keys()) + ["FY18"]
                vals = [90] + list(PARTS.values()) + [E18]
                wf = go.Figure(go.Waterfall(
                    x=names, y=vals, measure=["absolute"] + ["relative"] * len(PARTS) + ["total"],
                    text=[f"{v:,.0f}" if abs(v) >= 0.5 else "" for v in vals], textposition="outside",
                    textfont=dict(family="Montserrat", size=13, color=NAVY),
                    connector=dict(line=dict(color="#C9D3DD", width=1)),
                    increasing=dict(marker=dict(color=TEAL)), totals=dict(marker=dict(color=NAVY)),
                    decreasing=dict(marker=dict(color=RED)), hoverinfo="skip"))
                clean(wf, 360)
                wf.update_yaxes(range=[50, max(230, E18 + 25)], gridcolor=GRID, tickprefix="₹")
                wf.update_xaxes(tickangle=-28, tickfont=dict(size=11))
                st.plotly_chart(wf, config=CFG, key="wf")
        with g2:
            with st.container(key="card_line"):
                st.markdown("<div class='h'>Price vs Plant B stoppages</div>"
                            "<div class='sub'>Everything else held where you set it</div>", unsafe_allow_html=True)
                xs = np.arange(60, 215, 5)
                ys = []
                for x in xs:
                    e, _, _ = ebitda18({**BD, "B": x}, S.ss / 100, S.il, S.en, S.pk)
                    ys.append(board(e * S.dl / 100, S.w / 100, S.mult, S.real / 100, SHARE, S.wc)["ask18"])
                ln = go.Figure()
                ln.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=MOLTEN, width=4),
                                        fill="tozeroy", fillcolor="rgba(242,107,29,.08)", hoverinfo="skip"))
                ln.add_trace(go.Scatter(x=[S.bdB], y=[BRD["ask18"]], mode="markers+text",
                                        marker=dict(size=16, color=NAVY, line=dict(color="#fff", width=3)),
                                        text=[f"<b>{cr(BRD['ask18'])}</b>"], textposition="top right",
                                        textfont=dict(family="Montserrat", size=14, color=NAVY), hoverinfo="skip"))
                ln.add_vline(x=210, line=dict(color=RED, dash="dot"), annotation_text="Today",
                             annotation_font_color=RED, annotation_position="top left")
                ln.add_vline(x=125, line=dict(color=GREEN, dash="dot"), annotation_text="Our target",
                             annotation_font_color=GREEN, annotation_position="top right")
                clean(ln, 360)
                ln.update_xaxes(title="Plant B breakdown hours a month", autorange="reversed", gridcolor=GRID)
                ln.update_yaxes(range=[min(ys) * 0.9, max(ys) * 1.06], gridcolor=GRID, tickprefix="₹", tickformat=",")
                st.plotly_chart(ln, config=CFG, key="ln")

# ====================================================================================
# 3. BOARD CALL: sell now, or fix and sell in FY18
# ====================================================================================
with tab3:
    col = "#1E8C5A" if wait_wins else "#C93A3F"
    col2 = "#22A06B" if wait_wins else "#E5484D"
    title = "Wait. Fix the plants, sell to GSC in FY18" if wait_wins else "Sell now. Waiting no longer pays"
    st.markdown(f"""<div class='verdict' style='background:linear-gradient(105deg,{col} 0%,{col2} 100%)'>
<div class='a'>{title}<small>Today's money: waiting {cr(BRD['wait'])} against {cr(BRD['sell_now'])} for selling now</small></div>
<div class='b'>{'+' if wait_wins else '−'}{cr(abs(BRD['gap']))}<small>Gain from waiting</small></div></div>""",
                unsafe_allow_html=True)

    left, right = st.columns([0.3, 0.7], gap="medium")
    with left:
        with st.container(key="card_board"):
            st.markdown("<div class='h'>Try to break our plan</div>"
                        "<div class='sub'>Uses the plant you set in Hour to Crore</div>", unsafe_allow_html=True)
            x1, x2 = st.columns(2)
            x1.button("20% worse", on_click=stress, type="primary", width="stretch", key="b_stress")
            x2.button("Reset", on_click=reset_board, width="stretch", key="b_reset")
            st.slider("FY18 EBITDA delivered (% of plan)", 40, 110, key="dl", step=5)
            st.slider("Discount rate, WACC (%)", 10.0, 16.0, key="w", step=0.5, format="%.1f")
            st.slider("Peer EV/EBITDA multiple", 6.0, 9.0, key="mult", step=0.1, format="%.1fx")
            st.slider("Synergies that come true (%)", 40, 120, key="real", step=5)
            st.slider("Seller's share of synergy value (%)", 0, 50, key="share", step=1)

    with right:
        r1, r2 = st.columns([0.42, 0.58], gap="medium")
        with r1:
            with st.container(key="card_gauge"):
                st.markdown("<div class='h'>Margin of safety</div>"
                            f"<div class='sub'>Waiting wins while FY18 EBITDA stays above {cr(BRD['be'])}</div>",
                            unsafe_allow_html=True)
                top = max(260, E18x * 1.15)
                gg = go.Figure(go.Indicator(
                    mode="gauge+number", value=E18x, number=dict(prefix="₹", suffix=" Cr", font=dict(
                        family="Montserrat", size=40, color=NAVY), valueformat=",.0f"),
                    gauge=dict(axis=dict(range=[0, top], tickprefix="₹", tickfont=dict(size=11)),
                               bar=dict(color=NAVY, thickness=0.28),
                               steps=[dict(range=[0, max(0, BRD["be"])], color="#F8D3D4"),
                                      dict(range=[max(0, BRD["be"]), top], color="#CFEEDD")],
                               threshold=dict(line=dict(color=RED, width=5), thickness=0.9, value=BRD["be"]),
                               borderwidth=0)))
                clean(gg, 280)
                gg.update_layout(margin=dict(l=30, r=30, t=34, b=0))
                st.plotly_chart(gg, config=CFG, key="gauge")
                cushion = (1 - BRD["be"] / E18x) * 100 if E18x > 0 else 0
                st.markdown(f"<div style='text-align:center;font-family:Montserrat;font-weight:800;font-size:1.05rem;"
                            f"color:{GREEN if cushion > 0 else RED} !important'>"
                            f"{'Cushion' if cushion > 0 else 'Short by'} {abs(cushion):.0f}% of FY18 EBITDA</div>",
                            unsafe_allow_html=True)
        with r2:
            with st.container(key="card_opts"):
                st.markdown("<div class='h'>Every option in today's money</div>"
                            "<div class='sub'>Keeping XYZ breaks the 30% legal cap on a bank's stake</div>",
                            unsafe_allow_html=True)
                opts = [("Sell now", BRD["sell_now"], STEEL), ("Our plan: fix, sell FY18", BRD["wait"], MOLTEN),
                        ("Keep, change nothing", BRD["keep_asis"], "#A9B6C3"),
                        ("Keep and run our plan", BRD["keep_plan"], "#A9B6C3")]
                ob = go.Figure(go.Bar(y=[o[0] for o in opts][::-1], x=[o[1] for o in opts][::-1], orientation="h",
                                      marker=dict(color=[o[2] for o in opts][::-1],
                                                  pattern=dict(shape=["/", "/", "", ""], fgcolor="#fff", size=8)),
                                      text=[f"<b>{cr(o[1])}</b>" for o in opts][::-1], textposition="outside",
                                      textfont=dict(family="Montserrat", size=14, color=NAVY), hoverinfo="skip",
                                      width=0.62))
                clean(ob, 286)
                ob.update_xaxes(range=[0, max(o[1] for o in opts) * 1.38], gridcolor=GRID, tickprefix="₹",
                                tickformat=",")
                ob.update_yaxes(tickfont=dict(family="Montserrat", size=13))
                st.plotly_chart(ob, config=CFG, key="opts")

        with st.container(key="card_deal"):
            st.markdown("<div class='h'>The FY18 negotiating corridor</div>"
                        "<div class='sub'>Floor is XYZ alone at the peer multiple. Ceiling adds all synergy value. "
                        "We ask for the floor plus our share.</div>", unsafe_allow_html=True)
            f18, a18, c18 = BRD["floor18"], BRD["ask18"], BRD["ceil18"]
            lo, hi = f18 * 0.85, c18 * 1.08
            dl = go.Figure()
            dl.add_trace(go.Bar(y=[""], x=[c18 - f18], base=[f18], orientation="h", width=0.42,
                                marker=dict(color="rgba(62,106,147,.16)", line=dict(color=STEEL, width=1.5)),
                                hoverinfo="skip"))
            dl.add_trace(go.Bar(y=[""], x=[a18 - f18], base=[f18], orientation="h", width=0.42,
                                marker=dict(color="rgba(242,107,29,.55)"), hoverinfo="skip"))
            for xv, lab, c, pos in [(f18, "Floor", STEEL, "bottom"), (a18, "Our ask", MOLTEN, "top"),
                                    (c18, "GSC walks away", RED, "bottom")]:
                dl.add_trace(go.Scatter(x=[xv], y=[""], mode="markers+text", marker=dict(size=18, color=c, symbol="diamond",
                                                                                          line=dict(color="#fff", width=2)),
                                        text=[f"<b>{lab}</b><br>{cr(xv)}"], textposition=f"{pos} center",
                                        textfont=dict(family="Montserrat", size=13, color=c), hoverinfo="skip"))
            clean(dl, 190)
            dl.update_layout(barmode="overlay", margin=dict(l=8, r=8, t=6, b=6))
            dl.update_xaxes(range=[lo, hi], gridcolor=GRID, tickprefix="₹", tickformat=",")
            dl.update_yaxes(visible=False, range=[-1.3, 1.3])
            st.plotly_chart(dl, config=CFG, key="deal")
