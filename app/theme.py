"""
Liquid-glass theme for XiaoEr Oracle Docker DB Tool, in two modes: light and dark.

Each mode is a palette of translucent glass tokens (white or black at a low
alpha over a page colour) plus solid text, accent and status colours. Call
apply(mode) to switch; the module-level names (BG, CARD, TEXT, ...) then hold
the new values.

Tkinter cannot blur or alpha-blend widgets, so every translucent token is
pre-composited over the page colour and used as an opaque pane colour. The
look matches the liquid-glass reference; the live backdrop blur and refraction
are not reproduced.
"""

MODES = ("light", "dark")
DEFAULT_MODE = "light"

# Each mode: page colour (RGB), translucent glass tokens (r, g, b, alpha), and
# solid colours. Glass tokens are composited over the page when the palette is applied.
PALETTES = {
    "light": {
        "page": (196, 184, 174),              # warm taupe backdrop, like the reference
        "side": (255, 255, 255, 0.28),        # sidebar glass
        "panel": (255, 255, 255, 0.42),       # cards
        "panel2": (255, 255, 255, 0.24),      # raised: secondary buttons, tabs
        "field": (255, 255, 255, 0.55),       # sunken: inputs, wells
        "line": (255, 255, 255, 0.70),        # borders and rims
        "bar": (255, 255, 255, 0.34),         # header and footer
        "glass": (250, 248, 246, 0.92),       # floating layers (dialogs)
        "shine": (255, 255, 255, 0.85),       # top rim highlight
        "badge": "#ffffff",                   # solid icon circles
        "text": "#1c1714",
        "muted": "#5e554e",
        "faint": "#8a8078",
        "accent": "#0a6cdb",
        "accent_hover": "#0858b5",
        "accent_text": "#0a6cdb",
        "accent_soft": "#d6e6fb",
        "secondary": "#5856d6",
        "secondary_text": "#5856d6",
        "success": "#34c759",
        "success_text": "#18803a",
        "success_soft": "#d8f3e0",
        "warning": "#ff9500",
        "warning_text": "#b45309",
        "error": "#ff3b30",
        "error_text": "#b42318",
        "error_soft": "#fbdcd9",
        "log_info": "#2a2420",
    },
    "dark": {
        "page": (14, 16, 26),                 # deep blue-black backdrop
        "side": (255, 255, 255, 0.05),
        "panel": (255, 255, 255, 0.09),
        "panel2": (255, 255, 255, 0.10),
        "field": (0, 0, 0, 0.35),
        "line": (255, 255, 255, 0.22),
        "bar": (255, 255, 255, 0.06),
        "glass": (30, 33, 46, 0.95),
        "shine": (255, 255, 255, 0.35),
        "badge": "#262c3d",
        "text": "#f2f4f8",
        "muted": "#a3abbd",
        "faint": "#6e7689",
        "accent": "#0a84ff",
        "accent_hover": "#3b9bff",
        "accent_text": "#64b5ff",
        "accent_soft": "#15304f",
        "secondary": "#5e5ce6",
        "secondary_text": "#a5a3ff",
        "success": "#30d158",
        "success_text": "#4ee07a",
        "success_soft": "#15331f",
        "warning": "#ff9f0a",
        "warning_text": "#ffb340",
        "error": "#ff453a",
        "error_text": "#ff7a72",
        "error_soft": "#3d1b1b",
        "log_info": "#dfe4ee",
    },
}

# Current mode and the names the rest of the app reads
MODE = DEFAULT_MODE


def blend(rgba, under):
    """Composite a translucent colour over an opaque one. Returns an RGB tuple."""
    r, g, b, a = rgba
    return tuple(round(c * a + u * (1 - a)) for c, u in zip((r, g, b), under))


def hex_of(rgb) -> str:
    return "#%02x%02x%02x" % tuple(int(max(0, min(255, c))) for c in rgb)


def apply(mode: str) -> str:
    """Switch the module-level colour names to a mode. Unknown modes fall back to the default."""
    global MODE, BG, CARD, CARD_EDGE, BAR, SIDE, RAISED, FIELD_BG, WELL, FLOAT, EDGE, RIM, TABLE_HEAD
    global BADGE, TEXT, MUTED, FAINT, ACCENT, ACCENT_HOVER, ACCENT_TEXT, ACCENT_SOFT, SECONDARY, SECONDARY_TEXT
    global SUCCESS, SUCCESS_TEXT, SUCCESS_SOFT, WARNING, WARNING_TEXT, ERROR, ERROR_TEXT, ERROR_SOFT
    global LOG_INFO, LOG_DEBUG, RADIUS_NOTE

    if mode not in PALETTES:
        mode = DEFAULT_MODE
    p = PALETTES[mode]
    page = p["page"]
    card_rgb = blend(p["panel"], page)

    MODE = mode
    # ---- Pane colours (opaque, pre-composited) ----
    BG = hex_of(page)                                   # page
    CARD = hex_of(card_rgb)                             # cards
    CARD_EDGE = hex_of(blend(p["line"], card_rgb))      # card rim
    BAR = hex_of(blend(p["bar"], page))                 # header and footer
    SIDE = hex_of(blend(p["side"], page))
    RAISED = hex_of(blend(p["panel2"], card_rgb))       # secondary buttons, tab rest
    FIELD_BG = hex_of(blend(p["field"], card_rgb))      # inputs
    WELL = hex_of(blend(p["field"], page))              # log console and other wells
    FLOAT = hex_of(blend(p["glass"], page))             # dialogs
    EDGE = hex_of(blend(p["line"], page))
    RIM = hex_of(blend(p["shine"], card_rgb))           # top highlight tone
    TABLE_HEAD = hex_of(blend(p["panel2"], card_rgb))
    BADGE = p["badge"]                                  # solid icon circles

    # ---- Text ----
    TEXT = p["text"]
    MUTED = p["muted"]
    FAINT = p["faint"]

    # ---- Brand ----
    ACCENT = p["accent"]
    ACCENT_HOVER = p["accent_hover"]
    ACCENT_TEXT = p["accent_text"]
    ACCENT_SOFT = p["accent_soft"]
    SECONDARY = p["secondary"]
    SECONDARY_TEXT = p["secondary_text"]

    # ---- States ----
    SUCCESS = p["success"]
    SUCCESS_TEXT = p["success_text"]
    SUCCESS_SOFT = p["success_soft"]
    WARNING = p["warning"]
    WARNING_TEXT = p["warning_text"]
    ERROR = p["error"]
    ERROR_TEXT = p["error_text"]
    ERROR_SOFT = p["error_soft"]

    # ---- Log console ----
    LOG_INFO = p["log_info"]
    LOG_DEBUG = FAINT

    RADIUS_NOTE = "Tk draws square corners; the glass look comes from colour, rim and layering."
    return mode


apply(DEFAULT_MODE)
