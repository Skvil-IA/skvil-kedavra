"""Dynamic SVG badge endpoint — shields.io-style certification badge."""

import sqlite3

from fastapi import APIRouter, Depends, Path
from fastapi.responses import Response

from ..database import TTLCache, get_db

router = APIRouter(prefix="/badge", tags=["badge"])

HASH_PATTERN = r"^sha256:[a-f0-9]{64}$"

_badge_cache = TTLCache(ttl=60)

# shields.io font metrics for DejaVu Sans — approximate character width at 11px
_CHAR_WIDTH = 6.5
_PADDING = 9
_FONT = "DejaVu Sans,Verdana,Geneva,sans-serif"


def _text_width(text: str) -> float:
    return len(text) * _CHAR_WIDTH + _PADDING * 2


def _color_for_score(score: float) -> str:
    if score >= 80:
        return "#22c55e"
    if score >= 50:
        return "#eab308"
    return "#ef4444"


def _build_svg(segments: list[tuple[str, str]], height: int = 20) -> str:
    """Build a multi-segment shields.io-style SVG badge.

    Each segment is (text, background_color). GitHub-safe: only svg, rect, g, text elements.
    """
    x = 0
    rects = []
    texts = []
    for text, bg in segments:
        w = _text_width(text)
        rects.append(f'<rect x="{x:.0f}" y="0" width="{w:.0f}" height="{height}" fill="{bg}"/>')
        tx = x + w / 2
        # text-shadow via duplicate darker text underneath
        texts.append(
            f'<text x="{tx:.1f}" y="{height * 0.71:.0f}" fill="#010101" fill-opacity=".3"'
            f' font-family="{_FONT}" font-size="11" text-anchor="middle">{text}</text>'
        )
        texts.append(
            f'<text x="{tx:.1f}" y="{height * 0.71:.0f}" fill="#fff"'
            f' font-family="{_FONT}" font-size="11" text-anchor="middle">{text}</text>'
        )
        x += w

    total_w = x
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w:.0f}" height="{height}">'
        f'<g shape-rendering="crispEdges">{"".join(rects)}</g>'
        f"<g>{''.join(texts)}</g>"
        f"</svg>"
    )


def _grey_badge() -> str:
    return _build_svg([("skvil", "#555"), ("not certified", "#999")])


def _certified_badge(level: str, score: float) -> str:
    color = _color_for_score(score)
    return _build_svg(
        [
            ("\U0001f99e skvil certified", "#555"),
            (level, "#333"),
            (f"score {score:.1f}", color),
        ]
    )


@router.get(
    "/{composite_hash}.svg",
    response_class=Response,
    responses={200: {"content": {"image/svg+xml": {}}}},
)
def get_badge(
    composite_hash: str = Path(pattern=HASH_PATTERN),
    db: sqlite3.Connection = Depends(get_db),
):
    cached = _badge_cache.get(composite_hash)
    if cached is not None:
        return Response(
            content=cached,
            media_type="image/svg+xml",
            headers={"Cache-Control": "public, max-age=300, s-maxage=60"},
        )

    # Look up active certification
    row = db.execute(
        """SELECT c.level, s.reputation_score
           FROM certifications c
           JOIN skills s ON s.composite_hash = c.composite_hash
           WHERE c.composite_hash = ? AND c.status = 'active'
             AND (c.expires_at IS NULL OR c.expires_at >= strftime('%Y-%m-%d', 'now'))
           ORDER BY c.certified_at DESC LIMIT 1""",
        (composite_hash,),
    ).fetchone()

    svg = _certified_badge(row["level"], round(row["reputation_score"], 1)) if row else _grey_badge()

    _badge_cache.set(composite_hash, svg)
    return Response(
        content=svg,
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=300, s-maxage=60"},
    )
