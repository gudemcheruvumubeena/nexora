"""Single source of truth for Nexora product identity."""

APP_NAME = "AI Career Navigator"
TEAM_NAME = "Team Nexora"
TAGLINE = "Navigate your career with Nexora."
MIDNIGHT_BLUE = "#0B1220"
LIGHT_SLATE = "#F2F5FA"
SURFACE = "#FFFFFF"
SURFACE_ALT = "#E8EEF6"
ACCENT_BLUE = "#287DCC"
ACCENT_BLUE_LIGHT = "#65B2F2"
TEXT = "#1B2A41"
LOGO_TEXT = "#F3F4F6"
MUTED = "#63748A"
WARNING = "#C95342"
NEUTRAL = "#78879B"
EDGE = "#C6D0DD"
ACCENT_RGB = "40, 125, 204"
BACKGROUND_RGB = "242, 245, 250"
SURFACE_RGB = "255, 255, 255"
MUTED_RGB = "99, 116, 138"


def hex_to_rgb(color: str) -> tuple[float, float, float]:
    """Convert a six-digit hex color to normalized RGB components."""
    value = color.removeprefix("#")
    if len(value) != 6:
        raise ValueError("Brand colors must use six-digit hex notation.")
    return (
        int(value[0:2], 16) / 255,
        int(value[2:4], 16) / 255,
        int(value[4:6], 16) / 255,
    )


LOGO_SVG = f"""<svg xmlns="http://www.w3.org/2000/svg" width="210" height="48" viewBox="0 0 210 48" role="img" aria-label="NEXORA">
<rect width="210" height="48" rx="12" fill="{MIDNIGHT_BLUE}"/>
<path d="M17 34V14h4l12 13V14h4v20h-4L21 21v13z" fill="{ACCENT_BLUE}"/>
<text x="46" y="32" fill="{LOGO_TEXT}" font-family="Arial,sans-serif" font-size="22" font-weight="700" letter-spacing="2">NEXORA</text>
</svg>"""
LOGO_DATA_URI = "data:image/svg+xml;utf8," + LOGO_SVG.replace("\n", "")
