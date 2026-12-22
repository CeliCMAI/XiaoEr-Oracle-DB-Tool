"""
Solid frosted-glass theme for XiaoEr Oracle Docker DB Tool (light).

Matches the frosted-glass reference: warm taupe backdrop, cream frosted panes
that are 60-90% opaque, dark text, and thin white rims.

Tkinter cannot blur or alpha-blend widgets, so every translucent token is
pre-composited over the page colour and used as an opaque pane colour. The look
matches the glass reference; the live backdrop blur is not reproduced.
"""

# Page backdrop (the colour behind every pane): warm taupe
PAGE = (196, 180, 164)         # #c4b4a4

# Translucent tokens: (r, g, b, alpha)
_SIDE = (246, 240, 234, 0.72)   # sidebar: frosted cream
_PANEL = (250, 247, 243, 0.80)  # cards
_PANEL_2 = (60, 45, 35, 0.09)   # raised: secondary buttons, tabs
_FIELD = (255, 255, 255, 0.62)  # sunken: inputs, wells
_LINE = (60, 45, 35, 0.20)      # borders
_GLASS_BAR = (248, 244, 239, 0.80)  # header and footer bars
_GLASS = (252, 250, 247, 0.94)  # floating layers (dialogs)
_SHINE = (255, 255, 255, 0.90)  # top rim highlight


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

# ---- Text (dark on frosted cream) ----------------------------------------
TEXT = "#2a221d"
MUTED = "#5c4e44"
FAINT = "#8a7a6e"

# ---- Brand (purple primary, blue secondary) ------------------------------
ACCENT = "#7c3aed"
ACCENT_HOVER = "#6d28d9"
ACCENT_TEXT = "#6d28d9"
ACCENT_SOFT = "#ddd3fb"
SECONDARY = "#2563eb"
SECONDARY_TEXT = "#1d4ed8"

# ---- States: fill for bars and buttons, text for words, soft for backgrounds
SUCCESS = "#16a34a"
SUCCESS_TEXT = "#15803d"
SUCCESS_SOFT = "#dcf5e6"
WARNING = "#d97706"
WARNING_TEXT = "#b45309"
ERROR = "#dc2626"
ERROR_TEXT = "#b91c1c"
ERROR_SOFT = "#fbe3e3"

# ---- Log console colours (on WELL) ------------------------------------
LOG_INFO = "#3b3029"
LOG_DEBUG = FAINT

RADIUS_NOTE = "Tk draws square corners; the glass look comes from colour, rim and layering."
