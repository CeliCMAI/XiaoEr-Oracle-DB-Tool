"""
Solid dark frosted-glass theme for XiaoEr Oracle Docker DB Tool.

Matches the dark glass reference: near-black warm backdrop, translucent
dark panes with thin light rims, light text and a violet primary accent.

Tkinter cannot blur or alpha-blend widgets, so every translucent token is
pre-composited over the page colour and used as an opaque pane colour. The look
matches the glass reference; the live backdrop blur and glow are not reproduced.
"""

# Page backdrop (the colour behind every pane): near-black, warm
PAGE = (14, 12, 18)            # #0e0c12

# Translucent tokens: (r, g, b, alpha)
_SIDE = (24, 20, 30, 0.82)      # sidebar
_PANEL = (38, 32, 46, 0.80)     # cards
_PANEL_2 = (255, 255, 255, 0.07)  # raised: secondary buttons, tabs
_FIELD = (8, 6, 12, 0.70)       # sunken: inputs, wells
_LINE = (255, 255, 255, 0.12)   # borders
_GLASS_BAR = (20, 17, 26, 0.88)  # header and footer bars
_GLASS = (34, 28, 42, 0.95)     # floating layers (dialogs)
_SHINE = (255, 255, 255, 0.10)  # top rim highlight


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

# ---- Text (light on dark glass) ------------------------------------------
TEXT = "#f4f1f7"
MUTED = "#a79fb3"
FAINT = "#6f6880"

# ---- Brand (violet primary, blue secondary) ------------------------------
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
LOG_INFO = "#d6d0dd"
LOG_DEBUG = FAINT

RADIUS_NOTE = "Tk draws square corners; the glass look comes from colour, rim and layering."
