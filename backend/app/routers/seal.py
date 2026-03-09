"""Dynamic animated SVG seal endpoint — industrial certification seal.

Serves a self-contained SVG with CSS animations (no JS) that works
in GitHub READMEs via <img> tags.  Gear rings rotate, indicator blinks,
light sweeps — all pure CSS within the SVG.
"""

import colorsys
import math
import sqlite3
from xml.sax.saxutils import escape as _esc

from fastapi import APIRouter, Depends, Path
from fastapi.responses import Response

from ..database import TTLCache, get_db

router = APIRouter(prefix="/seal", tags=["seal"])

HASH_PATTERN = r"^sha256:[a-f0-9]{64}$"

_seal_cache = TTLCache(ttl=120)

# ── layout constants (340×340 viewBox) ──────────────────────────────
CX, CY = 170.0, 170.0

# ── colour palette (grey-seal defaults) ─────────────────────────────
# Certified seals derive colours from the hash via _hsl_palette().
# These constants are used only by _grey_seal() and as fallbacks.
BLUE = "#3b82f6"
BLUE_DIM = "#1e40af"
BLUE_BRIGHT = "#60a5fa"
BLUE_GLOW = "rgba(59,130,246,0.25)"
GREEN = "#22c55e"
GREEN_DIM = "#16a34a"
GREEN_BRIGHT = "#4ade80"
# Dark green-grey base — oxidised metal / cool patina
S300 = "#7fa394"
S400 = "#587a68"
S500 = "#3a5547"
S600 = "#263b30"
S700 = "#1b2a22"
S800 = "#121c17"
S900 = "#0c1210"


# ── geometry helpers ────────────────────────────────────────────────


def _teeth(n: int = 48, height: int = 10, palette: dict = None) -> str:
    p = palette or {}
    fill = f'fill="{p.get("base_500", S500)}"' if palette else 'fill="url(#tg)"'
    return "".join(
        f'<rect x="168" y="8" width="4" height="{height}" rx="1" {fill}'
        f' transform="rotate({360.0 / n * i:.2f} 170 170)"/>'
        for i in range(n)
    )


def _rivets(n: int = 8, radius: float = 4.0, palette: dict = None) -> str:
    r = 149.6
    p = palette or {}
    fill_inner = p.get("base_300", S300)
    fill_mid = p.get("base_500", S500)
    parts: list[str] = []
    for i in range(n):
        a = 2 * math.pi / n * i
        cx = CX + math.cos(a) * r
        cy = CY + math.sin(a) * r
        if palette:
            parts.append(
                f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius:.1f}"'
                f' fill="{fill_mid}"/>'
                f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius * 0.5:.1f}"'
                f' fill="{fill_inner}" opacity=".6"/>'
            )
        else:
            parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4" fill="url(#rg)"/>')
    return "".join(parts)


def _dots(n: int = 60, palette: dict = None) -> str:
    r = 128.0
    fill = (palette or {}).get("base_500", S500)
    parts: list[str] = []
    for i in range(n):
        a = 2 * math.pi / n * i
        parts.append(f'<circle cx="{CX + math.cos(a) * r:.1f}" cy="{CY + math.sin(a) * r:.1f}" r="1" fill="{fill}"/>')
    return "".join(parts)


def _serial(composite_hash: str) -> str:
    h = composite_hash[7:19].upper()
    return f"{h[:4]}-{h[4:8]}-{h[8:12]}"


def _hash_params(composite_hash: str) -> dict:
    """Extract visual parameters from SHA-256 hash bytes.

    Each byte segment controls a specific visual property,
    making every certified seal unique while keeping values
    within aesthetically safe ranges.
    """
    hex_str = composite_hash.replace("sha256:", "")
    raw = bytes.fromhex(hex_str) if len(hex_str) >= 64 else bytes(32)
    # SHA-256 gives 32 bytes (indices 0-31); double to cover indices up to 63
    b = raw + raw

    h1 = ((b[0] << 8) | b[1]) % 360
    h2 = (h1 + 30 + (b[2] % 60)) % 360

    sat = 40 + (b[3] % 30)

    return {
        "hue_primary": h1,
        "hue_secondary": h2,
        "saturation": sat,
        "tooth_count": 24 + (b[4] % 33),
        "tooth_height": 6 + (b[5] % 9),
        "rivet_count": 6 + (b[8] % 7),
        "rivet_radius": 3.0 + (b[9] / 255) * 3.0,
        "dot_count": 40 + (b[10] % 41),
        "speed_outer": 40 + round(b[32] * 0.4),
        "speed_teeth": 60 + round(b[33] * 0.3),
        "speed_fingerprint": 30 + round(b[34] * 0.3),
        "speed_sweep": round(4.0 + b[35] * 0.02, 1),
        "grad_angle": ((b[28] << 8) | b[29]) % 360,
        "glow_spread": 10 + (b[36] % 11),
        "glow_opacity": round(0.15 + (b[37] / 255) * 0.2, 2),
        "dash_on": 2 + (b[6] % 5),
        "dash_off": 3 + (b[7] % 6),
    }


def _hsl(h: int, s: int, light: int) -> str:
    """HSL color string for SVG."""
    return f"hsl({h},{s}%,{light}%)"


def _hsla(h: int, s: int, light: int, a: float) -> str:
    return f"hsla({h},{s}%,{light}%,{a})"


def _hsl_palette(hue1: int, hue2: int, sat: int) -> dict:
    """Generate a full color palette from primary/secondary hue and saturation."""
    # RGB floats for the accent color (used in SVG feColorMatrix filter)
    ar, ag, ab = colorsys.hls_to_rgb(hue2 / 360.0, 0.35, sat / 100.0)
    return {
        "primary": _hsl(hue1, sat, 55),
        "primary_dim": _hsl(hue1, sat, 35),
        "primary_bright": _hsl(hue1, min(sat + 10, 80), 65),
        "primary_glow": _hsla(hue1, sat, 55, 0.25),
        "accent": _hsl(hue2, sat, 55),
        "accent_dim": _hsl(hue2, sat, 35),
        "accent_bright": _hsl(hue2, min(sat + 10, 80), 65),
        "base_300": _hsl(hue1, 12, 55),
        "base_400": _hsl(hue1, 10, 40),
        "base_500": _hsl(hue1, 10, 28),
        "base_600": _hsl(hue1, 12, 19),
        "base_700": _hsl(hue1, 14, 13),
        "base_800": _hsl(hue1, 16, 9),
        "base_900": _hsl(hue1, 18, 6),
        "accent_r": round(ar, 3),
        "accent_g": round(ag, 3),
        "accent_b": round(ab, 3),
    }


def _hash_fingerprint(composite_hash: str, palette: dict = None) -> str:
    """Generate a unique visual ring from the hash bytes.

    Each hex pair controls a segment's arc length and opacity,
    creating a visual fingerprint unique to each skill.
    """
    hex_str = composite_hash.replace("sha256:", "")
    if len(hex_str) < 64:
        return ""
    p = palette or {}
    color = p.get("accent", GREEN)
    parts: list[str] = []
    r = 104.0
    segments = 32
    for i in range(segments):
        byte_val = int(hex_str[i * 2 : i * 2 + 2], 16)
        angle = 360.0 / segments * i
        length = 4 + (byte_val / 255) * 8
        opacity = 0.4 + (byte_val / 255) * 0.5
        a_rad = math.radians(angle)
        x = CX + math.cos(a_rad) * r
        y = CY + math.sin(a_rad) * r
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{length:.1f}" height="3"'
            f' rx="1.5" fill="{color}" opacity="{opacity:.2f}"'
            f' transform="rotate({angle:.1f} {x:.1f} {y:.1f})"/>'
        )
    return f'<g class="gi">{"".join(parts)}</g>'


# ── grey-seal CSS (certified seals generate inline CSS with hash-derived speeds)

_GREY_CSS_ANIMATIONS = """\
@keyframes gs{to{transform:rotate(360deg)}}
@keyframes gr{to{transform:rotate(-360deg)}}
@keyframes bk{0%,90%,100%{opacity:1}95%{opacity:.3}}
@keyframes wp{from{opacity:.3}to{opacity:.5}}
@keyframes ms{0%,100%{transform:rotate(0);opacity:.5}50%{transform:rotate(15deg);opacity:1}}"""

_GREY_CSS_CLASSES = """\
.go{animation:gs 60s linear infinite;transform-origin:170px 170px}
.gt{animation:gs 80s linear infinite;transform-origin:170px 170px}
.gi{animation:gr 45s linear infinite;transform-origin:170px 170px}
.mr{animation:gr 90s linear infinite;transform-origin:170px 170px}
.bl{animation:bk 3s ease-in-out infinite}
.gw{animation:wp 5s ease-in-out infinite alternate}
.sw{animation:ms 6s ease-in-out infinite;transform-origin:170px 170px}"""


def _defs_gradients(palette: dict = None) -> str:
    p = palette or {}
    s300 = p.get("base_300", S300)
    s500 = p.get("base_500", S500)
    s600 = p.get("base_600", S600)
    s700 = p.get("base_700", S700)
    s800 = p.get("base_800", S800)
    s900 = p.get("base_900", S900)
    accent = p.get("accent", GREEN)
    accent_dim = p.get("accent_dim", GREEN_DIM)
    accent_bright = p.get("accent_bright", GREEN_BRIGHT)
    primary_dim = p.get("primary_dim", BLUE_DIM)

    return (
        f'<radialGradient id="pg" cx="40%" cy="30%">'
        f'<stop offset="0%" stop-color="{s600}"/>'
        f'<stop offset="50%" stop-color="{s700}"/>'
        f'<stop offset="100%" stop-color="{s800}"/>'
        f"</radialGradient>"
        f'<radialGradient id="bg" cx="40%" cy="30%">'
        f'<stop offset="0%" stop-color="{s700}"/>'
        f'<stop offset="50%" stop-color="{s800}"/>'
        f'<stop offset="100%" stop-color="{s900}"/>'
        f"</radialGradient>"
        f'<linearGradient id="tg" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{s500}"/>'
        f'<stop offset="100%" stop-color="{s700}"/>'
        f"</linearGradient>"
        f'<radialGradient id="rg" cx="35%" cy="35%">'
        f'<stop offset="0%" stop-color="{s300}"/>'
        f'<stop offset="50%" stop-color="{s500}"/>'
        f'<stop offset="100%" stop-color="{s700}"/>'
        f"</radialGradient>"
        f'<radialGradient id="sg" cx="40%" cy="35%">'
        f'<stop offset="0%" stop-color="{accent_bright}"/>'
        f'<stop offset="40%" stop-color="{accent}"/>'
        f'<stop offset="100%" stop-color="{accent_dim}"/>'
        f"</radialGradient>"
        f'<linearGradient id="dg">'
        f'<stop offset="0%" stop-color="{s700}"/>'
        f'<stop offset="15%" stop-color="{s500}"/>'
        f'<stop offset="50%" stop-color="{primary_dim}"/>'
        f'<stop offset="85%" stop-color="{s500}"/>'
        f'<stop offset="100%" stop-color="{s700}"/>'
        f"</linearGradient>"
        f'<filter id="gl"><feGaussianBlur stdDeviation="15"/></filter>'
        f'<filter id="cg" x="-50%" y="-50%" width="200%" height="200%">'
        f'<feGaussianBlur in="SourceGraphic" stdDeviation="4" result="b"/>'
        f'<feColorMatrix in="b" type="matrix"'
        f' values="0 0 0 0 {p.get("accent_r", 0.133)} 0 0 0 0 {p.get("accent_g", 0.773)}'
        f' 0 0 0 0 {p.get("accent_b", 0.369)} 0 0 0 0.7 0" result="g"/>'
        f'<feMerge><feMergeNode in="g"/><feMergeNode in="SourceGraphic"/></feMerge>'
        f"</filter>"
        f'<path id="ep" d="M170,170 m-126,0 a126,126 0 1,1 252,0 a126,126 0 1,1 -252,0"/>'
        f'<path id="mp" d="M170,170 m-110,0 a110,110 0 1,1 220,0 a110,110 0 1,1 -220,0"/>'
    )


def _shell(teeth: str, rivets: str, dots: str, palette: dict = None, dash_on: int = 3, dash_off: int = 5) -> str:
    """Outer mechanical shell shared by certified and grey seals."""
    p = palette or {}
    s500 = p.get("base_500", S500)
    primary_dim = p.get("primary_dim", BLUE_DIM)
    return (
        f'<circle cx="170" cy="170" r="168" fill="url(#pg)" stroke="{s500}" stroke-width="2"/>'
        f'<circle cx="170" cy="170" r="163" fill="none" stroke="rgba(255,255,255,0.06)" stroke-width="1"/>'
        f'<g class="gt">{teeth}</g>'
        f"{rivets}"
        f'<g class="go">'
        f'<circle cx="170" cy="170" r="156" fill="none" stroke="{s500}" stroke-width="1.5"/>'
        f'<circle cx="170" cy="170" r="155" fill="none" stroke="{primary_dim}"'
        f' stroke-width="1.5" stroke-dasharray="{dash_on} {dash_off}" opacity=".15"/>'
        f"</g>"
    )


def _inner_body(palette: dict = None) -> str:
    p = palette or {}
    s500 = p.get("base_500", S500)
    primary_dim = p.get("primary_dim", BLUE_DIM)
    return (
        f'<circle cx="170" cy="170" r="126" fill="url(#bg)" stroke="{s500}" stroke-width="1.5"/>'
        f'<circle cx="170" cy="170" r="95" fill="none" stroke="rgba(255,255,255,0.015)" stroke-width=".5"/>'
        f'<circle cx="170" cy="170" r="75" fill="none" stroke="rgba(255,255,255,0.015)" stroke-width=".5"/>'
        f'<circle cx="170" cy="170" r="55" fill="none" stroke="rgba(255,255,255,0.01)" stroke-width=".5"/>'
        f'<circle cx="170" cy="170" r="126" fill="none" stroke="{primary_dim}"'
        f' stroke-width="30" stroke-dasharray="40 360" opacity=".04" class="sw"/>'
    )


def _shield_icon() -> str:
    """Blue double-border shield with checkmark."""
    sb = "#00aaff"  # shield blue
    return (
        f'<g transform="translate(141 78)">'
        f'<path d="M29 3 L53 14 L53 35 C53 48 41 57 29 61 C17 57 5 48 5 35'
        f' L5 14 Z" stroke="{sb}" stroke-width="1.5"'
        f' fill="rgba(0,170,255,0.08)"/>'
        f'<path d="M29 7 L49 17 L49 34 C49 45 39 53 29 57 C19 53 9 45 9 34'
        f' L9 17 Z" stroke="{sb}" stroke-width=".7" fill="none" opacity=".3"/>'
        f'<polyline points="20,32 27,39 39,25" stroke="{sb}"'
        f' stroke-width="2.2" fill="none" stroke-linecap="round"'
        f' stroke-linejoin="round"/>'
        f"</g>"
    )


# ── certified seal ──────────────────────────────────────────────────


def _certified_seal(level: str, serial: str, score: float, composite_hash: str = "") -> str:
    params = _hash_params(composite_hash)
    palette = _hsl_palette(params["hue_primary"], params["hue_secondary"], params["saturation"])

    teeth = _teeth(n=params["tooth_count"], height=params["tooth_height"], palette=palette)
    rivets_svg = _rivets(n=params["rivet_count"], radius=params["rivet_radius"], palette=palette)
    dots_svg = _dots(n=params["dot_count"], palette=palette)
    level_esc = _esc(level.upper())

    hash_hex = composite_hash.replace("sha256:", "") if composite_hash else ""
    hash_line1 = _esc(hash_hex[:32]) if hash_hex else ""
    hash_line2 = _esc(hash_hex[32:]) if hash_hex else ""

    ind = "#3aba5a" if score >= 80 else ("#d4a017" if score >= 50 else "#ef4444")
    level_color = palette["accent"] if level.upper() in ("V3", "GOLD") else palette["accent_bright"]

    # Dynamic CSS with hash-derived speeds
    css_anim = (
        "@keyframes gs{to{transform:rotate(360deg)}}"
        "@keyframes gr{to{transform:rotate(-360deg)}}"
        "@keyframes bk{0%,90%,100%{opacity:1}95%{opacity:.3}}"
        "@keyframes wp{from{opacity:.3}to{opacity:.5}}"
        "@keyframes ms{0%,100%{transform:rotate(0);opacity:.5}50%{transform:rotate(15deg);opacity:1}}"
    )
    css_cls = (
        f".go{{animation:gs {params['speed_outer']}s linear infinite;transform-origin:170px 170px}}"
        f".gt{{animation:gs {params['speed_teeth']}s linear infinite;transform-origin:170px 170px}}"
        f".gi{{animation:gr {params['speed_fingerprint']}s linear infinite;transform-origin:170px 170px}}"
        f".mr{{animation:gr 90s linear infinite;transform-origin:170px 170px}}"
        f".bl{{animation:bk 3s ease-in-out infinite}}"
        f".gw{{animation:wp 5s ease-in-out infinite alternate}}"
        f".sw{{animation:ms {params['speed_sweep']}s ease-in-out infinite;transform-origin:170px 170px}}"
    )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 340 340" width="340" height="340">'
        f"<style>{css_anim}\n{css_cls}</style>"
        f"<defs>{_defs_gradients(palette)}</defs>"
        # ambient glow — uses primary color
        f'<circle cx="170" cy="170" r="190" fill="{palette["primary_glow"]}"'
        f' filter="url(#gl)" class="gw"/>'
        # outer shell
        f"{_shell(teeth, rivets_svg, dots_svg, palette, dash_on=params['dash_on'], dash_off=params['dash_off'])}"
        # engraved text
        f"<text font-family=\"'Arial Narrow','Helvetica Neue',Arial,sans-serif\""
        f' font-weight="600" font-size="9.5" fill="{palette["primary_dim"]}" letter-spacing="4">'
        f'<textPath href="#ep">'
        f"SKVIL &#x25C6; {_esc(hash_hex[:24].upper())} &#x25C6; CERTIFIED &#x25C6; "
        f"</textPath></text>"
        # inner gear ring
        f'<g class="gi">'
        f'<circle cx="170" cy="170" r="144" fill="none" stroke="{palette["base_600"]}" stroke-width="1"/>'
        f"</g>"
        # microtext
        f'<g class="mr">'
        f'<text font-family="\'Courier New\',Consolas,monospace" font-size="5"'
        f' fill="{palette["base_400"]}" letter-spacing="2" opacity=".5">'
        f'<textPath href="#mp">'
        f"MFG:2026 &#x25AA; SPEC:ISO-42001 &#x25AA; LOT:{_esc(serial)}"
        f" &#x25AA; GRADE:A+ &#x25AA; CLASS-IV &#x25AA; UNIT:SKVIL-PRIME &#x25AA; "
        f"</textPath></text></g>"
        # dots
        f"{dots_svg}"
        # inner body
        f"{_inner_body(palette)}"
        # fingerprint ring — accent color, big segments
        f"{_hash_fingerprint(composite_hash, palette)}"
        # indicator light
        f'<circle cx="170" cy="68" r="3" fill="{ind}" class="bl"/>'
        f'<circle cx="170" cy="68" r="5" fill="none" stroke="{ind}"'
        f' stroke-width=".5" opacity=".3" class="bl"/>'
        # stamp marks
        f'<text font-family="\'Courier New\',monospace" font-size="5"'
        f' fill="{palette["base_500"]}" opacity=".4" x="89" y="82" transform="rotate(-25 89 82)">PAT.PEND</text>'
        f'<text font-family="\'Courier New\',monospace" font-size="5"'
        f' fill="{palette["base_500"]}" opacity=".4" x="240" y="82" transform="rotate(20 240 82)">REV.04</text>'
        f'<text font-family="\'Courier New\',monospace" font-size="5"'
        f' fill="{palette["base_500"]}" opacity=".4" x="82" y="258" transform="rotate(15 82 258)">CLASS-IV</text>'
        f'<text font-family="\'Courier New\',monospace" font-size="5"'
        f' fill="{palette["base_500"]}" opacity=".4" x="235" y="265"'
        f' transform="rotate(-10 235 265)">NM&#x25C6;2026</text>'
        # brand — uses accent (hash-derived)
        f'<text x="170" y="148" text-anchor="middle"'
        f' font-family="Impact,\'Arial Black\',sans-serif" font-size="26"'
        f' letter-spacing="7" fill="{palette["accent"]}">SKVIL</text>'
        # level
        f'<text x="170" y="170" text-anchor="middle"'
        f" font-family=\"Impact,'Arial Black',sans-serif\""
        f' font-size="16" letter-spacing="5" fill="{level_color}">'
        f"LEVEL {level_esc}</text>"
        # divider
        f'<rect x="130" y="178" width="80" height="1" fill="url(#dg)"/>'
        # score
        f'<text x="170" y="191" text-anchor="middle"'
        f" font-family=\"'Courier New',Consolas,monospace\""
        f' font-size="7" letter-spacing="1" fill="{ind}" opacity=".9">'
        f"SCORE {score:.1f}</text>"
        # hash text
        f'<text x="170" y="201" text-anchor="middle"'
        f" font-family=\"'Courier New',Consolas,monospace\""
        f' font-size="5" letter-spacing="0.5" fill="{palette["base_300"]}" opacity=".7">'
        f"sha256:</text>"
        f'<text x="170" y="209" text-anchor="middle"'
        f" font-family=\"'Courier New',Consolas,monospace\""
        f' font-size="5" letter-spacing="0.3" fill="{palette["base_400"]}" opacity=".6">'
        f"{hash_line1}</text>"
        f'<text x="170" y="217" text-anchor="middle"'
        f" font-family=\"'Courier New',Consolas,monospace\""
        f' font-size="5" letter-spacing="0.3" fill="{palette["base_400"]}" opacity=".6">'
        f"{hash_line2}</text>"
        # SKILL CERTIFIED
        f'<text x="170" y="234" text-anchor="middle"'
        f" font-family=\"'Arial Narrow','Helvetica Neue',Arial,sans-serif\""
        f' font-weight="700" font-size="10" letter-spacing="4" fill="{palette["accent"]}">'
        f"SKILL CERTIFIED</text>"
        # brass stamp — uses accent colors
        f'<g filter="url(#cg)">'
        f'<circle cx="258" cy="258" r="22" fill="none" stroke="{palette["accent"]}"'
        f' stroke-width="1" opacity=".3"/>'
        f'<circle cx="258" cy="258" r="20" fill="url(#sg)"'
        f' stroke="{palette["accent_dim"]}" stroke-width="2"/>'
        f'<circle cx="258" cy="258" r="18" fill="none"'
        f' stroke="rgba(255,255,255,0.15)" stroke-width=".5"/>'
        f'<ellipse cx="256" cy="254" rx="12" ry="8" fill="rgba(255,255,255,0.08)"/>'
        f'<polyline points="251,258 256,263 265,253" stroke="{palette["base_900"]}"'
        f' stroke-width="3" fill="none" stroke-linecap="round"'
        f' stroke-linejoin="round" opacity=".3" transform="translate(0.5,0.5)"/>'
        f'<polyline points="251,258 256,263 265,253" stroke="white"'
        f' stroke-width="2.5" fill="none" stroke-linecap="round"'
        f' stroke-linejoin="round"/>'
        f"</g>"
        f"</svg>"
    )


# ── grey seal (not certified) ──────────────────────────────────────


def _grey_seal() -> str:
    teeth = _teeth()
    rivets_svg = _rivets()
    dots_svg = _dots()

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 340 340" width="340" height="340">'
        f"<style>{_GREY_CSS_ANIMATIONS}\n{_GREY_CSS_CLASSES}</style>"
        f"<defs>{_defs_gradients()}</defs>"
        # shell (no glow)
        f"{_shell(teeth, rivets_svg, dots_svg)}"
        # engraved text — muted
        f"<text font-family=\"'Arial Narrow','Helvetica Neue',Arial,sans-serif\""
        f' font-weight="600" font-size="9.5" fill="{S500}" letter-spacing="4">'
        f'<textPath href="#ep">'
        f"SKVIL INDUSTRIES &#x25C6; SECURITY ANALYSIS PLATFORM &#x25C6; VERIFICATION PENDING &#x25C6; "
        f"</textPath></text>"
        # inner gear ring
        f'<g class="gi">'
        f'<circle cx="170" cy="170" r="144" fill="none" stroke="{S600}" stroke-width="1"/>'
        f"</g>"
        # microtext
        f'<g class="mr">'
        f'<text font-family="\'Courier New\',Consolas,monospace" font-size="5"'
        f' fill="{S500}" letter-spacing="2" opacity=".35">'
        f'<textPath href="#mp">'
        f"PENDING &#x25AA; SUBMIT FOR REVIEW &#x25AA; SKVIL.COM &#x25AA;"
        f" SECURITY &#x25AA; ANALYSIS &#x25AA; VERIFICATION &#x25AA; "
        f"</textPath></text></g>"
        # dots + body
        f"{dots_svg}"
        f"{_inner_body()}"
        # muted shield
        f'<g transform="translate(141 110)" opacity=".4">'
        f'<path d="M29 3L7 15v14c0 14.4 9.4 27.2 22 31 12.6-3.8 22-16.6 22-31V15z"'
        f' stroke="{S400}" stroke-width="1.5" fill="none"/>'
        f'<circle cx="29" cy="27" r="7" stroke="{S400}" stroke-width="1" fill="none"/>'
        f"</g>"
        # NOT CERTIFIED
        f'<text x="170" y="175" text-anchor="middle"'
        f' font-family="Impact,\'Arial Black\',sans-serif" font-size="18"'
        f' letter-spacing="3" fill="{S400}">NOT CERTIFIED</text>'
        f'<text x="170" y="192" text-anchor="middle"'
        f" font-family=\"'Arial Narrow','Helvetica Neue',Arial,sans-serif\""
        f' font-size="9" letter-spacing="3" fill="{S500}">'
        f"SUBMIT FOR REVIEW AT SKVIL.COM</text>"
        f"</svg>"
    )


# ── endpoint ────────────────────────────────────────────────────────


@router.get(
    "/{composite_hash}.svg",
    response_class=Response,
    responses={200: {"content": {"image/svg+xml": {}}}},
)
def get_seal(
    composite_hash: str = Path(pattern=HASH_PATTERN),
    db: sqlite3.Connection = Depends(get_db),
):
    cached = _seal_cache.get(composite_hash)
    if cached is not None:
        return Response(
            content=cached,
            media_type="image/svg+xml",
            headers={"Cache-Control": "public, max-age=300, s-maxage=60"},
        )

    row = db.execute(
        """SELECT c.level, s.reputation_score
           FROM certifications c
           JOIN skills s ON s.composite_hash = c.composite_hash
           WHERE c.composite_hash = ? AND c.status = 'active'
             AND (c.expires_at IS NULL OR c.expires_at >= strftime('%Y-%m-%d', 'now'))
           ORDER BY c.certified_at DESC LIMIT 1""",
        (composite_hash,),
    ).fetchone()

    if row:
        svg = _certified_seal(
            level=row["level"],
            serial=_serial(composite_hash),
            score=round(row["reputation_score"], 1),
            composite_hash=composite_hash,
        )
    else:
        svg = _grey_seal()

    _seal_cache.set(composite_hash, svg)
    return Response(
        content=svg,
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=300, s-maxage=60"},
    )
