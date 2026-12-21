"""SOC/NOC Operations Console stylesheet (Option C — black + red + amber).

All visual rules live here and consume the single token block emitted by
``theme.css_variables()``. The stylesheet restyles the complete existing
eight-page console and adds the operations-console components (gauges, system
health LEDs, compact KPI rail, dense control-room panels). No data semantics
are encoded here.
"""

from __future__ import annotations

from .theme import css_variables

_CSS = r"""
/* ============================================================
   Base canvas + Streamlit chrome
   ============================================================ */
html, body, [class*="css"] { font-family: var(--sctp-font); }
.stApp {
  background:
    radial-gradient(1100px 520px at 6% -12%, rgba(240, 68, 56, 0.10), transparent 60%),
    radial-gradient(820px 460px at 98% -6%, rgba(245, 166, 35, 0.055), transparent 56%),
    radial-gradient(900px 620px at 55% 112%, rgba(240, 68, 56, 0.045), transparent 62%),
    linear-gradient(180deg, var(--sctp-bg) 0%, var(--sctp-bg-deep) 100%);
  color: var(--sctp-text);
}
header[data-testid="stHeader"] {
  background: rgba(11, 11, 13, 0.88);
  backdrop-filter: blur(14px);
  border-bottom: 1px solid rgba(255, 255, 255, 0.06);
}
.block-container {
  padding-top: 3.45rem;
  padding-bottom: 2.0rem;
  max-width: 1780px;
  padding-left: 1.25rem;
  padding-right: 1.25rem;
}
h1, h2, h3, h4 { color: var(--sctp-text); letter-spacing: -0.02em; }
p, li, label, .stMarkdown { color: var(--sctp-text-soft); }
a { color: var(--sctp-amber) !important; text-decoration: none; }
a:hover { color: var(--sctp-text) !important; text-decoration: underline; }
code {
  font-family: var(--sctp-mono);
  color: var(--sctp-amber);
  background: rgba(245, 166, 35, 0.09);
  border: 1px solid rgba(245, 166, 35, 0.18);
  border-radius: 5px;
  padding: 0.05rem 0.3rem;
  font-size: 0.86em;
}
hr { border-color: var(--sctp-border-soft); }
.mono { font-family: var(--sctp-mono); }
.sctp-icon { display: block; }

/* Native compatibility widgets: AppTest/accessibility only, never visible */
div[class*="st-key-sctp_native_"] { display: none !important; }

/* Default Streamlit column rhythm: dense control-room grid */
div[data-testid="stHorizontalBlock"] { gap: 0.65rem; }
div[data-testid="column"] { min-width: 0; }

/* ============================================================
   Sidebar — operations navigation
   ============================================================ */
section[data-testid="stSidebar"] {
  width: var(--sctp-sidebar-width) !important;
  min-width: var(--sctp-sidebar-width) !important;
  background:
    linear-gradient(180deg, rgba(240, 68, 56, 0.055) 0%, transparent 190px),
    linear-gradient(180deg, #111114 0%, #0B0B0D 56%, #070708 100%);
  border-right: 1px solid #2A2A33;
  box-shadow: 8px 0 28px rgba(0, 0, 0, 0.45);
}
section[data-testid="stSidebar"] > div { background: transparent; }
section[data-testid="stSidebar"] .stSidebarContent { padding-top: 0.9rem; }
section[data-testid="stSidebar"] .sctp-brand-card {
  position: relative;
  overflow: hidden;
  background:
    radial-gradient(260px 140px at 0% 0%, rgba(240, 68, 56, 0.16), transparent 72%),
    linear-gradient(148deg, #24242C 0%, #1A1A1F 56%, #111114 100%);
  border: 1px solid #383843;
  border-top: 2px solid var(--sctp-cyan);
  border-radius: 13px;
  padding: 12px 12px 10px;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.05), 0 12px 26px rgba(0, 0, 0, 0.42);
}
section[data-testid="stSidebar"] .sctp-brand-card::after {
  content: "";
  position: absolute;
  inset: auto 0 0 0;
  height: 1px;
  background: linear-gradient(90deg, rgba(245, 166, 35, 0.55), transparent 78%);
}
section[data-testid="stSidebar"] .sctp-brand-row { display: flex; align-items: center; gap: 10px; }
section[data-testid="stSidebar"] .sctp-brand-mark {
  width: 40px;
  height: 40px;
  border-radius: 10px;
  display: grid;
  place-items: center;
  flex: 0 0 auto;
  background: linear-gradient(135deg, var(--sctp-cyan) 0%, #B91C1C 100%);
  color: #FFF7F2;
  font-family: var(--sctp-mono);
  font-size: 0.86rem;
  font-weight: 800;
  letter-spacing: 0.02em;
  box-shadow: 0 0 22px rgba(240, 68, 56, 0.32);
}
section[data-testid="stSidebar"] .sctp-side-brand {
  color: var(--sctp-text);
  font-family: var(--sctp-mono);
  font-size: 1.08rem;
  font-weight: 800;
  letter-spacing: 0.09em;
  line-height: 1.15;
}
section[data-testid="stSidebar"] .sctp-side-sub {
  color: var(--sctp-muted);
  font-size: 0.60rem;
  line-height: 1.42;
  margin-top: 2px;
}
section[data-testid="stSidebar"] .sctp-brand-ops {
  margin-top: 9px;
  display: inline-block;
  padding: 3px 7px;
  border-radius: 4px;
  border: 1px solid rgba(245, 166, 35, 0.34);
  background: rgba(245, 166, 35, 0.08);
  color: var(--sctp-amber);
  font-family: var(--sctp-mono);
  font-size: 0.52rem;
  font-weight: 700;
  letter-spacing: 0.10em;
}
section[data-testid="stSidebar"] .sctp-brand-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 7px;
  padding-top: 7px;
  border-top: 1px solid rgba(255, 255, 255, 0.07);
  color: var(--sctp-muted);
  font-family: var(--sctp-mono);
  font-size: 0.53rem;
  letter-spacing: 0.06em;
}
section[data-testid="stSidebar"] .sctp-nav-label {
  color: var(--sctp-amber);
  font-family: var(--sctp-mono);
  font-size: 0.52rem;
  font-weight: 700;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  margin: 11px 2px 4px;
}
section[data-testid="stSidebar"] div[role="radiogroup"] { gap: 4px; }
section[data-testid="stSidebar"] div[role="radiogroup"] > label {
  position: relative;
  display: flex;
  align-items: center;
  gap: 2px;
  width: 100%;
  margin: 0;
  padding: 8px 10px 8px 11px;
  border-radius: 8px;
  border: 1px solid transparent;
  background: rgba(255, 255, 255, 0.022);
  cursor: pointer;
  transition: background 0.15s ease, border-color 0.15s ease, transform 0.15s ease;
}
section[data-testid="stSidebar"] div[role="radiogroup"] > label:hover {
  background: rgba(240, 68, 56, 0.085);
  border-color: rgba(240, 68, 56, 0.28);
}
section[data-testid="stSidebar"] div[role="radiogroup"] > label:has([aria-checked="true"]) {
  background: linear-gradient(90deg, rgba(240, 68, 56, 0.26) 0%, rgba(240, 68, 56, 0.08) 58%, rgba(245, 166, 35, 0.05) 100%);
  border-color: rgba(240, 68, 56, 0.55);
  box-shadow: inset 3px 0 0 var(--sctp-cyan), inset -2px 0 0 rgba(245, 166, 35, 0.55), 0 0 18px rgba(240, 68, 56, 0.10);
}
section[data-testid="stSidebar"] div[role="radiogroup"] > label > div:first-of-type { display: none !important; }
section[data-testid="stSidebar"] div[role="radiogroup"] > label > div:last-of-type { width: 100%; }
section[data-testid="stSidebar"] div[role="radiogroup"] > label p {
  color: var(--sctp-text-soft) !important;
  font-size: 0.76rem !important;
  font-weight: 620;
  line-height: 1.3;
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
  white-space: normal;
}
section[data-testid="stSidebar"] div[role="radiogroup"] > label p::before {
  color: var(--sctp-muted);
  font-family: var(--sctp-mono);
  font-size: 0.68rem;
  width: 14px;
  text-align: center;
  flex: 0 0 auto;
}
section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-of-type(1) p::before { content: "\25C8"; }
section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-of-type(2) p::before { content: "\21C4"; }
section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-of-type(3) p::before { content: "\224B"; }
section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-of-type(4) p::before { content: "\25A4"; }
section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-of-type(5) p::before { content: "\2713"; }
section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-of-type(6) p::before { content: "\2B21"; }
section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-of-type(7) p::before { content: "\2315"; }
section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-of-type(8) p::before { content: "\2318"; }
section[data-testid="stSidebar"] div[role="radiogroup"] > label:has([aria-checked="true"]) p { color: var(--sctp-text) !important; }
section[data-testid="stSidebar"] div[role="radiogroup"] > label:has([aria-checked="true"]) p::before { color: var(--sctp-amber); }
section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-of-type(6),
section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-of-type(8) { margin-top: 24px; }
section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-of-type(6)::before,
section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-of-type(8)::before {
  position: absolute;
  left: 3px;
  top: -17px;
  color: var(--sctp-muted);
  font-family: var(--sctp-mono);
  font-size: 0.49rem;
  font-weight: 700;
  letter-spacing: 0.15em;
  pointer-events: none;
  white-space: nowrap;
}
section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-of-type(6)::before { content: "INTELLIGENCE"; }
section[data-testid="stSidebar"] div[role="radiogroup"] > label:nth-of-type(8)::before { content: "DEVELOPER"; }
section[data-testid="stSidebar"] .stCaptionContainer p {
  font-family: var(--sctp-mono);
  font-size: 0.56rem !important;
  line-height: 1.55;
  color: var(--sctp-muted) !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] { display: none; }
section[data-testid="stSidebar"] hr { margin: 8px 0 6px; opacity: 0.35; }

/* ============================================================
   Top command bar
   ============================================================ */
.sctp-topbar {
  position: relative;
  overflow: hidden;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(500px, 0.98fr);
  gap: 14px;
  align-items: center;
  background:
    radial-gradient(520px 200px at 0% 0%, rgba(240, 68, 56, 0.13), transparent 70%),
    linear-gradient(118deg, rgba(34, 34, 41, 0.96) 0%, rgba(22, 22, 27, 0.97) 48%, rgba(14, 14, 17, 0.98) 100%);
  border: 1px solid #3A3A45;
  border-top: 2px solid var(--sctp-cyan);
  border-radius: 13px;
  padding: 11px 15px 11px 17px;
  margin: 0 0 9px;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.045), 0 14px 34px rgba(0, 0, 0, 0.42);
}
.sctp-topbar::before {
  content: "";
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 3px;
  background: linear-gradient(180deg, var(--sctp-red), var(--sctp-cyan) 45%, var(--sctp-amber));
}
.sctp-topbar::after {
  content: "";
  position: absolute;
  top: 0;
  right: 0;
  width: 190px;
  height: 2px;
  background: linear-gradient(90deg, transparent, var(--sctp-amber));
}
.sctp-topbar-left { position: relative; z-index: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.sctp-eyebrow-row { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
.sctp-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 7px;
  border-radius: 4px;
  background: linear-gradient(120deg, rgba(240, 68, 56, 0.28), rgba(240, 68, 56, 0.10));
  border: 1px solid rgba(240, 68, 56, 0.55);
  color: #FFDAD5;
  font-family: var(--sctp-mono);
  font-size: 0.56rem;
  font-weight: 800;
  letter-spacing: 0.10em;
  text-transform: uppercase;
}
.sctp-view-pill {
  display: inline-flex;
  align-items: center;
  padding: 2px 8px;
  border-radius: 4px;
  background: rgba(245, 166, 35, 0.08);
  border: 1px solid rgba(245, 166, 35, 0.26);
  color: var(--sctp-amber);
  font-family: var(--sctp-mono);
  font-size: 0.54rem;
  letter-spacing: 0.10em;
  text-transform: uppercase;
}
.sctp-identity-line {
  color: var(--sctp-muted);
  font-family: var(--sctp-mono);
  font-size: 0.56rem;
  letter-spacing: 0.055em;
  margin-top: 3px;
  line-height: 1.4;
  overflow-wrap: anywhere;
}
.sctp-topbar h1 {
  margin: 1px 0 0;
  color: var(--sctp-text);
  font-size: clamp(1.22rem, 1.55vw, 1.52rem);
  line-height: 1.15;
  font-weight: 790;
  letter-spacing: -0.025em;
  padding: 0;
}
.sctp-topbar-desc { color: var(--sctp-text-soft); font-size: 0.72rem; line-height: 1.42; max-width: 860px; margin-top: 2px; }
.sctp-hud-grid { position: relative; z-index: 1; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
.sctp-hud-chip {
  min-width: 0;
  background: linear-gradient(160deg, rgba(14, 14, 17, 0.88), rgba(26, 26, 31, 0.82));
  border: 1px solid rgba(255, 255, 255, 0.075);
  border-left: 2px solid rgba(240, 68, 56, 0.50);
  border-radius: 7px;
  padding: 6px 8px 5px;
}
.sctp-hud-chip .k {
  display: flex;
  align-items: center;
  gap: 5px;
  color: var(--sctp-muted);
  font-family: var(--sctp-mono);
  font-size: 0.49rem;
  font-weight: 700;
  letter-spacing: 0.11em;
  text-transform: uppercase;
  line-height: 1.3;
}
.sctp-hud-chip .v {
  color: var(--sctp-text);
  font-family: var(--sctp-mono);
  font-size: 0.66rem;
  font-weight: 700;
  line-height: 1.38;
  margin-top: 1px;
  overflow-wrap: anywhere;
}
.sctp-hud-chip .n { color: var(--sctp-muted); font-size: 0.54rem; line-height: 1.32; overflow-wrap: anywhere; }
.sctp-status-dot { width: 6px; height: 6px; border-radius: 50%; display: inline-block; flex: 0 0 auto; }
.sctp-status-dot.online { background: var(--sctp-green); box-shadow: 0 0 8px rgba(50, 196, 141, 0.85); }
.sctp-status-dot.offline { background: var(--sctp-red); box-shadow: 0 0 8px rgba(255, 53, 69, 0.8); }
.sctp-status-dot.recorded { background: var(--sctp-amber); box-shadow: 0 0 7px rgba(245, 166, 35, 0.65); }
.sctp-status-text.online { color: var(--sctp-green) !important; }
.sctp-status-text.offline { color: var(--sctp-red) !important; }

/* ============================================================
   Section headings + source captions
   ============================================================ */
.sctp-sec-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  margin: 11px 0 5px;
  padding-bottom: 5px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}
.sctp-sec-main { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.sctp-sec-kicker {
  color: var(--sctp-amber);
  font-family: var(--sctp-mono);
  font-size: 0.52rem;
  font-weight: 700;
  letter-spacing: 0.15em;
  text-transform: uppercase;
}
.sctp-sec-title {
  position: relative;
  color: var(--sctp-text);
  font-size: 0.94rem;
  font-weight: 750;
  letter-spacing: -0.015em;
  line-height: 1.3;
  padding-left: 10px;
}
.sctp-sec-title::before {
  content: "";
  position: absolute;
  left: 0;
  top: 0.18em;
  bottom: 0.18em;
  width: 3px;
  border-radius: 2px;
  background: linear-gradient(180deg, var(--sctp-red), var(--sctp-amber));
}
.sctp-sec-sub { color: var(--sctp-muted); font-size: 0.67rem; line-height: 1.4; padding-left: 10px; max-width: 1080px; }
.sctp-sec-right { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }
.sctp-source {
  color: var(--sctp-muted);
  font-family: var(--sctp-mono);
  font-size: 0.55rem;
  letter-spacing: 0.035em;
  line-height: 1.45;
  margin: 2px 0 5px;
  overflow-wrap: anywhere;
}

/* ============================================================
   Panel primitive — charcoal glass with restrained red/amber edge
   ============================================================ */
.sctp-panel {
  position: relative;
  overflow: hidden;
  background:
    linear-gradient(155deg, rgba(36, 36, 43, 0.94) 0%, rgba(25, 25, 30, 0.96) 52%, rgba(15, 15, 18, 0.98) 100%);
  border: 1px solid #353540;
  border-radius: 11px;
  padding: 10px 12px 9px;
  margin: 0 0 8px;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.045), 0 10px 24px rgba(0, 0, 0, 0.36);
}
.sctp-panel::before {
  content: "";
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 1px;
  background: linear-gradient(90deg, rgba(240, 68, 56, 0.72), rgba(245, 166, 35, 0.34) 45%, transparent 88%);
  pointer-events: none;
}
.sctp-panel-cyan { border-top-color: rgba(240, 68, 56, 0.75); }
.sctp-panel-amber { border-top-color: rgba(245, 166, 35, 0.72); }
.sctp-panel-teal { border-top-color: rgba(50, 196, 141, 0.62); }
.sctp-panel-violet { border-top-color: rgba(255, 122, 89, 0.62); }
.sctp-panel-red { border-top-color: rgba(255, 53, 69, 0.78); }
.sctp-panel-corner { position: absolute; width: 10px; height: 10px; pointer-events: none; opacity: 0.9; z-index: 1; }
.sctp-panel-corner.tl { top: 0; left: 0; border-top: 2px solid var(--sctp-cyan); border-left: 2px solid var(--sctp-cyan); border-top-left-radius: 9px; }
.sctp-panel-corner.br { bottom: 0; right: 0; border-bottom: 2px solid var(--sctp-amber); border-right: 2px solid var(--sctp-amber); border-bottom-right-radius: 9px; }
.sctp-panel-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 8px; margin-bottom: 5px; }
.sctp-panel-head-main { min-width: 0; }
.sctp-panel-kicker {
  color: var(--sctp-amber);
  font-family: var(--sctp-mono);
  font-size: 0.50rem;
  font-weight: 700;
  letter-spacing: 0.13em;
  text-transform: uppercase;
  line-height: 1.35;
}
.sctp-panel-title { color: var(--sctp-text); font-size: 0.85rem; font-weight: 750; letter-spacing: -0.01em; line-height: 1.3; margin-top: 1px; }
.sctp-panel-sub { color: var(--sctp-muted); font-size: 0.65rem; line-height: 1.4; margin-top: 1px; }
.sctp-panel-right { flex: 0 0 auto; display: flex; align-items: center; gap: 4px; flex-wrap: wrap; }
.sctp-panel-foot {
  margin-top: 6px;
  padding-top: 5px;
  border-top: 1px solid rgba(255, 255, 255, 0.07);
  color: var(--sctp-muted);
  font-family: var(--sctp-mono);
  font-size: 0.54rem;
  line-height: 1.45;
  overflow-wrap: anywhere;
}

/* ============================================================
   Pills, meters, factors, mini/node stats
   ============================================================ */
.sctp-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  white-space: normal;
  max-width: 100%;
  padding: 2px 6px;
  border-radius: 4px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  background: rgba(255, 255, 255, 0.04);
  color: var(--sctp-text-soft);
  font-family: var(--sctp-mono);
  font-size: 0.53rem;
  font-weight: 700;
  letter-spacing: 0.055em;
  text-transform: uppercase;
  line-height: 1.3;
  overflow-wrap: anywhere;
}
.sctp-pill-ok { color: var(--sctp-green); background: rgba(50, 196, 141, 0.10); border-color: rgba(50, 196, 141, 0.42); }
.sctp-pill-warn { color: var(--sctp-amber); background: rgba(245, 166, 35, 0.10); border-color: rgba(245, 166, 35, 0.42); }
.sctp-pill-danger { color: #FFC9CE; background: rgba(255, 53, 69, 0.16); border-color: rgba(255, 53, 69, 0.56); }
.sctp-pill-info { color: #FFD7D2; background: rgba(240, 68, 56, 0.12); border-color: rgba(240, 68, 56, 0.42); }
.sctp-pill-neutral { color: var(--sctp-text-soft); background: rgba(255, 255, 255, 0.045); border-color: rgba(255, 255, 255, 0.16); }
.sctp-pill-violet { color: #FFD0C4; background: rgba(255, 122, 89, 0.12); border-color: rgba(255, 122, 89, 0.42); }
.sctp-meter { display: block; width: 100%; height: 4px; border-radius: 999px; background: rgba(255, 255, 255, 0.08); overflow: hidden; }
.sctp-meter-fill { display: block; height: 100%; border-radius: 999px; background: linear-gradient(90deg, var(--sctp-cyan), var(--sctp-red)); }
.sctp-meter-cyan .sctp-meter-fill { background: linear-gradient(90deg, #B91C1C, var(--sctp-cyan), var(--sctp-red)); }
.sctp-meter-teal .sctp-meter-fill { background: linear-gradient(90deg, #1E8F66, var(--sctp-green)); }
.sctp-meter-amber .sctp-meter-fill { background: linear-gradient(90deg, #B87412, var(--sctp-amber)); }
.sctp-meter-blue .sctp-meter-fill { background: linear-gradient(90deg, #5E6678, var(--sctp-blue)); }
.sctp-meter-violet .sctp-meter-fill { background: linear-gradient(90deg, var(--sctp-amber), var(--sctp-violet)); }
.sctp-meter-red .sctp-meter-fill { background: linear-gradient(90deg, var(--sctp-cyan), var(--sctp-red)); }
.sctp-factor-list { display: flex; flex-direction: column; gap: 6px; margin-top: 3px; }
.sctp-factor { min-width: 0; }
.sctp-factor-top { display: flex; justify-content: space-between; gap: 8px; font-size: 0.64rem; color: var(--sctp-text-soft); margin-bottom: 3px; }
.sctp-factor-top span:first-child { min-width: 0; overflow-wrap: anywhere; }
.sctp-factor-top span:last-child { font-family: var(--sctp-mono); color: var(--sctp-amber); white-space: nowrap; }
.sctp-mini-stats { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 5px; margin: 5px 0; }
.sctp-mini-stat {
  background: linear-gradient(160deg, rgba(11, 11, 13, 0.82), rgba(22, 22, 27, 0.72));
  border: 1px solid rgba(255, 255, 255, 0.075);
  border-left: 2px solid rgba(240, 68, 56, 0.45);
  border-radius: 7px;
  padding: 6px 8px;
  min-width: 0;
}
.sctp-mini-stat .k { font-family: var(--sctp-mono); font-size: 0.49rem; letter-spacing: 0.10em; text-transform: uppercase; color: var(--sctp-muted); line-height: 1.3; }
.sctp-mini-stat .v { font-family: var(--sctp-mono); font-size: 0.82rem; font-weight: 750; color: var(--sctp-text); margin-top: 2px; overflow-wrap: anywhere; line-height: 1.2; }
.sctp-node-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 5px; }
.sctp-node-stat { background: rgba(11, 11, 13, 0.72); border: 1px solid rgba(255, 255, 255, 0.075); border-radius: 7px; padding: 6px 8px; min-width: 0; }
.sctp-node-stat .k { font-family: var(--sctp-mono); font-size: 0.48rem; letter-spacing: 0.10em; text-transform: uppercase; color: var(--sctp-muted); }
.sctp-node-stat .v { font-family: var(--sctp-mono); font-size: 0.78rem; font-weight: 750; color: var(--sctp-text); margin-top: 2px; overflow-wrap: anywhere; }

/* ============================================================
   KPI cards — top rail
   ============================================================ */
.sctp-kpi-grid { display: grid; gap: 8px; margin: 0 0 8px; align-items: stretch; }
.sctp-kpi-grid.cols-1 { grid-template-columns: 1fr; }
.sctp-kpi-grid.cols-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.sctp-kpi-grid.cols-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.sctp-kpi-grid.cols-4 { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.sctp-kpi-grid.cols-5 { grid-template-columns: repeat(5, minmax(0, 1fr)); }
.sctp-kpi-grid.cols-6 { grid-template-columns: repeat(6, minmax(0, 1fr)); }
.sctp-kpi {
  position: relative;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-height: 106px;
  padding: 9px 10px 8px;
  background:
    radial-gradient(300px 130px at 100% 0%, rgba(240, 68, 56, 0.09), transparent 68%),
    linear-gradient(155deg, rgba(36, 36, 43, 0.96) 0%, rgba(23, 23, 28, 0.97) 55%, rgba(14, 14, 17, 0.99) 100%);
  border: 1px solid #363642;
  border-radius: 10px;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.045), 0 8px 20px rgba(0, 0, 0, 0.32);
  transition: transform 0.16s ease, border-color 0.16s ease;
}
.sctp-kpi:hover { transform: translateY(-1px); border-color: rgba(240, 68, 56, 0.52); }
.sctp-kpi::before { content: ""; position: absolute; top: 0; left: 0; right: 0; height: 2px; opacity: 0.95; }
.sctp-kpi-cyan::before { background: linear-gradient(90deg, var(--sctp-cyan), var(--sctp-red), transparent 88%); }
.sctp-kpi-teal::before { background: linear-gradient(90deg, var(--sctp-green), transparent 86%); }
.sctp-kpi-green::before { background: linear-gradient(90deg, var(--sctp-green), transparent 86%); }
.sctp-kpi-blue::before { background: linear-gradient(90deg, var(--sctp-blue), transparent 86%); }
.sctp-kpi-amber::before { background: linear-gradient(90deg, var(--sctp-amber), transparent 86%); }
.sctp-kpi-violet::before { background: linear-gradient(90deg, var(--sctp-violet), transparent 86%); }
.sctp-kpi-red::before { background: linear-gradient(90deg, var(--sctp-red), transparent 86%); }
.sctp-kpi-glow { display: none; }
.sctp-kpi-top { display: flex; align-items: center; gap: 6px; min-width: 0; }
.sctp-kpi-icon {
  width: 25px;
  height: 25px;
  border-radius: 7px;
  display: grid;
  place-items: center;
  background: rgba(11, 11, 13, 0.62);
  border: 1px solid rgba(255, 255, 255, 0.09);
  flex: 0 0 auto;
}
.sctp-kpi-label {
  color: var(--sctp-text-soft);
  font-family: var(--sctp-mono);
  font-size: 0.52rem;
  font-weight: 700;
  letter-spacing: 0.09em;
  text-transform: uppercase;
  line-height: 1.32;
  min-width: 0;
  flex: 1;
}
.sctp-kpi-top .sctp-pill { flex: 0 0 auto; font-size: 0.47rem; padding: 1px 5px; }
.sctp-kpi-kicker { font-family: var(--sctp-mono); font-size: 0.50rem; letter-spacing: 0.1em; text-transform: uppercase; color: var(--sctp-muted); }
.sctp-kpi-value {
  color: var(--sctp-text);
  font-family: var(--sctp-mono);
  font-size: clamp(1.22rem, 1.55vw, 1.62rem);
  font-weight: 800;
  letter-spacing: -0.035em;
  line-height: 1.12;
  overflow-wrap: anywhere;
}
.sctp-kpi-value.medium { font-size: clamp(1.0rem, 1.25vw, 1.24rem); letter-spacing: -0.02em; }
.sctp-kpi-value.compact { font-size: clamp(0.84rem, 1.0vw, 0.98rem); letter-spacing: -0.01em; line-height: 1.25; }
.sctp-kpi-desc { color: var(--sctp-muted); font-size: 0.62rem; line-height: 1.36; flex: 1; overflow-wrap: anywhere; }
.sctp-kpi-foot { display: flex; align-items: center; gap: 7px; margin-top: 1px; min-height: 24px; }
.sctp-kpi-spark { flex: 0 0 auto; line-height: 0; }
.sctp-spark { display: block; }
.sctp-kpi-spark-label { font-family: var(--sctp-mono); font-size: 0.49rem; color: var(--sctp-muted); letter-spacing: 0.03em; line-height: 1.3; overflow-wrap: anywhere; }
.sctp-kpi-meter-foot .sctp-meter { flex: 1; }

/* ============================================================
   Status / product / info cards
   ============================================================ */
.sctp-status-grid { display: grid; gap: 8px; margin: 6px 0 9px; align-items: stretch; }
.sctp-status-grid.cols-1 { grid-template-columns: 1fr; }
.sctp-status-grid.cols-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.sctp-status-grid.cols-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.sctp-status-grid.cols-4 { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.sctp-status-card {
  position: relative;
  overflow: hidden;
  height: 100%;
  display: flex;
  flex-direction: column;
  gap: 5px;
  background: linear-gradient(155deg, rgba(35, 35, 42, 0.94), rgba(16, 16, 19, 0.98));
  border: 1px solid #353540;
  border-left: 3px solid var(--sctp-cyan);
  border-radius: 10px;
  padding: 10px 11px 9px;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.04), 0 8px 20px rgba(0, 0, 0, 0.30);
}
.sctp-status-teal, .sctp-status-green { border-left-color: var(--sctp-green); }
.sctp-status-amber { border-left-color: var(--sctp-amber); }
.sctp-status-blue { border-left-color: var(--sctp-blue); }
.sctp-status-violet { border-left-color: var(--sctp-violet); }
.sctp-status-red { border-left-color: var(--sctp-red); }
.sctp-status-head { display: flex; align-items: center; gap: 6px; min-width: 0; }
.sctp-status-icon {
  width: 25px;
  height: 25px;
  border-radius: 7px;
  display: grid;
  place-items: center;
  background: rgba(11, 11, 13, 0.62);
  border: 1px solid rgba(255, 255, 255, 0.085);
  flex: 0 0 auto;
}
.sctp-status-title { flex: 1; min-width: 0; font-size: 0.76rem; font-weight: 720; color: var(--sctp-text); line-height: 1.3; overflow-wrap: anywhere; }
.sctp-status-sub { color: var(--sctp-muted); font-size: 0.63rem; line-height: 1.38; }
.sctp-status-lines { display: flex; flex-direction: column; gap: 2px; margin-top: 1px; }
.sctp-status-line { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; font-size: 0.64rem; line-height: 1.38; }
.sctp-status-key { color: var(--sctp-muted); flex: 0 0 auto; }
.sctp-status-val { font-family: var(--sctp-mono); color: var(--sctp-text-soft); text-align: right; overflow-wrap: anywhere; min-width: 0; }
.sctp-status-foot { margin-top: auto; padding-top: 5px; border-top: 1px solid rgba(255, 255, 255, 0.07); font-family: var(--sctp-mono); font-size: 0.54rem; color: var(--sctp-muted); line-height: 1.42; overflow-wrap: anywhere; }

.sctp-product-grid { display: grid; gap: 8px; margin: 7px 0 9px; align-items: stretch; }
.sctp-product-grid.cols-1 { grid-template-columns: 1fr; }
.sctp-product-grid.cols-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.sctp-product-grid.cols-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.sctp-product-grid.cols-4 { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.sctp-product-card {
  position: relative;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  background:
    radial-gradient(260px 130px at 100% 0%, rgba(240, 68, 56, 0.07), transparent 70%),
    linear-gradient(155deg, rgba(35, 35, 42, 0.95), rgba(17, 17, 21, 0.98));
  border: 1px solid #363642;
  border-radius: 10px;
  padding: 10px 11px 9px;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.04), 0 8px 22px rgba(0, 0, 0, 0.30);
  transition: transform 0.16s ease, border-color 0.16s ease;
}
.sctp-product-card:hover { transform: translateY(-1px); border-color: rgba(240, 68, 56, 0.5); }
.sctp-product-card::before { content: ""; position: absolute; top: 0; left: 0; right: 0; height: 2px; background: linear-gradient(90deg, var(--sctp-cyan), var(--sctp-amber), transparent 90%); }
.sctp-product-card.extension::before { background: linear-gradient(90deg, var(--sctp-amber), var(--sctp-violet), transparent 90%); }
.sctp-product-head { display: flex; align-items: center; gap: 6px; }
.sctp-product-icon { width: 26px; height: 26px; border-radius: 7px; display: grid; place-items: center; background: rgba(11, 11, 13, 0.62); border: 1px solid rgba(255, 255, 255, 0.09); flex: 0 0 auto; }
.sctp-product-kicker { flex: 1; min-width: 0; font-family: var(--sctp-mono); font-size: 0.49rem; letter-spacing: 0.11em; text-transform: uppercase; color: var(--sctp-muted); }
.sctp-product-index { font-family: var(--sctp-mono); font-size: 0.55rem; color: var(--sctp-amber); }
.sctp-product-name { color: var(--sctp-text); font-family: var(--sctp-mono); font-size: 0.79rem; font-weight: 750; line-height: 1.28; margin-top: 3px; overflow-wrap: anywhere; }
.sctp-product-version { color: var(--sctp-muted); font-family: var(--sctp-mono); font-size: 0.54rem; letter-spacing: 0.04em; }
.sctp-product-rows { color: var(--sctp-amber); font-family: var(--sctp-mono); font-size: 1.34rem; font-weight: 800; letter-spacing: -0.04em; line-height: 1.15; margin-top: 2px; overflow-wrap: anywhere; }
.sctp-product-rows-unit { font-family: var(--sctp-font); font-size: 0.56rem; color: var(--sctp-muted); font-weight: 600; letter-spacing: 0.06em; margin-left: 5px; text-transform: uppercase; }
.sctp-product-badges { display: flex; flex-wrap: wrap; gap: 4px; margin: 3px 0 1px; }
.sctp-product-facts { display: grid; grid-template-columns: 1fr; gap: 3px; margin-top: 4px; padding-top: 6px; border-top: 1px solid rgba(255, 255, 255, 0.07); }
.sctp-product-fact { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; font-size: 0.61rem; line-height: 1.38; }
.sctp-product-fact span { color: var(--sctp-muted); flex: 0 0 auto; }
.sctp-product-fact strong { color: var(--sctp-text-soft); font-family: var(--sctp-mono); font-size: 0.58rem; font-weight: 600; text-align: right; overflow-wrap: anywhere; }
.sctp-product-prov { margin-top: 4px; font-size: 0.61rem; line-height: 1.38; color: var(--sctp-muted); }
.sctp-product-prov span { display: block; font-family: var(--sctp-mono); font-size: 0.49rem; text-transform: uppercase; letter-spacing: 0.11em; color: var(--sctp-amber); margin-bottom: 1px; }
.sctp-product-prov div { color: var(--sctp-text-soft); overflow-wrap: anywhere; }
.sctp-product-hint { margin-top: auto; padding-top: 7px; font-family: var(--sctp-mono); font-size: 0.54rem; letter-spacing: 0.04em; color: var(--sctp-amber); }

.sctp-info-grid { display: grid; gap: 8px; margin: 6px 0 9px; align-items: stretch; }
.sctp-info-grid.cols-1 { grid-template-columns: 1fr; }
.sctp-info-grid.cols-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.sctp-info-grid.cols-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.sctp-info-grid.cols-4 { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.sctp-info-card { height: 100%; margin: 0; display: flex; flex-direction: column; gap: 6px; }
.sctp-info-head { display: flex; align-items: center; gap: 7px; }
.sctp-info-icon { width: 28px; height: 28px; border-radius: 8px; display: grid; place-items: center; background: rgba(11, 11, 13, 0.65); border: 1px solid rgba(255, 255, 255, 0.09); flex: 0 0 auto; }
.sctp-info-head .sctp-panel-title { font-size: 0.82rem; }
.sctp-info-body { font-size: 0.71rem; color: var(--sctp-text-soft); line-height: 1.48; }
.sctp-info-body strong { color: var(--sctp-text); }

/* ============================================================
   Donut + gauges + health LEDs (new operations components)
   ============================================================ */
.sctp-donut-wrap { display: flex; align-items: center; gap: 13px; flex-wrap: wrap; margin: 4px 0 2px; }
.sctp-donut {
  position: relative;
  border-radius: 50%;
  display: grid;
  place-items: center;
  flex: 0 0 auto;
  box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.06), 0 0 22px rgba(240, 68, 56, 0.08);
}
.sctp-donut::after { content: ""; position: absolute; inset: 16%; border-radius: 50%; background: #121216; box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.09); }
.sctp-donut-center { position: relative; z-index: 1; text-align: center; line-height: 1.18; max-width: 66%; }
.sctp-donut-center strong { display: block; font-family: var(--sctp-mono); font-size: 0.95rem; color: var(--sctp-text); font-weight: 800; overflow-wrap: anywhere; }
.sctp-donut-center span { display: block; font-size: 0.51rem; color: var(--sctp-muted); text-transform: uppercase; letter-spacing: 0.08em; margin-top: 2px; }
.sctp-donut-legend { display: flex; flex-direction: column; gap: 5px; flex: 1; min-width: 140px; }
.sctp-donut-legend-row { display: flex; align-items: center; gap: 6px; font-size: 0.65rem; line-height: 1.32; }
.sctp-donut-dot { width: 8px; height: 8px; border-radius: 2px; flex: 0 0 auto; }
.sctp-donut-legend-label { color: var(--sctp-text-soft); flex: 1; min-width: 0; overflow-wrap: anywhere; }
.sctp-donut-legend-val { font-family: var(--sctp-mono); color: var(--sctp-text); font-size: 0.62rem; white-space: nowrap; }
.sctp-donut-legend-pct { color: var(--sctp-muted); font-size: 0.55rem; margin-left: 4px; }

.sctp-gauge-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; justify-items: center; margin: 3px 0 7px; }
.sctp-gauge { display: flex; flex-direction: column; align-items: center; text-align: center; min-width: 0; --gauge-color: var(--sctp-cyan); }
.sctp-gauge-red { --gauge-color: var(--sctp-red); }
.sctp-gauge-amber { --gauge-color: var(--sctp-amber); }
.sctp-gauge-green { --gauge-color: var(--sctp-green); }
.sctp-gauge-steel { --gauge-color: var(--sctp-blue); }
.sctp-gauge-ring {
  position: relative;
  border-radius: 50%;
  padding: 5px;
  display: grid;
  place-items: center;
  background: conic-gradient(var(--gauge-color) calc(var(--pct) * 1%), rgba(255, 255, 255, 0.075) 0);
  box-shadow: 0 0 16px rgba(0, 0, 0, 0.42);
}
.sctp-gauge-core {
  width: 100%;
  height: 100%;
  border-radius: 50%;
  background: radial-gradient(circle at 50% 35%, #1E1E24 0%, #101013 75%);
  border: 1px solid rgba(255, 255, 255, 0.07);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  line-height: 1.15;
  padding: 2px;
}
.sctp-gauge-core strong { color: var(--sctp-text); font-family: var(--sctp-mono); font-size: 0.80rem; font-weight: 800; letter-spacing: -0.02em; overflow-wrap: anywhere; }
.sctp-gauge-core span { color: var(--sctp-muted); font-family: var(--sctp-mono); font-size: 0.43rem; letter-spacing: 0.08em; text-transform: uppercase; margin-top: 1px; }
.sctp-gauge-sub { color: var(--sctp-muted); font-family: var(--sctp-mono); font-size: 0.49rem; line-height: 1.3; margin-top: 3px; overflow-wrap: anywhere; }

.sctp-health-list { display: flex; flex-direction: column; margin: 1px 0 0; }
.sctp-health-row {
  display: grid;
  grid-template-columns: 8px minmax(0, 1fr) auto;
  align-items: center;
  gap: 7px;
  padding: 4px 1px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.055);
}
.sctp-health-row:last-child { border-bottom: none; }
.sctp-health-led { width: 7px; height: 7px; border-radius: 50%; background: var(--sctp-blue); display: inline-block; }
.sctp-health-live .sctp-health-led { background: var(--sctp-green); box-shadow: 0 0 9px rgba(50, 196, 141, 0.85); }
.sctp-health-offline .sctp-health-led { background: var(--sctp-red); box-shadow: 0 0 9px rgba(255, 53, 69, 0.8); }
.sctp-health-historical .sctp-health-led { background: var(--sctp-amber); box-shadow: 0 0 7px rgba(245, 166, 35, 0.65); }
.sctp-health-recorded .sctp-health-led { background: var(--sctp-blue); box-shadow: 0 0 6px rgba(142, 150, 168, 0.55); }
.sctp-health-main { min-width: 0; }
.sctp-health-name { display: flex; align-items: center; gap: 4px; color: var(--sctp-text); font-size: 0.68rem; font-weight: 690; line-height: 1.28; }
.sctp-health-icon { color: var(--sctp-muted); display: inline-flex; }
.sctp-health-detail { color: var(--sctp-muted); font-family: var(--sctp-mono); font-size: 0.50rem; line-height: 1.32; overflow-wrap: anywhere; }
.sctp-health-state {
  font-family: var(--sctp-mono);
  font-size: 0.48rem;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  padding: 2px 5px;
  border-radius: 4px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: var(--sctp-text-soft);
  background: rgba(255, 255, 255, 0.035);
  white-space: nowrap;
}
.sctp-health-live .sctp-health-state { color: var(--sctp-green); border-color: rgba(50, 196, 141, 0.42); background: rgba(50, 196, 141, 0.09); }
.sctp-health-offline .sctp-health-state { color: #FFC9CE; border-color: rgba(255, 53, 69, 0.56); background: rgba(255, 53, 69, 0.14); }
.sctp-health-historical .sctp-health-state { color: var(--sctp-amber); border-color: rgba(245, 166, 35, 0.42); background: rgba(245, 166, 35, 0.09); }
.sctp-health-recorded .sctp-health-state { color: var(--sctp-text-soft); border-color: rgba(255, 255, 255, 0.16); background: rgba(255, 255, 255, 0.04); }

/* Operations-specific helpers used by the Overview command centre */
.sctp-ops-activity-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin: 4px 0 6px;
  padding: 5px 7px;
  border: 1px solid rgba(255, 255, 255, 0.07);
  border-radius: 7px;
  background: rgba(11, 11, 13, 0.62);
}
.sctp-ops-activity-strip .label { color: var(--sctp-muted); font-family: var(--sctp-mono); font-size: 0.49rem; letter-spacing: 0.07em; text-transform: uppercase; line-height: 1.35; }
.sctp-ops-activity-strip .label strong { display: block; color: var(--sctp-text-soft); font-weight: 700; letter-spacing: 0.03em; }
.sctp-ops-alert {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: 5px;
  padding: 5px 8px;
  border: 1px solid rgba(255, 53, 69, 0.36);
  border-left: 3px solid var(--sctp-red);
  border-radius: 6px;
  background: rgba(255, 53, 69, 0.07);
  color: var(--sctp-text-soft);
  font-size: 0.63rem;
  line-height: 1.35;
}
.sctp-ops-alert strong { color: var(--sctp-text); font-family: var(--sctp-mono); font-size: 0.72rem; }
.sctp-ops-split-stats { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 5px; margin: 5px 0 6px; }
.sctp-ops-split-stats .item { padding: 5px 6px; border: 1px solid rgba(255, 255, 255, 0.07); border-radius: 6px; background: rgba(11, 11, 13, 0.6); min-width: 0; }
.sctp-ops-split-stats .k { color: var(--sctp-muted); font-family: var(--sctp-mono); font-size: 0.44rem; letter-spacing: 0.08em; text-transform: uppercase; line-height: 1.3; }
.sctp-ops-split-stats .v { color: var(--sctp-text); font-family: var(--sctp-mono); font-size: 0.70rem; font-weight: 750; margin-top: 1px; overflow-wrap: anywhere; }
.sctp-ops-compact .sctp-panel-title { font-size: 0.80rem; }
.sctp-ops-compact .sctp-panel-kicker { font-size: 0.47rem; }
.sctp-ops-compact .sctp-panel-sub { font-size: 0.60rem; }
.sctp-ops-compact .sctp-table td { padding: 4px 6px; font-size: 0.63rem; }
.sctp-ops-compact .sctp-table thead th { padding: 5px 6px; font-size: 0.48rem; }
.sctp-ops-compact .sctp-panel-foot { font-size: 0.50rem; margin-top: 4px; padding-top: 4px; }

/* ============================================================
   Callouts, replay banner, architecture strip
   ============================================================ */
.sctp-callout {
  position: relative;
  display: flex;
  align-items: flex-start;
  gap: 9px;
  border-radius: 9px;
  border: 1px solid #34343F;
  border-left: 3px solid var(--sctp-cyan);
  background: linear-gradient(100deg, rgba(240, 68, 56, 0.09), rgba(20, 20, 24, 0.92) 58%);
  padding: 8px 11px;
  margin: 6px 0 8px;
  color: var(--sctp-text-soft);
  font-size: 0.71rem;
  line-height: 1.48;
  overflow-wrap: anywhere;
}
.sctp-callout strong { color: var(--sctp-text); }
.sctp-callout-icon {
  width: 24px;
  height: 24px;
  border-radius: 6px;
  display: grid;
  place-items: center;
  flex: 0 0 auto;
  background: rgba(240, 68, 56, 0.12);
  border: 1px solid rgba(240, 68, 56, 0.32);
  color: var(--sctp-cyan);
}
.sctp-callout-title { color: var(--sctp-text); font-weight: 720; font-size: 0.74rem; margin-bottom: 1px; line-height: 1.35; }
.sctp-callout-body { min-width: 0; }
.sctp-callout-note { background: linear-gradient(100deg, rgba(240, 68, 56, 0.085), rgba(20, 20, 24, 0.92) 58%); border-left-color: var(--sctp-cyan); }
.sctp-callout-ok { background: linear-gradient(100deg, rgba(50, 196, 141, 0.085), rgba(20, 20, 24, 0.92) 58%); border-left-color: var(--sctp-green); }
.sctp-callout-ok .sctp-callout-icon { background: rgba(50, 196, 141, 0.11); border-color: rgba(50, 196, 141, 0.32); color: var(--sctp-green); }
.sctp-callout-warn { background: linear-gradient(100deg, rgba(245, 166, 35, 0.10), rgba(20, 20, 24, 0.92) 58%); border-left-color: var(--sctp-amber); }
.sctp-callout-warn .sctp-callout-icon { background: rgba(245, 166, 35, 0.11); border-color: rgba(245, 166, 35, 0.35); color: var(--sctp-amber); }
.sctp-callout-replay { background: linear-gradient(100deg, rgba(245, 166, 35, 0.10), rgba(240, 68, 56, 0.05) 52%, rgba(20, 20, 24, 0.92)); border-left-color: var(--sctp-amber); }
.sctp-callout-danger { background: linear-gradient(100deg, rgba(255, 53, 69, 0.11), rgba(20, 20, 24, 0.92) 58%); border-left-color: var(--sctp-red); }
.sctp-callout-danger .sctp-callout-icon { background: rgba(255, 53, 69, 0.12); border-color: rgba(255, 53, 69, 0.35); color: var(--sctp-red); }

.sctp-replay-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
  background: linear-gradient(100deg, rgba(245, 166, 35, 0.12), rgba(240, 68, 56, 0.05) 58%, rgba(18, 18, 22, 0.94));
  border: 1px solid rgba(245, 166, 35, 0.32);
  border-left: 3px solid var(--sctp-amber);
  border-radius: 9px;
  padding: 8px 11px;
  margin-bottom: 7px;
}
.sctp-replay-title { color: var(--sctp-text); font-family: var(--sctp-mono); font-size: 0.74rem; font-weight: 800; letter-spacing: 0.08em; }
.sctp-replay-tag {
  color: var(--sctp-amber);
  background: rgba(245, 166, 35, 0.10);
  border: 1px solid rgba(245, 166, 35, 0.42);
  border-radius: 4px;
  padding: 2px 7px;
  font-family: var(--sctp-mono);
  font-size: 0.53rem;
  font-weight: 700;
  letter-spacing: 0.07em;
}
.sctp-replay-sub { width: 100%; color: var(--sctp-text-soft); font-size: 0.70rem; line-height: 1.46; }
.sctp-arch-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; margin: 6px 0 9px; }
.sctp-arch-card {
  background: linear-gradient(155deg, rgba(35, 35, 42, 0.92), rgba(15, 15, 18, 0.98));
  border: 1px solid #353540;
  border-top: 2px solid rgba(240, 68, 56, 0.62);
  border-radius: 9px;
  padding: 9px 10px;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.035);
}
.sctp-arch-num { color: var(--sctp-amber); font-family: var(--sctp-mono); font-size: 0.50rem; letter-spacing: 0.12em; }
.sctp-arch-title { color: var(--sctp-text); font-size: 0.78rem; font-weight: 720; margin: 3px 0 2px; }
.sctp-arch-desc { color: var(--sctp-muted); font-size: 0.64rem; line-height: 1.42; }

/* ============================================================
   Tables — dense SOC data grids
   ============================================================ */
.sctp-panel pre, .sctp-info-card pre, .sctp-callout pre, .stMarkdown pre {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  word-break: break-word;
  max-width: 100%;
}
.sctp-table-wrap {
  margin: 5px 0 2px;
  border: 1px solid #33333E;
  border-radius: 8px;
  overflow-x: auto;
  background: rgba(9, 9, 11, 0.72);
  max-width: 100%;
}
.sctp-table { width: 100%; border-collapse: collapse; font-size: 0.69rem; min-width: 0 !important; }
.sctp-table thead th {
  position: sticky;
  top: 0;
  z-index: 1;
  background: linear-gradient(180deg, #26262E 0%, #1B1B21 100%);
  color: var(--sctp-amber);
  font-family: var(--sctp-mono);
  font-size: 0.50rem;
  letter-spacing: 0.09em;
  text-transform: uppercase;
  font-weight: 700;
  text-align: left;
  padding: 7px 8px;
  border-bottom: 1px solid rgba(240, 68, 56, 0.45);
  white-space: normal;
  overflow-wrap: anywhere;
}
.sctp-table th.num, .sctp-table td.num { text-align: right; font-family: var(--sctp-mono); font-variant-numeric: tabular-nums; }
.sctp-table th.center, .sctp-table td.center { text-align: center; }
.sctp-table td {
  padding: 6px 8px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.055);
  color: var(--sctp-text-soft);
  vertical-align: middle;
  line-height: 1.38;
  overflow-wrap: anywhere;
}
.sctp-table tbody tr:nth-child(even) td { background: rgba(255, 255, 255, 0.022); }
.sctp-table tbody tr:hover td { background: rgba(240, 68, 56, 0.075); color: var(--sctp-text); }
.sctp-table tbody tr:last-child td { border-bottom: none; }
.sctp-table td:first-child { color: var(--sctp-text); font-weight: 600; }
.sctp-table td.num:first-child { font-weight: 700; }
.sctp-table-compact td { padding: 4px 7px; font-size: 0.64rem; }
.sctp-table-compact thead th { padding: 5px 7px; font-size: 0.48rem; }
.sctp-table-empty { text-align: center; color: var(--sctp-muted) !important; padding: 12px !important; }
.sctp-table code, .sctp-table .mono { font-family: var(--sctp-mono); font-size: 0.63rem; }
.sctp-row-ok td { background: rgba(50, 196, 141, 0.045) !important; }
.sctp-row-warn td { background: rgba(245, 166, 35, 0.06) !important; }
.sctp-row-danger td { background: rgba(255, 53, 69, 0.07) !important; }

/* ============================================================
   Timeline — amber processing path
   ============================================================ */
.sctp-timeline { display: flex; flex-direction: column; margin: 3px 0 1px; }
.sctp-timeline-item { position: relative; display: grid; grid-template-columns: 22px minmax(0, 1fr); gap: 8px; padding-bottom: 8px; }
.sctp-timeline-item::before { content: ""; position: absolute; left: 10.5px; top: 21px; bottom: -2px; width: 1px; background: linear-gradient(180deg, rgba(245, 166, 35, 0.65), rgba(245, 166, 35, 0.12)); }
.sctp-timeline-item:last-child { padding-bottom: 0; }
.sctp-timeline-item:last-child::before { display: none; }
.sctp-timeline-dot {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: rgba(245, 166, 35, 0.12);
  border: 1px solid rgba(245, 166, 35, 0.48);
  color: var(--sctp-amber);
  font-family: var(--sctp-mono);
  font-size: 0.50rem;
  font-weight: 800;
  z-index: 1;
}
.sctp-timeline-item.ok .sctp-timeline-dot { background: rgba(50, 196, 141, 0.12); border-color: rgba(50, 196, 141, 0.46); color: var(--sctp-green); }
.sctp-timeline-item.warn .sctp-timeline-dot { background: rgba(255, 53, 69, 0.12); border-color: rgba(255, 53, 69, 0.46); color: var(--sctp-red); }
.sctp-timeline-title { color: var(--sctp-text); font-size: 0.72rem; font-weight: 720; line-height: 1.3; }
.sctp-timeline-meta { color: var(--sctp-amber); font-family: var(--sctp-mono); font-size: 0.56rem; line-height: 1.4; margin-top: 1px; overflow-wrap: anywhere; }
.sctp-timeline-body { color: var(--sctp-text-soft); font-size: 0.65rem; line-height: 1.4; margin-top: 1px; overflow-wrap: anywhere; }

/* ============================================================
   Lineage, search cards, API hero, node inspector
   ============================================================ */
.sctp-lineage-panel {
  background: linear-gradient(155deg, rgba(32, 32, 39, 0.90), rgba(14, 14, 17, 0.97));
  border: 1px solid #353540;
  border-top: 2px solid rgba(240, 68, 56, 0.55);
  border-radius: 10px;
  padding: 9px 11px 10px;
  margin: 6px 0;
}
.sctp-lineage-head { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
.sctp-lineage-source { font-family: var(--sctp-mono); font-size: 0.68rem; font-weight: 700; color: var(--sctp-text); }
.sctp-lineage-chain { display: flex; align-items: stretch; flex-wrap: wrap; gap: 6px; margin-top: 7px; }
.sctp-lineage-node {
  flex: 1 1 148px;
  min-width: 138px;
  background: rgba(10, 10, 12, 0.72);
  border: 1px solid rgba(255, 255, 255, 0.075);
  border-left: 3px solid var(--sctp-cyan);
  border-radius: 8px;
  padding: 7px 9px;
}
.sctp-lineage-node.source { border-left-color: var(--sctp-amber); }
.sctp-lineage-node.silver { border-left-color: var(--sctp-blue); }
.sctp-lineage-node.staging, .sctp-lineage-node.gold { border-left-color: var(--sctp-green); }
.sctp-lineage-node .ln-layer { font-family: var(--sctp-mono); font-size: 0.47rem; letter-spacing: 0.12em; text-transform: uppercase; color: var(--sctp-muted); }
.sctp-lineage-node .ln-id { color: var(--sctp-text); font-family: var(--sctp-mono); font-size: 0.65rem; font-weight: 700; margin-top: 2px; overflow-wrap: anywhere; }
.sctp-lineage-node .ln-rows { color: var(--sctp-amber); font-family: var(--sctp-mono); font-size: 0.63rem; margin-top: 3px; }
.sctp-lineage-node .ln-path { color: var(--sctp-muted); font-size: 0.55rem; line-height: 1.38; margin-top: 3px; overflow-wrap: anywhere; }
.sctp-lineage-edge { flex: 0 1 150px; align-self: center; display: flex; flex-direction: column; align-items: center; gap: 2px; max-width: 160px; text-align: center; color: var(--sctp-muted); font-size: 0.55rem; line-height: 1.32; }
.sctp-lineage-edge .arrow { color: var(--sctp-amber); font-family: var(--sctp-mono); font-size: 0.9rem; line-height: 1; }

.sctp-search-card {
  background: linear-gradient(150deg, rgba(35, 35, 42, 0.88), rgba(15, 15, 18, 0.97));
  border: 1px solid #353540;
  border-left: 3px solid var(--sctp-cyan);
  border-radius: 10px;
  padding: 9px 11px;
  margin: 6px 0 4px;
  box-shadow: 0 8px 20px rgba(0, 0, 0, 0.30);
}
.sctp-search-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }
.sctp-search-rank { color: var(--sctp-amber); font-family: var(--sctp-mono); font-size: 0.61rem; font-weight: 750; letter-spacing: 0.08em; }
.sctp-search-score { color: var(--sctp-green); font-family: var(--sctp-mono); font-size: 0.63rem; font-weight: 700; }
.sctp-search-path { color: var(--sctp-text); font-family: var(--sctp-mono); font-size: 0.69rem; margin-top: 4px; overflow-wrap: anywhere; }
.sctp-search-badges { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 5px; }
.sctp-search-meta { color: var(--sctp-muted); font-family: var(--sctp-mono); font-size: 0.55rem; margin-top: 4px; overflow-wrap: anywhere; }
.sctp-search-meter { display: flex; align-items: center; gap: 7px; margin-top: 6px; }
.sctp-search-meter .sctp-meter { flex: 1; }
.sctp-search-meter-label { font-family: var(--sctp-mono); font-size: 0.53rem; color: var(--sctp-muted); white-space: nowrap; }
.sctp-search-excerpt {
  margin-top: 7px;
  padding: 7px 9px;
  border-radius: 7px;
  background: rgba(8, 8, 10, 0.66);
  border: 1px solid rgba(255, 255, 255, 0.065);
  color: var(--sctp-text-soft);
  font-family: var(--sctp-mono);
  font-size: 0.62rem;
  line-height: 1.5;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.sctp-method, .sctp-api-method { display: inline-block; padding: 2px 6px; border-radius: 4px; font-family: var(--sctp-mono); font-size: 0.52rem; font-weight: 800; letter-spacing: 0.06em; }
.sctp-method-get, .sctp-api-method-get { color: #071B12; background: linear-gradient(120deg, var(--sctp-green), #1E8F66); }
.sctp-method-other, .sctp-api-method-post, .sctp-api-method-put, .sctp-api-method-patch, .sctp-api-method-delete { color: #2A090B; background: linear-gradient(120deg, var(--sctp-amber), var(--sctp-red)); }
.sctp-endpoint, .sctp-endpoint-path { font-family: var(--sctp-mono); font-size: 0.66rem; color: var(--sctp-text); overflow-wrap: anywhere; }

.sctp-api-hero {
  position: relative;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  background:
    radial-gradient(420px 160px at 0% 0%, rgba(50, 196, 141, 0.10), transparent 70%),
    linear-gradient(120deg, rgba(36, 36, 43, 0.94), rgba(17, 17, 21, 0.97));
  border: 1px solid #353540;
  border-top: 2px solid rgba(50, 196, 141, 0.60);
  border-radius: 11px;
  padding: 11px 13px;
  margin: 6px 0 8px;
  box-shadow: 0 10px 26px rgba(0, 0, 0, 0.36);
}
.sctp-api-status { display: flex; align-items: center; gap: 9px; }
.sctp-api-orb {
  width: 34px;
  height: 34px;
  border-radius: 9px;
  display: grid;
  place-items: center;
  background: rgba(50, 196, 141, 0.12);
  border: 1px solid rgba(50, 196, 141, 0.45);
  color: var(--sctp-green);
}
.sctp-api-orb.offline { background: rgba(255, 53, 69, 0.14); border-color: rgba(255, 53, 69, 0.48); color: var(--sctp-red); }
.sctp-api-title { font-family: var(--sctp-mono); font-size: 0.90rem; font-weight: 800; color: var(--sctp-text); letter-spacing: 0.04em; }
.sctp-api-sub { color: var(--sctp-muted); font-size: 0.63rem; margin-top: 2px; }
.sctp-api-meta { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
.sctp-api-links { display: flex; gap: 6px; flex-wrap: wrap; }
.sctp-api-links a {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 8px;
  border-radius: 6px;
  background: rgba(10, 10, 12, 0.7);
  border: 1px solid #353540;
  font-family: var(--sctp-mono);
  font-size: 0.59rem;
  color: var(--sctp-amber) !important;
}
.sctp-api-links a:hover { border-color: rgba(245, 166, 35, 0.50); text-decoration: none; }

.sctp-node-hero {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 9px;
  background: linear-gradient(120deg, rgba(240, 68, 56, 0.12), rgba(20, 20, 24, 0.9));
  border: 1px solid rgba(240, 68, 56, 0.30);
  border-radius: 9px;
  padding: 8px 9px;
  margin-bottom: 6px;
}
.sctp-node-id { font-family: var(--sctp-mono); font-size: 1.22rem; font-weight: 800; color: var(--sctp-text); letter-spacing: -0.03em; line-height: 1.1; }
.sctp-node-zone { font-family: var(--sctp-mono); font-size: 1.20rem; font-weight: 800; color: var(--sctp-amber); letter-spacing: -0.02em; line-height: 1.15; margin-top: 1px; }
.sctp-node-label { font-family: var(--sctp-mono); font-size: 0.51rem; letter-spacing: 0.10em; text-transform: uppercase; color: var(--sctp-muted); }
.sctp-node-bars { display: flex; flex-direction: column; gap: 6px; margin-top: 7px; }

/* ============================================================
   Chart cards
   ============================================================ */
.sctp-chart-head {
  position: relative;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  background: linear-gradient(120deg, rgba(35, 35, 42, 0.95), rgba(16, 16, 19, 0.97));
  border: 1px solid #353540;
  border-top: 2px solid rgba(240, 68, 56, 0.65);
  border-bottom: 1px solid rgba(255, 255, 255, 0.065);
  border-radius: 11px 11px 0 0;
  padding: 8px 12px 7px;
  margin: 5px 0 0;
}
.sctp-chart-head-main { min-width: 0; }
.sctp-chart-kicker { font-family: var(--sctp-mono); font-size: 0.49rem; letter-spacing: 0.14em; text-transform: uppercase; color: var(--sctp-amber); }
.sctp-chart-title { color: var(--sctp-text); font-size: 0.84rem; font-weight: 740; letter-spacing: -0.01em; line-height: 1.3; }
.sctp-chart-sub { color: var(--sctp-muted); font-size: 0.64rem; line-height: 1.38; margin-top: 1px; }
.sctp-chart-source { color: var(--sctp-muted); font-family: var(--sctp-mono); font-size: 0.51rem; line-height: 1.42; max-width: 50%; text-align: right; overflow-wrap: anywhere; }
.sctp-chart-source span { color: var(--sctp-amber); margin-right: 5px; letter-spacing: 0.08em; font-weight: 700; }
div[data-testid="stPlotlyChart"] {
  background: linear-gradient(180deg, rgba(20, 20, 24, 0.96), rgba(11, 11, 13, 0.98));
  border: 1px solid #353540;
  border-top: none;
  border-radius: 0 0 11px 11px;
  padding: 3px 3px 1px;
  box-shadow: 0 10px 24px rgba(0, 0, 0, 0.34);
  overflow: hidden;
}
.element-container:has(.sctp-chart-head) + .element-container { margin-top: -0.62rem; }
.element-container:has(.sctp-chart-head) + .element-container div[data-testid="stPlotlyChart"] { margin-top: 0; }
.js-plotly-plot .plotly .modebar { top: 4px !important; right: 4px !important; }
.modebar { opacity: 0.42; }
.modebar:hover { opacity: 1; }
.stPlotlyChart + div { margin-top: 0.3rem; }

/* ============================================================
   Streamlit controls — forms, expanders, alerts, inputs
   ============================================================ */
div[class*="st-key-traffic-toolbar"],
div[data-testid="stForm"] > div[data-testid="stVerticalBlockBorderWrapper"] {
  background: linear-gradient(155deg, rgba(35, 35, 42, 0.88), rgba(15, 15, 18, 0.97));
  border: 1px solid #353540;
  border-top: 2px solid rgba(240, 68, 56, 0.55);
  border-radius: 10px;
  padding: 10px 12px 8px;
  margin: 6px 0 8px;
  box-shadow: 0 10px 24px rgba(0, 0, 0, 0.32);
}
div[class*="st-key-graph-toolbar"] {
  background: linear-gradient(155deg, rgba(35, 35, 42, 0.88), rgba(15, 15, 18, 0.97));
  border: 1px solid #353540;
  border-top: 2px solid rgba(245, 166, 35, 0.55);
  border-radius: 10px;
  padding: 9px 12px 7px;
  margin: 5px 0 8px;
}
div[class*="st-key-discovery-search-panel"] {
  background: linear-gradient(150deg, rgba(35, 35, 42, 0.90), rgba(15, 15, 18, 0.98));
  border: 1px solid #353540;
  border-top: 2px solid rgba(240, 68, 56, 0.55);
  border-radius: 10px;
  padding: 12px 14px 9px;
  margin: 7px 0 9px;
  box-shadow: 0 12px 28px rgba(0, 0, 0, 0.36);
}
div[data-testid="stForm"] { background: transparent; border: none; padding: 0; }
div[data-testid="stExpander"] {
  background: rgba(20, 20, 24, 0.78);
  border: 1px solid #33333E;
  border-radius: 8px;
  overflow: hidden;
  margin: 5px 0;
}
div[data-testid="stExpander"] summary { color: var(--sctp-text-soft); font-size: 0.74rem; font-weight: 620; padding: 7px 11px; }
div[data-testid="stExpander"] summary:hover { color: var(--sctp-amber); }
div[data-testid="stExpander"] [data-testid="stExpanderDetails"] { padding: 4px 12px 9px; }
div[data-testid="stDataFrame"] { border: 1px solid #33333E; border-radius: 8px; overflow: hidden; }
.stTextInput input, .stDateInput input, .stNumberInput input, .stTextArea textarea {
  background: rgba(9, 9, 11, 0.86) !important;
  color: var(--sctp-text) !important;
  border-color: #3A3A45 !important;
  border-radius: 7px !important;
  font-size: 0.78rem !important;
}
.stTextInput input:focus, .stDateInput input:focus {
  border-color: var(--sctp-cyan) !important;
  box-shadow: 0 0 0 2px rgba(240, 68, 56, 0.16) !important;
}
div[data-baseweb="select"] > div {
  background: rgba(9, 9, 11, 0.86) !important;
  border-color: #3A3A45 !important;
  border-radius: 7px !important;
  font-size: 0.76rem !important;
}
div[data-baseweb="select"] span { color: var(--sctp-text) !important; }
.stSlider [data-baseweb="slider"] div[role="slider"] { background: var(--sctp-cyan) !important; box-shadow: 0 0 0 2px rgba(240, 68, 56, 0.25) !important; }
.stSlider [data-baseweb="slider"] > div > div { background: var(--sctp-amber) !important; }
.stButton button, .stFormSubmitButton button, button[kind="primary"] {
  background: linear-gradient(120deg, var(--sctp-red) 0%, var(--sctp-cyan) 58%, #B91C1C 100%) !important;
  color: #FFF7F2 !important;
  border: 1px solid rgba(255, 255, 255, 0.14) !important;
  border-radius: 8px !important;
  font-weight: 750 !important;
  letter-spacing: 0.01em;
  box-shadow: 0 6px 18px rgba(240, 68, 56, 0.24);
}
.stButton button p, .stFormSubmitButton button p { color: #FFF7F2 !important; font-weight: 750; }
.stButton button:hover, .stFormSubmitButton button:hover { filter: brightness(1.08); }
div[data-testid="stAlert"] {
  background: rgba(245, 166, 35, 0.08);
  border: 1px solid rgba(245, 166, 35, 0.28);
  border-radius: 9px;
}
div[data-testid="stAlert"] p { color: var(--sctp-text) !important; }
.stCaptionContainer p, div[data-testid="stCaptionContainer"] p, .stCaptionContainer {
  color: var(--sctp-muted) !important;
  font-size: 0.65rem !important;
  line-height: 1.5;
}
label[data-testid="stWidgetLabel"] p {
  color: var(--sctp-muted) !important;
  font-size: 0.59rem !important;
  font-weight: 700;
  letter-spacing: 0.065em;
  text-transform: uppercase;
}
div[data-testid="stToolbar"] { background: transparent; }
.stAppDeployButton { display: none; }
div[data-testid="stTabs"] button { color: var(--sctp-muted); }
div[data-testid="stTabs"] button[aria-selected="true"] { color: var(--sctp-amber); border-bottom-color: var(--sctp-cyan); }

/* Footer */
.sctp-footer {
  margin-top: 18px;
  padding-top: 9px;
  border-top: 1px solid rgba(255, 255, 255, 0.075);
  color: var(--sctp-muted);
  font-family: var(--sctp-mono);
  font-size: 0.57rem;
  line-height: 1.55;
  letter-spacing: 0.02em;
}

/* ============================================================
   Responsive — desktop, laptop and narrow safety
   ============================================================ */
@media (max-width: 1500px) {
  .block-container { padding-left: 1.05rem; padding-right: 1.05rem; }
  .sctp-topbar { padding: 10px 13px 10px 15px; gap: 10px; }
  .sctp-hud-chip { padding: 6px 7px; }
  .sctp-kpi { padding: 9px 9px 8px; min-height: 102px; }
  .sctp-kpi-grid.cols-5 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .sctp-product-card { padding: 9px 10px 8px; }
  .sctp-panel { padding: 9px 10px 8px; }
}
@media (max-width: 1380px) {
  .sctp-topbar { grid-template-columns: 1fr; gap: 7px; }
  .sctp-hud-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 5px; }
  .sctp-hud-chip { padding: 5px 7px; }
  .sctp-hud-chip .n { display: none; }
  .sctp-hud-chip .k { font-size: 0.47rem; letter-spacing: 0.07em; }
  .sctp-hud-chip .v { font-size: 0.61rem; }
  .sctp-kpi-grid.cols-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .sctp-kpi-grid.cols-6 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .sctp-product-grid.cols-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .sctp-kpi-value { font-size: clamp(1.08rem, 1.7vw, 1.38rem); }
  .sctp-kpi-value.medium { font-size: clamp(0.92rem, 1.3vw, 1.08rem); }
  .sctp-kpi-value.compact { font-size: clamp(0.78rem, 1.0vw, 0.9rem); }
  .sctp-chart-source { max-width: 44%; }
  .sctp-arch-grid { gap: 6px; }
  .sctp-table { font-size: 0.65rem; }
  .sctp-table td { padding: 5px 6px; }
  .sctp-table thead th { padding: 6px 6px; font-size: 0.47rem; letter-spacing: 0.06em; }
  .sctp-table-compact td { padding: 4px 6px; font-size: 0.60rem; }
  .sctp-table-compact thead th { padding: 5px 6px; }
  .sctp-ops-split-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 1020px) {
  .sctp-topbar { grid-template-columns: 1fr; }
  .sctp-hud-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .sctp-kpi-grid.cols-2, .sctp-kpi-grid.cols-3, .sctp-kpi-grid.cols-4,
  .sctp-kpi-grid.cols-5, .sctp-kpi-grid.cols-6 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .sctp-product-grid.cols-2, .sctp-product-grid.cols-3, .sctp-product-grid.cols-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .sctp-status-grid.cols-3, .sctp-status-grid.cols-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .sctp-arch-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .sctp-info-grid.cols-2, .sctp-info-grid.cols-3 { grid-template-columns: 1fr; }
}
@media (max-width: 760px) {
  .sctp-kpi-grid.cols-2, .sctp-kpi-grid.cols-3, .sctp-kpi-grid.cols-4,
  .sctp-kpi-grid.cols-5, .sctp-kpi-grid.cols-6 { grid-template-columns: 1fr; }
  .sctp-product-grid.cols-2, .sctp-product-grid.cols-3, .sctp-product-grid.cols-4 { grid-template-columns: 1fr; }
  .sctp-status-grid.cols-2, .sctp-status-grid.cols-3, .sctp-status-grid.cols-4 { grid-template-columns: 1fr; }
  .sctp-arch-grid { grid-template-columns: 1fr; }
  .sctp-chart-source { max-width: 100%; text-align: left; }
  .sctp-gauge-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
"""

CONSOLE_CSS = f"<style>\n{css_variables()}\n{_CSS}\n</style>"
