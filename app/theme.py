"""
Solid glass theme for XiaoEr Oracle Docker DB Tool.

Token values are taken from the XiaoEr design system (tokens.css, dark theme):
see-through panes over one still backdrop, 66-90% opaque so text stays readable.

Tkinter cannot blur or alpha-blend widgets, so every translucent token is
pre-composited over the page colour and used as an opaque pane colour. The look
matches the design system; the live backdrop blur is not reproduced.
"""

# Page backdrop (the colour behind every pane)
PAGE = (11, 15, 25)            # #0b0f19

# Translucent tokens: (r, g, b, alpha)
_SIDE = (17, 24, 39, 0.62)
_PANEL = (34, 46, 68, 0.66)     # cards
_PANEL_2 = (148, 163, 184, 0.17)  # raised: secondary buttons, tabs
_FIELD = (8, 12, 24, 0.58)      # sunken: inputs, wells
_LINE = (168, 184, 210, 0.24)   # borders
_GLASS_BAR = (15, 21, 36, 0.74)  # header and footer bars
_GLASS = (26, 36, 56, 0.88)     # floating layers (dialogs)
_SHINE = (255, 255, 255, 0.09)  # top rim highlight


def blend(rgba, under=PAGE):
    """Composite a translucent colour over an opaque one. Returns an RGB tuple."""
    r, g, b, a = rgba
    return tuple(round(c * a + u * (1 - a)) for c, u in zip((r, g, b), under))


def hex_of(rgb) -> str:
    return "#%02x%02x%02x" % tuple(int(max(0, min(255, c))) for c in rgb)


_page = PAGE
_card_rgb = blend(_PANEL, _page)

# ---- Pane colours (opaque, pre-composited) --------------------------------
BG = hex_of(_page)                              # page
CARD = hex_of(_card_rgb)                        # cards
CARD_EDGE = hex_of(blend(_LINE, _card_rgb))     # card border (rim)
BAR = hex_of(blend(_GLASS_BAR, _page))          # header and footer
SIDE = hex_of(blend(_SIDE, _page))
RAISED = hex_of(blend(_PANEL_2, _card_rgb))     # secondary buttons, tab rest
FIELD_BG = hex_of(blend(_FIELD, _card_rgb))     # inputs
WELL = hex_of(blend(_FIELD, _page))             # log console and other wells
FLOAT = hex_of(blend(_GLASS, _page))            # dialogs
EDGE = hex_of(blend(_LINE, _page))
RIM = hex_of(blend(_SHINE, _card_rgb))          # top highlight tone
TABLE_HEAD = hex_of(blend(_PANEL_2, _card_rgb))

# ---- Text --------------------------------------------------------------
TEXT = "#f8fafc"
MUTED = "#a6b4c8"
FAINT = "#64748b"

# ---- Brand (purple primary, blue secondary) ------------------------------
ACCENT = "#7c3aed"
ACCENT_HOVER = "#6d28d9"
ACCENT_TEXT = "#c4b5fd"
ACCENT_SOFT = "#2e2459"
SECONDARY = "#2563eb"
SECONDARY_TEXT = "#93c5fd"

# ---- States: fill for bars and buttons, text for words, soft for backgrounds
SUCCESS = "#16a34a"
SUCCESS_TEXT = "#4ade80"
SUCCESS_SOFT = "#14352a"
WARNING = "#d97706"
WARNING_TEXT = "#fbbf24"
ERROR = "#dc2626"
ERROR_TEXT = "#fca5a5"
ERROR_SOFT = "#42202a"

# ---- Log console colours (on WELL) ------------------------------------
LOG_INFO = "#cbd5e1"
LOG_DEBUG = FAINT

RADIUS_NOTE = "Tk draws square corners; the glass look comes from colour, rim and layering."
