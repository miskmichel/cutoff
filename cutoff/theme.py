"""Design tokens for the Sunrise look (design/solarpunk.html, plate G1). No colors or fonts elsewhere."""

# palette
CREAM = "#f6f1e4"          # sky / page
SUN = "#f2b544"
HALO = "#f6e3b5"
HILL_BACK = "#c9dabd"
HILL_MID = "#93b88c"
HILL_FRONT = "#3f6e57"
TURBINE_FAR = "#5c8a6c"
MOSS = "#2f5d50"           # primary buttons, near turbine
MOSS_HOVER = "#24493f"
OUTLINE_HOVER = "#ece4d2"  # fill behind an outlined button on hover
INK = "#1f3a30"            # text
MUTED = "#5f6f64"
FIELD = "#fffaf0"
FIELD_BORDER = "#d8d0bd"
ON_HILL = "#eef3e6"        # text on the dark front hill
TERRACOTTA = "#d7653f"     # warning chip, errors, dry-run tag
ON_TERRACOTTA = "#fff6ea"

# usage screen (design/usage.html, plate A)
CARD = "#fbf8f0"
LINE = "#e4dccb"
FAINT = "#9aa59c"
TRACK = "#ebe5d5"
NIGHT = "#f1ecdf"
PLANNED = "#93b88c"        # outline of the planned time behind a break
BLOCKED = "#e2dbca"        # blocked hours on the routine strip
HEAT = ("#ebe5d5", "#d9e5cf", "#b5cfa9", "#80aa86", "#4f7f62", "#2f5d50")  # day totals, level 0-5

# font families, first installed one wins
SERIF = ("Sitka Display", "Georgia")
SANS = ("Segoe UI Variable Text", "Segoe UI")
SANS_SEMIBOLD = ("Segoe UI Variable Text Semibold", "Segoe UI Semibold")

# full-screen sizes, in % of screen width (the mock's cqw units)
Q_SIZE = 4.4
TITLE_SIZE = 3.0
SUB_SIZE = 1.25
BUTTON_SIZE = 1.35
SMALL_SIZE = 1.05
MARK_SIZE = 1.0
MARGIN = 3.4               # top bar inset
TOP = 11.0                 # question top

# tray icon (plate C · Glyph): digits in the taskbar's own ink (GDI+ needs one exact family name)
TRAY_FONT = "Segoe UI"
TRAY_INK_DARK = "#ffffff"   # on a dark taskbar
TRAY_INK_LIGHT = "#1b1b1b"  # on a light taskbar

# "time's up" notice card, in px for a 1366-wide screen (scaled with screen width)
NOTICE_W = 480
NOTICE_H = 240
NOTICE_RADIUS = 24
