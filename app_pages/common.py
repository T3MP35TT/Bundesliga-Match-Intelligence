"""Shared database, presentation and chart helpers for the Bundesliga dashboard."""
from __future__ import annotations

import html
import json
from pathlib import Path

import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text

from src.config import DATABASE_URL, ROOT


APP_CSS = r"""
<style>
:root {
  --bmi-ink: #14243a;
  --bmi-text: #26364b;
  --bmi-muted: #718096;
  --bmi-red: #d71920;
  --bmi-red-dark: #b51219;
  --bmi-navy: #102039;
  --bmi-navy-2: #1b3554;
  --bmi-line: #e3e9f1;
  --bmi-canvas: #f4f7fb;
  --bmi-card: #ffffff;
  --bmi-green: #18865b;
  --bmi-amber: #bd7d19;
}
html, body, [class*="css"] { font-family: Inter, "Segoe UI", Arial, sans-serif; }
[data-testid="stAppViewContainer"] { background: var(--bmi-canvas); }
[data-testid="stHeader"] { background: rgba(244,247,251,.92); }
[data-testid="stToolbar"] { right: 1.1rem; }
[data-testid="stMainBlockContainer"], .main .block-container {
  max-width: 1760px;
  padding: 1.9rem 2.35rem 3.4rem;
}
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #0f1d32 0%, #142944 58%, #193451 100%);
  border-right: 1px solid #263d59;
}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] span,
[data-testid="stSidebar"] label { color: #d8e3f0 !important; }
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h1,
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h2,
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h3 { color: #fff !important; }
[data-testid="stSidebarNav"] { padding-top: .4rem; }
[data-testid="stSidebarNav"]::before {
  content: "BUNDESLIGA INTELLIGENCE  ·  MATCH & CLUB ANALYTICS";
  display: block;
  color: #9fb3ca;
  font-size: .62rem;
  line-height: 1.55;
  letter-spacing: .14em;
  font-weight: 800;
  padding: .55rem 1.05rem .95rem;
  margin: 0 .5rem .55rem;
  border-bottom: 1px solid rgba(218,230,244,.15);
}
[data-testid="stSidebarNav"] ul { gap: .22rem; }
[data-testid="stSidebarNav"] a {
  border-radius: 9px;
  margin: 2px 8px;
  padding: .54rem .72rem;
  color: #dce6f2 !important;
  font-size: .88rem;
  font-weight: 570;
  transition: background .15s ease, transform .15s ease;
}
[data-testid="stSidebarNav"] a:hover { background: rgba(255,255,255,.095); transform: translateX(2px); }
[data-testid="stSidebarNav"] a[aria-current="page"] {
  background: linear-gradient(100deg, #d71920 0%, #e33136 100%) !important;
  color: #fff !important;
  font-weight: 750;
  box-shadow: 0 5px 15px rgba(215,25,32,.22);
}
[data-testid="stSidebarNav"] a[aria-current="page"] span { color: #fff !important; }
/* Main navigation is rendered as equal-width sidebar buttons in app.py. */
[data-testid="stSidebar"] hr { border-color: #30455f; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p { color: #9fb3ca !important; }
.bmi-nav-label {
  color:#8298b3; font-size:.62rem; font-weight:850; letter-spacing:.18em;
  text-transform:uppercase; margin:.2rem .45rem .55rem;
}

h1, h2, h3, h4 { color: var(--bmi-ink); letter-spacing: -.025em; }
h1 { font-size: 2.18rem !important; font-weight: 820 !important; line-height: 1.12 !important; }
h2 { font-size: 1.42rem !important; font-weight: 760 !important; }
h3 { font-size: 1.08rem !important; font-weight: 730 !important; }
p, li, label { color: var(--bmi-text); }
[data-testid="stCaptionContainer"] p { color: var(--bmi-muted) !important; }

.bmi-pagehead {
  position: relative;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1.2rem;
  margin: .08rem 0 1.25rem;
  padding: 1.35rem 1.55rem 1.45rem;
  background: linear-gradient(112deg, #ffffff 0%, #fbfcfe 68%, #f6f8fc 100%);
  border: 1px solid #e5eaf1;
  border-radius: 16px;
  box-shadow: 0 4px 18px rgba(20,36,58,.045);
}
.bmi-pagehead::after {
  content: "";
  position: absolute;
  right: -48px;
  top: -94px;
  width: 230px;
  height: 230px;
  border-radius: 50%;
  border: 26px solid rgba(215,25,32,.045);
  pointer-events: none;
}
.bmi-pagehead-copy { position: relative; z-index: 1; max-width: 1120px; }
.bmi-eyebrow { color: var(--bmi-red); font-size: .68rem; font-weight: 850; letter-spacing: .19em; text-transform: uppercase; margin-bottom: .43rem; }
.bmi-page-title { color: var(--bmi-ink); font-size: 2.25rem; font-weight: 850; line-height: 1.12; letter-spacing: -.045em; }
.bmi-page-subtitle { color: #718096; font-size: .94rem; line-height: 1.55; margin-top: .52rem; max-width: 1050px; }
.bmi-pagehead-mark { z-index: 1; flex: 0 0 auto; width: 66px; height: 66px; display:flex; align-items:center; justify-content:center; border-radius: 18px; color:#fff; background:linear-gradient(145deg,#d71920,#a9141b); font-size:1.45rem; font-weight:900; box-shadow:0 9px 20px rgba(215,25,32,.19); }
.bmi-brand { display:flex; align-items:center; gap:.7rem; padding:.6rem .35rem .95rem; margin-bottom:.65rem; border-bottom:1px solid #31435b; }
.bmi-brand-mark { width:39px;height:39px;border-radius:12px;display:flex;align-items:center;justify-content:center;background:#d71920;color:white;font-weight:900;font-size:1.02rem;box-shadow:0 5px 14px rgba(215,25,32,.28); }
.bmi-brand-title { color:white;font-size:.91rem;font-weight:820;line-height:1.1; }
.bmi-brand-sub { color:#9fb0c6;font-size:.65rem;letter-spacing:.12em;text-transform:uppercase;margin-top:4px; }
.bmi-section { margin: 1.25rem 0 .72rem; }
.bmi-section-title { display:flex; align-items:center; gap:.58rem; color:var(--bmi-ink); font-size:1.16rem; font-weight:800; margin:0; letter-spacing:-.02em; }
.bmi-section-title::before { content:""; display:inline-block; width:4px; height:19px; background:var(--bmi-red); border-radius:4px; }
.bmi-section-subtitle { color:var(--bmi-muted);font-size:.81rem;line-height:1.5;margin:.32rem 0 .72rem .7rem; }
.bmi-card-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(175px,1fr)); gap:.82rem; margin:.68rem 0 1.12rem; }
.bmi-kpi {
  position:relative; overflow:hidden; background:var(--bmi-card); border:1px solid var(--bmi-line);
  border-radius:13px; padding:1rem 1.08rem .92rem; min-height:108px;
  box-shadow:0 3px 12px rgba(20,36,58,.045);
}
.bmi-kpi::before { content:""; position:absolute; left:0; top:0; bottom:0; width:3px; background:var(--bmi-red); }
.bmi-kpi-label { color:#78869a;font-size:.67rem;font-weight:850;letter-spacing:.105em;text-transform:uppercase; }
.bmi-kpi-value { color:var(--bmi-ink);font-size:1.72rem;line-height:1.23;font-weight:850;margin-top:.38rem;overflow-wrap:anywhere; }
.bmi-kpi-help { color:#8793a4;font-size:.72rem;line-height:1.4;margin-top:.2rem; }
.bmi-callout { border:1px solid #dce5ef;background:linear-gradient(110deg,#edf3fa,#f7f9fc);color:#30445e;border-radius:11px;padding:.85rem 1rem;margin:.55rem 0 1rem;font-size:.86rem;line-height:1.55; }
.bmi-callout strong { color:#172b43; }

.bmi-analysis-panel {
  background:linear-gradient(135deg,#ffffff 0%,#f7f9fc 100%);
  border:1px solid #dce5ef; border-radius:14px; padding:1.05rem 1.2rem;
  margin:.85rem 0 1.15rem; box-shadow:0 4px 14px rgba(20,36,58,.035);
}
.bmi-analysis-kicker { color:#d71920; font-size:.64rem; font-weight:900; letter-spacing:.16em; text-transform:uppercase; margin-bottom:.35rem; }
.bmi-analysis-title { color:#14243a; font-size:1.05rem; font-weight:850; margin-bottom:.38rem; }
.bmi-analysis-summary { color:#34465d; font-size:.87rem; line-height:1.62; }
.bmi-analysis-list { display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:.55rem .9rem; margin-top:.75rem; }
.bmi-analysis-item { display:flex; align-items:flex-start; gap:.5rem; color:#526176; font-size:.8rem; line-height:1.5; }
.bmi-analysis-item::before { content:""; flex:0 0 7px; width:7px; height:7px; margin-top:.39rem; border-radius:50%; background:#d71920; }
.bmi-analysis-foot { border-top:1px solid #e6ebf2; margin-top:.8rem; padding-top:.6rem; color:#7b8797; font-size:.72rem; line-height:1.5; }
.bmi-definition-strip { display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:.65rem; margin:.65rem 0 1rem; }
.bmi-definition { background:#fff; border:1px solid #e3e9f1; border-radius:10px; padding:.72rem .85rem; }
.bmi-definition strong { display:block; color:#1b2e45; font-size:.79rem; margin-bottom:.18rem; }
.bmi-definition span { color:#738196; font-size:.73rem; line-height:1.45; }

.bmi-form-strip { display:flex; flex-wrap:wrap; gap:.42rem; margin:.55rem 0 1rem; }
.bmi-form-chip { width:34px; height:34px; border-radius:9px; display:inline-flex; align-items:center; justify-content:center; font-size:.82rem; font-weight:850; border:1px solid transparent; }
.bmi-form-w { background:#e7f5ed; color:#14794f; border-color:#cce8d7; }
.bmi-form-d { background:#fff5df; color:#986314; border-color:#f4e4b9; }
.bmi-form-l { background:#fdebed; color:#b4232a; border-color:#f4cfd2; }
.bmi-insight { border:1px solid #f0d6d7; border-left:4px solid var(--bmi-red); background:#fffafa; color:#34445a; border-radius:10px; padding:.85rem 1rem; margin:.7rem 0 1rem; font-size:.85rem; line-height:1.55; }
.bmi-filter-label { color:#66758a;font-size:.69rem;font-weight:850;letter-spacing:.11em;text-transform:uppercase;margin:0 0 .35rem; }
[data-testid="stVerticalBlockBorderWrapper"] { border-color:var(--bmi-line) !important;border-radius:14px !important;background:#fff;box-shadow:0 2px 10px rgba(20,36,58,.025); }
[data-testid="stMetric"] { background:#fff;border:1px solid var(--bmi-line);border-radius:12px;padding:.95rem 1rem;box-shadow:0 3px 12px rgba(20,36,58,.04); }
[data-testid="stMetricLabel"] { color:#78869a !important;font-size:.72rem !important;font-weight:800 !important; }
[data-testid="stMetricValue"] { color:var(--bmi-ink) !important;font-weight:830 !important; }
[data-testid="stPlotlyChart"] { background:#fff;border:1px solid var(--bmi-line);border-radius:13px;padding:.35rem .45rem .1rem;box-shadow:0 3px 12px rgba(20,36,58,.035); }
[data-testid="stDataFrame"] { border:1px solid var(--bmi-line);border-radius:11px;overflow:hidden;background:#fff;box-shadow:0 2px 9px rgba(20,36,58,.025); }
[data-testid="stTable"] { border:1px solid var(--bmi-line);border-radius:11px;overflow:hidden; }
[data-testid="stSelectbox"], [data-testid="stMultiSelect"], [data-testid="stSlider"], [data-testid="stNumberInput"] { margin-bottom:.2rem; }
[data-testid="stSelectbox"] > label, [data-testid="stSlider"] > label, [data-testid="stMultiSelect"] > label { color:#586b82;font-size:.76rem;font-weight:750; }
[data-baseweb="select"] > div { border-radius:9px; border-color:#d9e1eb; min-height:2.55rem; }
.stButton > button, .stDownloadButton > button { border-radius:9px;border:1px solid #d6dde7;font-weight:750;min-height:2.5rem; }
.stButton > button[kind="primary"] { background:#d71920;border-color:#d71920;color:white; }
.stButton > button:hover, .stDownloadButton > button:hover { border-color:#d71920;color:#b51219; }
[data-testid="stAlert"] { border-radius:11px; }
div[data-testid="stExpander"] { border:1px solid var(--bmi-line);border-radius:11px;background:#fff; }
[data-testid="stCode"] { border-radius:10px; }
[data-testid="stTabs"] [data-baseweb="tab-list"] {
  gap:.42rem; border-bottom:1px solid var(--bmi-line); padding:0 .15rem;
}
[data-testid="stTabs"] [data-baseweb="tab"] {
  border-radius:9px 9px 0 0; padding:.7rem 1.05rem; font-weight:760;
  color:#64748b; background:transparent;
}
[data-testid="stTabs"] [data-baseweb="tab"][aria-selected="true"] {
  color:var(--bmi-red) !important; background:#fff !important;
  box-shadow:inset 0 -3px 0 var(--bmi-red);
}
[data-testid="stTabs"] [data-baseweb="tab-highlight"] { background:var(--bmi-red); }
[data-testid="stTabs"] [data-baseweb="tab-panel"] { padding:1rem 0 .2rem; }
.bmi-embedded-head { margin:.15rem 0 1rem; padding:.1rem 0 .6rem; }
.bmi-embedded-head .bmi-section { margin-top:.3rem; }
hr { border-color:var(--bmi-line); margin:1.2rem 0; }
.bmi-page-foot { margin-top:2rem; padding:.8rem 0 .2rem; border-top:1px solid var(--bmi-line); color:#94a0af; font-size:.7rem; display:flex; justify-content:space-between; gap:1rem; }
@media (max-width: 1050px) {
  [data-testid="stMainBlockContainer"], .main .block-container { padding:1.2rem 1rem 2rem; }
  .bmi-page-title { font-size:1.8rem; }
  .bmi-pagehead { padding:1.1rem 1.1rem; }
  .bmi-pagehead-mark { display:none; }
}
@media (max-width: 650px) {
  .bmi-card-grid { grid-template-columns:repeat(2,minmax(0,1fr)); gap:.55rem; }
  .bmi-kpi { padding:.8rem; min-height:94px; }
  .bmi-kpi-value { font-size:1.35rem; }
  .bmi-page-title { font-size:1.55rem; }
}

/* V13 content-first dashboard refinement */
/* V13.1: uniform sidebar navigation buttons; use buttons, not radio controls. */
[data-testid="stSidebar"] [data-testid="stButton"] {
  width:100% !important;
  min-width:0 !important;
  margin:.18rem 0 !important;
}
[data-testid="stSidebar"] [data-testid="stButton"] > button {
  box-sizing:border-box !important;
  display:flex !important;
  align-items:center !important;
  justify-content:flex-start !important;
  width:100% !important;
  min-width:100% !important;
  max-width:100% !important;
  height:3.35rem !important;
  min-height:3.35rem !important;
  max-height:3.35rem !important;
  padding:.46rem .78rem !important;
  border-radius:11px !important;
  border:1px solid rgba(169,190,214,.16) !important;
  background:rgba(255,255,255,.045) !important;
  color:#dce6f2 !important;
  font-size:.86rem !important;
  font-weight:720 !important;
  line-height:1.18 !important;
  text-align:left !important;
  white-space:normal !important;
  overflow:hidden !important;
  box-shadow:inset 0 1px 0 rgba(255,255,255,.025) !important;
  transition:background .16s ease,border-color .16s ease,transform .16s ease,box-shadow .16s ease;
}
[data-testid="stSidebar"] [data-testid="stButton"] > button[kind="secondary"]:hover {
  background:rgba(255,255,255,.105) !important;
  border-color:rgba(207,222,240,.28) !important;
  color:#fff !important;
  transform:translateX(2px);
}
[data-testid="stSidebar"] [data-testid="stButton"] > button[kind="primary"] {
  background:linear-gradient(105deg,#d71920 0%,#b9141c 100%) !important;
  border-color:rgba(255,255,255,.16) !important;
  color:#fff !important;
  font-weight:820 !important;
  box-shadow:inset 4px 0 0 rgba(255,255,255,.96),0 7px 19px rgba(215,25,32,.23) !important;
}
[data-testid="stSidebar"] [data-testid="stButton"] > button p,
[data-testid="stSidebar"] [data-testid="stButton"] > button span {
  width:100% !important;
  max-width:100% !important;
  margin:0 !important;
  color:inherit !important;
  text-align:left !important;
  white-space:normal !important;
  overflow-wrap:anywhere !important;
  line-height:1.18 !important;
}
[data-testid="stSidebar"] [data-testid="stButton"] > button:focus-visible {
  outline:2px solid #fff !important;
  outline-offset:2px !important;
}

[data-testid="stTabs"] [data-baseweb="tab-list"] {
  gap:.48rem !important; border:0 !important; padding:.12rem 0 .45rem !important;
  background:transparent !important; flex-wrap:wrap;
}
[data-testid="stTabs"] [data-baseweb="tab"] {
  min-height:2.45rem; border:1px solid #dfe6ef !important; border-radius:10px !important;
  padding:.56rem .95rem !important; margin:0 !important; background:#fff !important;
  color:#52647a !important; font-size:.84rem !important; font-weight:760 !important;
  box-shadow:0 2px 7px rgba(20,36,58,.035);
  transition:all .15s ease;
}
[data-testid="stTabs"] [data-baseweb="tab"]:hover {
  border-color:#e0a2a5 !important; color:#b51219 !important; background:#fffafa !important;
}
[data-testid="stTabs"] [data-baseweb="tab"][aria-selected="true"] {
  color:#fff !important; background:linear-gradient(105deg,#d71920,#b9141c) !important;
  border-color:#d71920 !important; box-shadow:0 5px 13px rgba(215,25,32,.17) !important;
}
[data-testid="stTabs"] [data-baseweb="tab-highlight"] { display:none !important; }
[data-testid="stTabs"] [data-baseweb="tab-panel"] { padding:1.05rem 0 .2rem !important; }
.bmi-club-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:.55rem; margin:.35rem 0 1rem; }
.bmi-profile-hero {
  display:flex; align-items:center; gap:1.1rem; padding:1.1rem 1.25rem; margin:.25rem 0 .8rem;
  background:linear-gradient(110deg,#fff 0%,#f8fafd 100%); border:1px solid #e0e7f0;
  border-radius:15px; box-shadow:0 4px 14px rgba(20,36,58,.04);
}
.bmi-profile-logo { width:70px; height:70px; flex:0 0 70px; display:flex; align-items:center; justify-content:center;
  border-radius:14px; background:#f1f5fa; border:1px solid #e4eaf2; overflow:hidden; font-size:1.8rem; }
.bmi-profile-logo img { max-width:100%; max-height:100%; object-fit:contain; }
.bmi-profile-name { color:#14243a; font-size:1.42rem; font-weight:850; line-height:1.12; }
.bmi-profile-meta { color:#748399; font-size:.79rem; margin-top:.35rem; }
.bmi-profile-tag { display:inline-flex; align-items:center; border:1px solid #e7d4d5; background:#fff7f7; color:#b51219;
  border-radius:999px; padding:.25rem .55rem; font-size:.68rem; font-weight:800; letter-spacing:.04em; margin-top:.48rem; }
.bmi-match-scoreline { display:flex; align-items:center; justify-content:center; gap:1.1rem; padding:1.2rem;
  background:linear-gradient(120deg,#fff 0%,#f1f5fa 100%); border:1px solid #dfe7f0; border-radius:15px; }
.bmi-match-team { flex:1; color:#192b42; font-size:1.02rem; font-weight:800; text-align:center; }
.bmi-match-score { color:#d71920; font-size:1.8rem; line-height:1; font-weight:900; white-space:nowrap; }
.bmi-match-meta { text-align:center; color:#758399; font-size:.76rem; margin:.55rem 0 .9rem; }
[data-testid="stDataFrame"] { border:1px solid #e1e7ef; border-radius:12px; overflow:hidden; background:#fff; }
@media (max-width:900px) { .bmi-club-grid { grid-template-columns:repeat(2,minmax(0,1fr)); } }
@media (max-width:560px) { .bmi-club-grid { grid-template-columns:1fr; } .bmi-profile-hero { align-items:flex-start; } }

/* V27 · football intelligence design system */
:root {
  --bmi-canvas: #edf2f7;
  --bmi-line: #dce4ee;
  --bmi-card: #ffffff;
  --bmi-navy: #0d1b2e;
  --bmi-navy-2: #183553;
  --bmi-red: #d71920;
  --bmi-green: #16845b;
  --bmi-amber: #c78b24;
}
[data-testid="stAppViewContainer"] {
  background:
    radial-gradient(ellipse at 82% 0%, rgba(215,25,32,.045), transparent 30%),
    linear-gradient(180deg, #f3f6fa 0%, #edf2f7 100%);
}
[data-testid="stMainBlockContainer"], .main .block-container {
  max-width: 1840px !important;
  padding-top: 1.35rem !important;
  padding-left: clamp(1rem, 2.2vw, 2.4rem) !important;
  padding-right: clamp(1rem, 2.2vw, 2.4rem) !important;
  padding-bottom: 3rem !important;
}
.bmi-pagehead {
  min-height: 112px;
  margin: .72rem 0 1.35rem;
  padding: 1.35rem 1.65rem;
  background: linear-gradient(112deg, #0d1b2e 0%, #173452 72%, #263d59 100%);
  border: 1px solid rgba(255,255,255,.1);
  border-radius: 17px;
  box-shadow: 0 12px 30px rgba(13,27,46,.12);
}
.bmi-pagehead::before {
  content: "";
  position: absolute;
  left: 0; top: 0; bottom: 0; width: 5px;
  background: linear-gradient(180deg, #ef555a, #d71920);
}
.bmi-pagehead::after {
  right: -30px; top: -118px; width: 275px; height: 275px;
  border: 30px solid rgba(255,255,255,.055);
}
.bmi-eyebrow { color: #ff9da1; letter-spacing: .2em; font-size: .64rem; }
.bmi-page-title { color: #fff; font-size: clamp(1.65rem, 2.2vw, 2.35rem); }
.bmi-page-subtitle { color: #c4d2e2; font-size: .88rem; margin-top: .38rem; }
.bmi-pagehead-mark {
  width: 58px; height: 58px; border-radius: 16px;
  background: linear-gradient(145deg, #e12a31, #b51219);
  border: 1px solid rgba(255,255,255,.24);
  box-shadow: 0 8px 20px rgba(215,25,32,.25);
  font-size: .95rem; letter-spacing: .02em;
}
.bmi-section { margin: 1.45rem 0 .72rem; }
.bmi-section-title { font-size: 1.07rem; font-weight: 850; letter-spacing: -.018em; }
.bmi-section-title::before { width: 4px; height: 18px; }
.bmi-section-subtitle {
  color: #718096; font-size: .76rem; line-height: 1.5;
  margin: .28rem 0 .72rem .72rem; max-width: 1100px;
}
.bmi-card-grid { gap: .7rem; margin: .55rem 0 1.05rem; }
.bmi-kpi {
  border-radius: 13px; padding: .92rem 1rem .88rem; min-height: 100px;
  border-color: #dce4ee; box-shadow: 0 4px 13px rgba(18,37,59,.045);
  transition: transform .16s ease, box-shadow .16s ease;
}
.bmi-kpi:hover { transform: translateY(-2px); box-shadow: 0 9px 22px rgba(18,37,59,.085); }
.bmi-kpi::before { width: 4px; }
.bmi-kpi-label { color: #728197; font-size: .63rem; letter-spacing: .12em; }
.bmi-kpi-value { font-size: clamp(1.25rem, 1.55vw, 1.65rem); letter-spacing: -.025em; }
.bmi-kpi-help { font-size: .68rem; }
.bmi-insight, .bmi-callout {
  border-radius: 12px; box-shadow: 0 3px 12px rgba(18,37,59,.035);
}
.bmi-analysis-panel { border-radius: 14px; box-shadow: 0 5px 16px rgba(18,37,59,.045); }
[data-testid="stVerticalBlockBorderWrapper"] {
  border-color: #dce4ee !important; border-radius: 14px !important;
  box-shadow: 0 4px 14px rgba(18,37,59,.04) !important;
}
[data-testid="stMetric"] { border-color: #dce4ee; border-radius: 12px; }
[data-testid="stPlotlyChart"] { border-color: #dce4ee; border-radius: 14px; padding: .25rem .4rem; }
[data-testid="stDataFrame"] { border-color: #dce4ee; border-radius: 12px; }
[data-baseweb="select"] > div {
  min-height: 2.7rem; border-radius: 10px !important;
  border-color: #d5deea !important; background: #fff;
  box-shadow: 0 1px 2px rgba(15,30,50,.025);
}
[data-baseweb="select"] > div:focus-within { border-color: #d71920 !important; box-shadow: 0 0 0 2px rgba(215,25,32,.09) !important; }
.stButton > button, .stDownloadButton > button {
  border-radius: 10px; min-height: 2.65rem; padding: .45rem .9rem;
  transition: transform .15s ease, box-shadow .15s ease;
}
.stButton > button[kind="primary"] {
  background: linear-gradient(105deg, #d71920, #b51219);
  box-shadow: 0 5px 13px rgba(215,25,32,.16);
}
.stButton > button[kind="primary"]:hover { transform: translateY(-1px); box-shadow: 0 8px 18px rgba(215,25,32,.22); }
[data-testid="stTabs"] [data-baseweb="tab"] { border-radius: 10px !important; }
[data-testid="stTabs"] [data-baseweb="tab-panel"] { padding-top: .85rem !important; }
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #0b1728 0%, #132b45 58%, #183854 100%);
  border-right: 1px solid #263c56;
}
.bmi-brand { padding-bottom: 1rem; }
.bmi-brand-mark { box-shadow: 0 7px 18px rgba(215,25,32,.32); }
.bmi-page-foot { color: #8896a8; }
.bmi-fixture-card {
  border: 1px solid #dce4ee; border-radius: 14px; background: #fff;
  padding: .9rem 1rem; margin: .35rem 0 .65rem;
  box-shadow: 0 4px 13px rgba(18,37,59,.045);
}
.bmi-fixture-meta { display:flex; justify-content:space-between; gap:.6rem; color:#78869a; font-size:.68rem; font-weight:750; letter-spacing:.04em; }
.bmi-fixture-teams { display:grid; grid-template-columns:minmax(0,1fr) auto minmax(0,1fr); align-items:center; gap:.45rem; margin:.75rem 0 .65rem; }
.bmi-fixture-side { display:flex; align-items:center; gap:.48rem; min-width:0; color:#172b43; font-size:.83rem; font-weight:820; }
.bmi-fixture-side.away { justify-content:flex-end; text-align:right; }
.bmi-fixture-side img { width:27px; height:27px; object-fit:contain; flex:0 0 27px; }
.bmi-fixture-fallback { width:27px; height:27px; flex:0 0 27px; display:inline-flex; align-items:center; justify-content:center; border-radius:8px; background:#edf2f7; color:#52647a; font-size:.62rem; font-weight:900; }
.bmi-fixture-vs { color:#a0aaba; font-size:.65rem; font-weight:900; letter-spacing:.12em; }
.bmi-fixture-xg { text-align:center; color:#65758b; font-size:.69rem; margin-bottom:.55rem; }
.bmi-prob-track { display:flex; width:100%; height:7px; overflow:hidden; border-radius:99px; background:#e9eef4; }
.bmi-prob-home { background:#d71920; }
.bmi-prob-draw { background:#e3a12f; }
.bmi-prob-away { background:#2f6f9f; }
.bmi-prob-labels { display:grid; grid-template-columns:1fr 1fr 1fr; gap:.3rem; margin-top:.45rem; color:#6d7c90; font-size:.67rem; }
.bmi-prob-labels span:nth-child(2) { text-align:center; }
.bmi-prob-labels span:last-child { text-align:right; }
.bmi-fixture-favourite { color:#b51219; font-weight:850; }
.bmi-season-mode-panel {
  border:1px solid rgba(255,255,255,.12); border-left:4px solid #d71920;
  background:linear-gradient(110deg,#102039,#1a3858); color:#fff;
  border-radius:14px; padding:1rem 1.15rem; margin:.45rem 0 1rem;
  box-shadow:0 8px 22px rgba(13,27,46,.12);
}
.bmi-season-mode-panel strong { color:#fff; }
.bmi-season-mode-panel span { color:#c5d4e5; }
@media (max-width:1050px) {
  [data-testid="stMainBlockContainer"], .main .block-container { padding:1rem 1rem 2.2rem !important; }
  .bmi-pagehead { padding:1.1rem 1.2rem; }
}
@media (max-width:650px) {
  .bmi-pagehead { min-height:0; padding:1rem; }
  .bmi-page-title { font-size:1.55rem; }
  .bmi-fixture-side { font-size:.72rem; }
  .bmi-fixture-side img { width:22px; height:22px; flex-basis:22px; }
}

/* V27.4: stronger editorial page title hierarchy across all top-level pages. */
.bmi-pagehead {
  min-height: 138px;
  margin: .72rem 0 1.35rem;
  padding: 1.65rem 1.85rem 1.7rem;
  background:
    radial-gradient(circle at 88% 18%, rgba(255,255,255,.075), transparent 19%),
    linear-gradient(112deg, #0b192b 0%, #173653 72%, #294866 100%);
}
.bmi-pagehead-copy { max-width: 1260px; }
.bmi-eyebrow {
  color: #ffb0b3;
  font-size: .72rem;
  font-weight: 950;
  letter-spacing: .235em;
  margin-bottom: .62rem;
}
.bmi-page-title {
  color: #fff;
  font-size: clamp(2.45rem, 3vw, 3.15rem);
  font-weight: 950;
  line-height: 1.02;
  letter-spacing: -.052em;
  text-shadow: 0 2px 0 rgba(0,0,0,.08), 0 9px 22px rgba(0,0,0,.16);
}
.bmi-page-title::after {
  content: "";
  display: block;
  width: 54px;
  height: 4px;
  margin-top: .72rem;
  border-radius: 99px;
  background: linear-gradient(90deg, #f05a60, #d71920);
  box-shadow: 0 2px 8px rgba(215,25,32,.28);
}
.bmi-pagehead-mark {
  width: 70px;
  height: 70px;
  border-radius: 18px;
  font-size: 1.02rem;
}
.bmi-page-subtitle { font-size: .92rem; margin-top: .55rem; }
@media (max-width: 1050px) {
  .bmi-pagehead { min-height: 124px; padding: 1.45rem 1.45rem; }
  .bmi-page-title { font-size: clamp(2rem, 3.2vw, 2.7rem); }
}
@media (max-width: 650px) {
  .bmi-pagehead { min-height: 0; padding: 1.15rem 1.1rem; }
  .bmi-eyebrow { font-size: .59rem; letter-spacing: .17em; margin-bottom: .48rem; }
  .bmi-page-title { font-size: 1.85rem; line-height: 1.08; }
  .bmi-page-title::after { width: 40px; height: 3px; margin-top: .55rem; }
}

/* V33 · compact navigation with a page-aware context panel */
[data-testid="stSidebar"] [data-testid="stButton"] {
  margin:.085rem 0 !important;
}
[data-testid="stSidebar"] [data-testid="stButton"] > button {
  height:2.62rem !important;
  min-height:2.62rem !important;
  max-height:2.62rem !important;
  padding:.32rem .68rem !important;
  border-radius:9px !important;
  font-size:.80rem !important;
  font-weight:690 !important;
  line-height:1.12 !important;
}
.bmi-sidebar-context {
  margin:.78rem .05rem .25rem;
  padding:.72rem .72rem .78rem;
  border:1px solid rgba(173,194,218,.20);
  border-radius:12px;
  background:linear-gradient(150deg,rgba(7,19,34,.72),rgba(22,48,74,.82));
  box-shadow:inset 0 1px 0 rgba(255,255,255,.035),0 8px 20px rgba(5,14,26,.12);
}
.bmi-sidebar-context-top {
  display:flex;align-items:center;justify-content:space-between;gap:.5rem;
  color:#91a8c2;font-size:.56rem;font-weight:900;letter-spacing:.14em;
}
.bmi-sidebar-context-top span:last-child {
  color:#f0a2a5;border:1px solid rgba(215,25,32,.34);
  background:rgba(215,25,32,.12);border-radius:999px;padding:.12rem .36rem;
  letter-spacing:.07em;
}
.bmi-sidebar-context-title {
  color:#fff;font-size:1rem;font-weight:850;letter-spacing:-.02em;
  line-height:1.2;margin:.48rem 0 .28rem;
}
.bmi-sidebar-context-copy {
  color:#bdcbdc;font-size:.69rem;line-height:1.48;
}
.bmi-sidebar-context-label {
  margin:.55rem 0 .32rem;padding-top:.46rem;
  border-top:1px solid rgba(204,220,239,.13);
  color:#829ab5;font-size:.55rem;font-weight:900;letter-spacing:.13em;
}
.bmi-sidebar-context-chips {display:flex;flex-wrap:wrap;gap:.28rem;}
.bmi-sidebar-chip {
  display:inline-flex;align-items:center;max-width:100%;
  padding:.19rem .38rem;border:1px solid rgba(187,207,229,.18);
  border-radius:6px;background:rgba(255,255,255,.045);
  color:#d8e3ef;font-size:.59rem;font-weight:650;line-height:1.3;
}
.bmi-sidebar-filter {
  display:flex;flex-direction:column;gap:.17rem;margin-top:.58rem;
  padding:.45rem .52rem;border-left:3px solid #d71920;
  border-radius:0 7px 7px 0;background:rgba(255,255,255,.055);
}
.bmi-sidebar-filter span {color:#91a8c2;font-size:.52rem;font-weight:900;letter-spacing:.12em;}
.bmi-sidebar-filter strong {color:#fff;font-size:.68rem;font-weight:800;}
.bmi-sidebar-context-note {
  margin-top:.62rem;padding-top:.55rem;border-top:1px solid rgba(204,220,239,.13);
  color:#9fb2c8;font-size:.63rem;line-height:1.45;
}
.bmi-sidebar-context-note strong {
  display:block;margin-bottom:.18rem;color:#ef9a9e;
  font-size:.52rem;font-weight:900;letter-spacing:.13em;
}
.bmi-sidebar-live {margin-top:.48rem;}
.bmi-sidebar-live-row {
  display:grid;grid-template-columns:minmax(0,1fr) auto;gap:.08rem .45rem;
  align-items:baseline;padding:.34rem .42rem;margin:.22rem 0;
  border:1px solid rgba(182,203,227,.12);border-radius:7px;
  background:rgba(255,255,255,.045);
}
.bmi-sidebar-live-row span {
  color:#a8bbd0;font-size:.57rem;font-weight:750;line-height:1.25;
}
.bmi-sidebar-live-row strong {
  color:#fff;font-size:.69rem;font-weight:850;text-align:right;line-height:1.25;
}
.bmi-sidebar-live-row small {
  grid-column:1 / -1;color:#7f96b0;font-size:.54rem;line-height:1.25;
}
.bmi-sidebar-live-empty {
  margin:.45rem 0;padding:.45rem .5rem;border-radius:7px;
  background:rgba(255,255,255,.04);color:#8fa5bd;font-size:.58rem;line-height:1.4;
}
@media (max-height:760px) {
  .bmi-sidebar-context {padding:.64rem .7rem;margin-top:.58rem;}
  .bmi-sidebar-context-note {display:none;}
  .bmi-sidebar-context-label {margin-top:.55rem;}
}
/* V33.2: narrow sidebar live rows use a stacked layout. The old two-column
   grid allowed long values to claim the intrinsic width and collapsed labels. */
.bmi-sidebar-live-row {
  display:flex !important;
  flex-direction:column !important;
  align-items:stretch !important;
  justify-content:flex-start !important;
  gap:.16rem !important;
  width:100% !important;
  min-width:0 !important;
  box-sizing:border-box !important;
}
.bmi-sidebar-live-row span,
.bmi-sidebar-live-row strong,
.bmi-sidebar-live-row small {
  display:block !important;
  width:100% !important;
  max-width:100% !important;
  min-width:0 !important;
  white-space:normal !important;
  word-break:normal !important;
}
.bmi-sidebar-live-row span {
  flex:none !important;
  overflow-wrap:break-word !important;
}
.bmi-sidebar-live-row strong {
  flex:none !important;
  text-align:left !important;
  overflow-wrap:anywhere !important;
  line-height:1.32 !important;
}
.bmi-sidebar-live-row small {
  flex:none !important;
  grid-column:auto !important;
  overflow-wrap:anywhere !important;
}
@media (prefers-reduced-motion: reduce) {
  [data-testid="stSidebar"] [data-testid="stButton"] > button {transition:none !important;}
}
</style>
"""


@st.cache_resource
def engine():
    return create_engine(DATABASE_URL, pool_pre_ping=True, future=True)


@st.cache_data(ttl=300, show_spinner=False)
def query_df(sql: str, params: dict | None = None) -> pd.DataFrame:
    return pd.read_sql(text(sql), engine(), params=params or {})


def inject_global_styles() -> None:
    st.markdown(APP_CSS, unsafe_allow_html=True)


def sidebar_brand() -> None:
    # The persistent brand is also rendered by the sidebar navigation CSS pseudo-element.
    # Keep this HTML mark available for Streamlit versions that render custom sidebar blocks above nav.
    st.sidebar.markdown(
        """<div class="bmi-brand"><div class="bmi-brand-mark">BM</div>
        <div><div class="bmi-brand-title">Bundesliga Intelligence</div>
        <div class="bmi-brand-sub">Football analytics platform</div></div></div>""",
        unsafe_allow_html=True,
    )


def _build_page_header_markup(title: str, subtitle: str = "", eyebrow: str = "MATCH INTELLIGENCE") -> str:
    """Build one contiguous HTML fragment so Markdown cannot split closing tags into code."""
    initials = {
        "Home": "HOME", "Executive Overview": "BI", "Time Machine Table": "ST", "Team Profile": "CL",
        "Match Predictor": "1X2", "Title & Relegation Race": "RACE", "Home Advantage Lab": "HA",
        "Model Report Card": "ML", "Data Health and Pipeline Monitor": "DQ",
        "Historical Match Explorer": "MATCH", "Club Directory": "CLUB", "Player Statistics": "XI",
        "SQL Lab": "SQL",
    }.get(title, "BM")
    parts = [
        '<div class="bmi-pagehead">',
        '<div class="bmi-pagehead-copy">',
        f'<div class="bmi-eyebrow">{html.escape(str(eyebrow))}</div>',
        f'<div class="bmi-page-title">{html.escape(str(title))}</div>',
    ]
    if subtitle:
        parts.append(f'<div class="bmi-page-subtitle">{html.escape(str(subtitle))}</div>')
    parts.extend([
        '</div>',
        f'<div class="bmi-pagehead-mark">{html.escape(initials)}</div>',
        '</div>',
    ])
    return "".join(parts)


def page_header(title: str, subtitle: str = "", eyebrow: str = "MATCH INTELLIGENCE") -> None:
    """Render the shared page title consistently on every top-level dashboard page."""
    inject_global_styles()
    if st.session_state.get("_bmi_embedded_page", False):
        section_heading(title, subtitle)
        return
    st.markdown(
        _build_page_header_markup(title, subtitle, eyebrow),
        unsafe_allow_html=True,
    )

def section_heading(title: str, subtitle: str | None = None) -> None:
    """Render a section title and its short data-context description."""
    subtitle_html = (
        f'<div class="bmi-section-subtitle">{html.escape(str(subtitle))}</div>'
        if subtitle else ""
    )
    st.markdown(
        f'<div class="bmi-section"><div class="bmi-section-title">{html.escape(str(title))}</div>{subtitle_html}</div>',
        unsafe_allow_html=True,
    )


def metric_cards(items: list[tuple[str, str, str | None]]) -> None:
    cards = []
    for label, value, help_text in items:
        help_html = f'<div class="bmi-kpi-help">{html.escape(str(help_text))}</div>' if help_text else ""
        cards.append(
            f'<div class="bmi-kpi"><div class="bmi-kpi-label">{html.escape(str(label))}</div>'
            f'<div class="bmi-kpi-value">{html.escape(str(value))}</div>{help_html}</div>'
        )
    st.markdown(f'<div class="bmi-card-grid">{"".join(cards)}</div>', unsafe_allow_html=True)


def insight_callout(label: str, message: str) -> None:
    st.markdown(
        f'<div class="bmi-insight"><strong>{html.escape(label)}:</strong> {html.escape(message)}</div>',
        unsafe_allow_html=True,
    )



def analysis_panel(title: str, summary: str, bullets: list[str] | None = None, footnote: str | None = None) -> None:
    """Show one concise data-derived insight with supporting facts and qualification."""
    bullets_html = ""
    if bullets:
        items = "".join(
            f'<div class="bmi-analysis-item">{html.escape(str(item))}</div>'
            for item in bullets if item
        )
        bullets_html = f'<div class="bmi-analysis-list">{items}</div>' if items else ""
    foot_html = (
        f'<div class="bmi-analysis-foot">{html.escape(str(footnote))}</div>'
        if footnote else ""
    )
    st.markdown(
        f'<div class="bmi-analysis-panel"><div class="bmi-analysis-kicker">DATA INSIGHT</div>'
        f'<div class="bmi-analysis-title">{html.escape(str(title))}</div>'
        f'<div class="bmi-analysis-summary">{html.escape(str(summary))}</div>'
        f'{bullets_html}{foot_html}</div>',
        unsafe_allow_html=True,
    )


def definition_strip(items: list[tuple[str, str]]) -> None:
    """Legacy compatibility shim: V13 removes generic definition-card filler."""
    return None


def render_chart(fig, height: int = 390, key: str | None = None) -> None:
    """Apply a consistent analyst-style Plotly canvas and responsive rendering."""
    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font=dict(family="Inter, Segoe UI, Arial, sans-serif", size=12, color="#34445a"),
        height=height,
        autosize=True,
        margin=dict(l=24, r=24, t=48, b=34),
        hovermode="x unified" if len(fig.data) > 1 else "closest",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0,
                    bgcolor="rgba(255,255,255,.88)", font=dict(size=11), title_text=""),
        hoverlabel=dict(bgcolor="#14243a", font=dict(color="#ffffff", size=12), bordercolor="#14243a"),
        title_font=dict(size=15, color="#14243a"),
    )
    fig.update_xaxes(showgrid=False, linecolor="#dfe5ed", tickfont=dict(color="#66758a", size=11), automargin=True)
    fig.update_yaxes(showgrid=True, gridcolor="#edf1f5", zerolinecolor="#dfe5ed",
                     tickfont=dict(color="#66758a", size=11), automargin=True)
    st.plotly_chart(fig, width="stretch", theme=None, key=key,
                    config={"responsive": True, "displaylogo": False, "scrollZoom": False,
                            "modeBarButtonsToRemove": ["lasso2d", "select2d"]})


def render_table(frame: pd.DataFrame, height: int = 440, **kwargs) -> None:
    """Render a responsive table using only broadly supported dataframe arguments.

    Table framing is provided by the shared CSS rule for ``stDataFrame``.  Do not
    forward ``border`` to ``st.dataframe``: several installed Streamlit releases
    do not expose that keyword on ArrowMixin.dataframe.
    """
    if frame is None or frame.empty:
        st.info("No records are available for this selection.")
        return
    # Keep callers forward-compatible if a page passes border as a presentation hint.
    # The visible border is applied in APP_CSS, not through the Streamlit dataframe API.
    kwargs.pop("border", None)
    st.dataframe(frame, width="stretch", height=height, hide_index=True, **kwargs)


def season_label(year: int) -> str:
    return f"{int(year)}/{str(int(year) + 1)[-2:]}"


def available_leagues() -> pd.DataFrame:
    return query_df("SELECT league_shortcut,league_name,tier FROM dim_league ORDER BY tier")


def available_seasons(league: str) -> list[int]:
    df = query_df(
        "SELECT DISTINCT season_start_year FROM fact_match WHERE league_shortcut=:l ORDER BY season_start_year DESC",
        {"l": league},
    )
    return df.season_start_year.astype(int).tolist() if not df.empty else []


def teams_for_league(league: str) -> pd.DataFrame:
    return query_df(
        """SELECT DISTINCT t.team_id,t.team_name,t.short_name,t.icon_url FROM dim_team t
        JOIN fact_match m ON t.team_id IN (m.home_team_id,m.away_team_id)
        WHERE m.league_shortcut=:l ORDER BY t.team_name""",
        {"l": league},
    )


def model_config() -> dict:
    path = ROOT / "reports" / "model_config.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
    return {"home_advantage": 60.0, "probability_scale": 400.0, "draw_intercept": -0.25}


def latest_team_ratings(league: str) -> dict[int, float]:
    df = query_df(
        """SELECT DISTINCT ON (e.team_id) e.team_id,e.rating_after
        FROM elo_rating e JOIN fact_match m USING(match_id)
        WHERE m.league_shortcut=:league ORDER BY e.team_id,m.kickoff_utc DESC,m.match_id DESC""",
        {"league": league},
    )
    return dict(zip(df.team_id.astype(int), df.rating_after.astype(float))) if not df.empty else {}


def require_database() -> bool:
    try:
        query_df("SELECT 1 AS ok")
        return True
    except Exception as exc:
        st.error("The dashboard cannot connect to PostgreSQL.")
        with st.expander("Connection diagnostics"):
            st.code("docker compose up -d", language="powershell")
            st.caption("Check your local .env settings and Docker database health before retrying.")
            st.exception(exc)
        return False
