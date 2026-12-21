"""Central design tokens for the SCTP SOC/NOC Operations Console (Option C).

Black + charcoal glass surfaces, restrained primary red, bright red alert,
amber processing/warning highlights and healthy green only for verified/healthy
states. Legacy colour keys (``cyan``/``teal``/``blue``/``violet``) are kept so
existing page component calls remain stable, but every value maps onto the
Option C palette.
"""

from __future__ import annotations

from typing import Final

FONT_STACK: Final = '"Inter", "Segoe UI", system-ui, -apple-system, sans-serif'
MONO_STACK: Final = '"JetBrains Mono", "Cascadia Code", Consolas, monospace'

COLORS: Final[dict[str, str]] = {
    "bg": "#0B0B0D",
    "bg_deep": "#050506",
    "surface": "#141417",
    "surface_2": "#1A1A1F",
    "surface_3": "#202027",
    "panel": "#202027",
    "panel_hi": "#27272F",
    "border": "#34343F",
    "border_bright": "rgba(240, 68, 56, 0.55)",
    "border_soft": "rgba(255, 255, 255, 0.075)",
    "text": "#F5F2EB",
    "text_soft": "#D2CEC4",
    "muted": "#8D8993",
    "cyan": "#F04438",
    "cyan_soft": "rgba(240, 68, 56, 0.14)",
    "teal": "#32C48D",
    "teal_soft": "rgba(50, 196, 141, 0.13)",
    "blue": "#8E96A8",
    "blue_soft": "rgba(142, 150, 168, 0.14)",
    "amber": "#F5A623",
    "amber_soft": "rgba(245, 166, 35, 0.13)",
    "red": "#FF3545",
    "red_soft": "rgba(255, 53, 69, 0.15)",
    "green": "#32C48D",
    "green_soft": "rgba(50, 196, 141, 0.13)",
    "violet": "#FF7A59",
    "violet_soft": "rgba(255, 122, 89, 0.13)",
    "shadow": "rgba(0, 0, 0, 0.62)",
    "glow": "rgba(240, 68, 56, 0.24)",
    "overlay": "rgba(255, 255, 255, 0.035)",
}

# Chart series palette stays inside the black / red / amber / healthy-green
# family with neutral steel and pale sand for extra separation.
CHART_COLORS: Final[list[str]] = [
    COLORS["cyan"],      # primary red
    COLORS["amber"],     # amber
    COLORS["teal"],      # healthy green
    COLORS["blue"],      # neutral steel
    COLORS["red"],       # bright red
    COLORS["violet"],    # warm coral
    "#C9B79C",           # pale sand
]

# Semantic accent lookup used by KPI / info components.
ACCENTS: Final[dict[str, str]] = {
    "cyan": COLORS["cyan"],
    "teal": COLORS["teal"],
    "blue": COLORS["blue"],
    "amber": COLORS["amber"],
    "violet": COLORS["violet"],
    "red": COLORS["red"],
    "green": COLORS["green"],
}

# Sidebar stays one native Streamlit radio widget (page keys/order preserved)
# while CSS renders these visual group labels between items 5/6 and 7/8.
NAV_GROUPS: Final[list[tuple[str, list[str]]]] = [
    (
        "OPERATIONS",
        [
            "Overview",
            "Traffic Analytics",
            "Streaming Analytics",
            "Data Products",
            "Quality & Performance",
        ],
    ),
    (
        "INTELLIGENCE",
        [
            "Mobility Graph Analytics",
            "Semantic Data Discovery",
        ],
    ),
    (
        "DEVELOPER",
        [
            "API Explorer",
        ],
    ),
]

NAV_GROUP_INDEX: Final[dict[str, int]] = {
    page: index
    for _, pages in NAV_GROUPS
    for index, page in enumerate(pages)
}


def css_variables() -> str:
    """Return the ``:root`` CSS variable block emitted by the layout engine."""
    declarations = "\n".join(
        f"  --sctp-{name.replace('_', '-')}: {value};" for name, value in COLORS.items()
    )
    return (
        ":root {\n"
        f"{declarations}\n"
        f"  --sctp-font: {FONT_STACK};\n"
        f"  --sctp-mono: {MONO_STACK};\n"
        "  --sctp-radius-sm: 6px;\n"
        "  --sctp-radius: 10px;\n"
        "  --sctp-radius-lg: 14px;\n"
        "  --sctp-sidebar-width: 286px;\n"
        "}"
    )
