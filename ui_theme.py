"""
Evidence Room theme, CSS injection, custom SVG crest, and safe HTML rendering
for the Blockchain-Based Tamper-Evident Log Integrity System.

Palette (preserved):
  - #191E29 : main background & sidebar
  - #132D46 : drawer/panel surfaces
  - #01C38D : primary accent & intact seal
  - #696E79 : muted archival ink & borders
  - #FFFFFF : primary light text
  - Semantic: WARNING #F5B841, ERROR #FF8A5C, CRITICAL/TAMPERED #FF5C5C

Typography:
  - Headings : Zilla Slab
  - Body     : IBM Plex Sans
  - Hashes   : IBM Plex Mono
"""

from __future__ import annotations

import html as html_lib
from typing import Optional

import streamlit as st

BG_MAIN = "#191E29"
BG_CARD = "#132D46"
ACCENT_GREEN = "#01C38D"
MUTED_GRAY = "#696E79"
TEXT_WHITE = "#FFFFFF"

COLOR_INFO = "#01C38D"
COLOR_WARNING = "#F5B841"
COLOR_ERROR = "#FF8A5C"
COLOR_CRITICAL = "#FF5C5C"


def render_html(html: str) -> None:
    """Strip leading whitespace from every line, drop blank lines, and render as HTML."""
    cleaned = " ".join(line.strip() for line in html.splitlines() if line.strip())
    st.markdown(cleaned, unsafe_allow_html=True)


def get_logo_svg(size: int = 40) -> str:
    """Return a custom SVG wax-seal & chain-link Evidence Room emblem in #01C38D."""
    svg = f"""
    <svg width="{size}" height="{size}" viewBox="0 0 64 64" fill="none"
         xmlns="http://www.w3.org/2000/svg" aria-label="Evidence Seal Emblem">
      <circle cx="32" cy="32" r="26" fill="rgba(1, 195, 141, 0.12)"
              stroke="#01C38D" stroke-width="2.4"/>
      <circle cx="32" cy="32" r="19" stroke="#01C38D" stroke-width="1.4"
              stroke-dasharray="4 3"/>
      <rect x="20" y="26" width="12" height="12" rx="5"
            stroke="#01C38D" stroke-width="2.3"/>
      <rect x="32" y="26" width="12" height="12" rx="5"
            stroke="#01C38D" stroke-width="2.3"/>
    </svg>
    """
    return " ".join(line.strip() for line in svg.splitlines() if line.strip())


def inject_theme() -> None:
    """Inject Zilla Slab / IBM Plex Sans / IBM Plex Mono fonts and dark Evidence Room CSS."""
    css = """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600&family=Zilla+Slab:wght@500;600;700&display=swap');

    :root, html, body {
        color-scheme: dark;
        background-color: #191E29;
        color: #FFFFFF;
    }

    html, body, [class*="css"], .stApp {
        font-family: 'IBM Plex Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
        font-weight: 400;
        color: #FFFFFF;
        background-color: #191E29;
    }

    h1, h2, h3, h4, h5, h6 {
        font-family: 'Zilla Slab', Georgia, serif !important;
        font-weight: 600 !important;
        color: #FFFFFF !important;
        letter-spacing: -0.01em;
    }

    code, pre, kbd, samp, .stCode, [data-testid="stCode"] * {
        font-family: 'IBM Plex Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace !important;
    }

    /* Hide default Streamlit chrome */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    .stDeployButton {display: none;}

    /* Main app & sidebar backgrounds (solid, no glassmorphism) */
    [data-testid="stAppViewContainer"] {
        background-color: #191E29;
    }
    [data-testid="stHeader"] {
        background-color: #191E29;
        border-bottom: 1px solid rgba(105, 110, 121, 0.22);
    }
    [data-testid="stSidebar"] {
        background-color: #191E29;
        border-right: 1px solid rgba(105, 110, 121, 0.25);
    }

    /* Zero border / outline on all component iframes */
    iframe,
    [data-testid="stIFrame"],
    [data-testid="stCustomComponentV1"],
    .stHtml {
        border: 0 !important;
        border-style: none !important;
        outline: none !important;
        box-shadow: none !important;
        background: transparent !important;
    }

    /* Sidebar radio navigation */
    [data-testid="stSidebar"] div[role="radiogroup"] > label {
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: 8px;
        padding: 0.48rem 0.78rem;
        margin-bottom: 0.25rem;
        transition: background-color 0.18s ease, border-color 0.18s ease;
    }
    [data-testid="stSidebar"] div[role="radiogroup"] > label:hover {
        background-color: #132D46;
        border-color: rgba(105, 110, 121, 0.35);
    }
    [data-testid="stSidebar"] div[role="radiogroup"] > label[data-checked="true"],
    [data-testid="stSidebar"] div[role="radiogroup"] > label:has(input:checked) {
        background-color: #132D46 !important;
        border: 1px solid #01C38D !important;
        color: #01C38D !important;
    }
    [data-testid="stSidebar"] div[role="radiogroup"] > label:has(input:checked) p {
        color: #01C38D !important;
        font-weight: 600 !important;
    }

    /* Evidence Room header block */
    .er-header {
        background: linear-gradient(135deg, #191E29 0%, #132D46 100%);
        border: 1px solid rgba(105, 110, 121, 0.35);
        border-left: 4px solid #01C38D;
        border-radius: 10px;
        padding: 1.25rem 1.5rem;
        margin-bottom: 1.15rem;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 1rem;
        flex-wrap: wrap;
    }
    .er-header-left {
        display: flex;
        align-items: center;
        gap: 0.95rem;
    }
    .er-title {
        font-family: 'Zilla Slab', Georgia, serif !important;
        font-size: 1.55rem;
        font-weight: 700;
        color: #FFFFFF;
        margin: 0;
        line-height: 1.2;
    }
    .er-subtitle {
        font-size: 0.92rem;
        color: #B7BEC8;
        margin: 0.3rem 0 0 0;
    }

    /* Archival drawer panels */
    .er-panel {
        background-color: #132D46;
        border: 1px solid rgba(105, 110, 121, 0.34);
        border-radius: 10px;
        padding: 1rem 1.2rem;
        margin-bottom: 0.9rem;
    }
    .er-panel-label {
        font-size: 0.76rem;
        color: #9AA1AE;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        margin-bottom: 0.3rem;
        font-weight: 600;
    }
    .er-panel-val {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 0.95rem;
        color: #FFFFFF;
        word-break: break-all;
    }

    /* Pill status badges */
    .pill-badge {
        display: inline-flex;
        align-items: center;
        gap: 0.38rem;
        padding: 0.25rem 0.72rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        letter-spacing: 0.02em;
        white-space: nowrap;
    }

    /* Buttons */
    .stButton > button,
    .stDownloadButton > button,
    .stFormSubmitButton > button {
        background-color: #01C38D !important;
        color: #191E29 !important;
        border: none !important;
        border-radius: 8px !important;
        font-family: 'IBM Plex Sans', sans-serif !important;
        font-weight: 600 !important;
        padding: 0.5rem 1.15rem !important;
        transition: background-color 0.18s ease, transform 0.18s ease !important;
    }
    .stButton > button:hover,
    .stDownloadButton > button:hover,
    .stFormSubmitButton > button:hover {
        background-color: #14D8A0 !important;
        transform: translateY(-1px);
    }
    .stButton > button:disabled {
        background-color: rgba(105, 110, 121, 0.35) !important;
        color: #696E79 !important;
    }

    /* Inputs, selects, textareas, expanders */
    [data-baseweb="input"] > div,
    [data-baseweb="textarea"] > div,
    [data-baseweb="select"] > div {
        background-color: #132D46 !important;
        border: 1px solid rgba(105, 110, 121, 0.4) !important;
        border-radius: 8px !important;
        color: #FFFFFF !important;
    }
    [data-testid="stExpander"] {
        background-color: #132D46 !important;
        border: 1px solid rgba(105, 110, 121, 0.32) !important;
        border-radius: 10px !important;
    }
    [data-testid="stDataFrame"] {
        background-color: #132D46;
        border: 1px solid rgba(105, 110, 121, 0.32);
        border-radius: 10px;
        padding: 0.35rem;
    }

    a { color: #01C38D !important; }
    .stSpinner > div { border-top-color: #01C38D !important; }
    .stCaption, [data-testid="stCaptionContainer"] { color: #9AA1AE !important; }

    /* Dark scrollbar */
    @supports not selector(::-webkit-scrollbar) {
        * {
            scrollbar-width: thin;
            scrollbar-color: #01C38D #132D46;
        }
    }
    ::-webkit-scrollbar {
        width: 8px;
        height: 8px;
    }
    ::-webkit-scrollbar-track {
        background: #191E29;
    }
    ::-webkit-scrollbar-thumb {
        background: #132D46;
        border-radius: 999px;
        border: 1px solid rgba(105, 110, 121, 0.4);
    }
    ::-webkit-scrollbar-thumb:hover {
        background: #01C38D;
    }

    @media (prefers-reduced-motion: reduce) {
        *, *::before, *::after {
            animation-duration: 0.01ms !important;
            animation-iteration-count: 1 !important;
            transition-duration: 0.01ms !important;
        }
    }
    </style>
    """
    render_html(css)


def status_badge(label: str, variant: str = "intact") -> str:
    """Return an HTML pill badge colored strictly by semantic rules."""
    palette = {
        "intact": ("#01C38D", "rgba(1, 195, 141, 0.16)", "rgba(1, 195, 141, 0.45)"),
        "success": ("#01C38D", "rgba(1, 195, 141, 0.16)", "rgba(1, 195, 141, 0.45)"),
        "connected": ("#01C38D", "rgba(1, 195, 141, 0.16)", "rgba(1, 195, 141, 0.45)"),
        "warning": ("#F5B841", "rgba(245, 184, 65, 0.16)", "rgba(245, 184, 65, 0.45)"),
        "pending": ("#F5B841", "rgba(245, 184, 65, 0.16)", "rgba(245, 184, 65, 0.45)"),
        "error": ("#FF8A5C", "rgba(255, 138, 92, 0.16)", "rgba(255, 138, 92, 0.45)"),
        "tampered": ("#FF5C5C", "rgba(255, 92, 92, 0.16)", "rgba(255, 92, 92, 0.45)"),
        "offline": ("#FF8A5C", "rgba(255, 138, 92, 0.16)", "rgba(255, 138, 92, 0.45)"),
        "muted": ("#9AA1AE", "rgba(105, 110, 121, 0.18)", "rgba(105, 110, 121, 0.4)"),
    }
    fg, bg, border = palette.get(variant.lower(), palette["muted"])
    safe_label = html_lib.escape(label)
    return (
        f'<span class="pill-badge" '
        f'style="color:{fg};background:{bg};border:1px solid {border};">'
        f'<span style="width:7px;height:7px;border-radius:50%;background:{fg};display:inline-block;"></span>'
        f"{safe_label}</span>"
    )


def level_badge(level: str) -> str:
    """Return a semantic pill badge for a log severity level."""
    lvl = level.strip().upper()
    mapping = {
        "INFO": "intact",
        "WARNING": "warning",
        "ERROR": "error",
        "CRITICAL": "tampered",
    }
    return status_badge(lvl, mapping.get(lvl, "muted"))


def render_hero(title: str, tagline: str, right_html: str = "") -> None:
    """Render an Evidence Room section header with custom SVG crest."""
    safe_title = html_lib.escape(title)
    safe_tagline = html_lib.escape(tagline)
    logo = get_logo_svg(44)
    render_html(
        f"""
        <div class="er-header">
            <div class="er-header-left">
                {logo}
                <div>
                    <div class="er-title">{safe_title}</div>
                    <div class="er-subtitle">{safe_tagline}</div>
                </div>
            </div>
            <div>{right_html}</div>
        </div>
        """
    )


def render_banner(title: str, message: str, variant: str = "intact") -> None:
    """Render a full-width rounded alert banner with semantic accent."""
    colors = {
        "intact": ("#01C38D", "rgba(1, 195, 141, 0.12)"),
        "warning": ("#F5B841", "rgba(245, 184, 65, 0.12)"),
        "error": ("#FF8A5C", "rgba(255, 138, 92, 0.12)"),
        "tampered": ("#FF5C5C", "rgba(255, 92, 92, 0.12)"),
    }
    fg, bg = colors.get(variant, colors["intact"])
    safe_title = html_lib.escape(title)
    safe_msg = html_lib.escape(message)
    render_html(
        f"""
        <div style="background:{bg};border:1px solid {fg};border-radius:10px;
                    padding:0.95rem 1.2rem;margin-bottom:1rem;">
            <div style="color:{fg};font-family:'Zilla Slab',Georgia,serif;font-weight:700;font-size:1.05rem;margin-bottom:0.2rem;">
                {safe_title}
            </div>
            <div style="color:#FFFFFF;font-size:0.9rem;line-height:1.45;">
                {safe_msg}
            </div>
        </div>
        """
    )


def render_panel(label: str, value: str, accent: str = TEXT_WHITE) -> None:
    """Render an archival drawer detail line."""
    safe_label = html_lib.escape(label)
    safe_value = html_lib.escape(value)
    render_html(
        f"""
        <div class="er-panel">
            <div class="er-panel-label">{safe_label}</div>
            <div class="er-panel-val" style="color:{accent};">{safe_value}</div>
        </div>
        """
    )


def shorten_hex(value: Optional[str], head: int = 10, tail: int = 8) -> str:
    """Shorten long hashes for table readability while keeping None safe."""
    if not value:
        return "—"
    s = str(value)
    if len(s) <= head + tail + 3:
        return s
    return f"{s[:head]}...{s[-tail:]}"
