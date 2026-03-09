"""Discord webhook notifier — fire-and-forget activity notifications.

All public functions are intended to run as FastAPI BackgroundTasks.
Errors are logged but never propagated — notifications are best-effort.
Skips silently when DISCORD_WEBHOOK is not configured.
"""

import json
import logging
import urllib.request
from typing import Optional

from .. import config

logger = logging.getLogger("skvil.discord")

_COLOR_GREEN = 0x22C55E
_COLOR_YELLOW = 0xEAB308
_COLOR_RED = 0xEF4444
_COLOR_BLUE = 0x3B82F6
_COLOR_ORANGE = 0xF97316


def _post(payload: dict) -> None:
    if not config.DISCORD_WEBHOOK:
        return
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        config.DISCORD_WEBHOOK,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5):  # noqa: S310
            pass
    except Exception as e:
        logger.warning("discord webhook failed: %s", e)


def notify_new_key(key_prefix: str, tier: str, ip: str) -> None:
    _post(
        {
            "embeds": [
                {
                    "title": "Nova API Key",
                    "color": _COLOR_BLUE,
                    "fields": [
                        {"name": "Prefix", "value": f"`{key_prefix}`", "inline": True},
                        {"name": "Tier", "value": tier, "inline": True},
                        {"name": "IP", "value": ip, "inline": True},
                    ],
                }
            ]
        }
    )


def notify_new_scan(
    scan_id: int,
    skill_name: str,
    composite_hash: str,
    score: int,
    risk_level: str,
    skill_url: Optional[str] = None,
) -> None:
    color = _COLOR_GREEN if risk_level == "safe" else _COLOR_YELLOW if risk_level == "caution" else _COLOR_RED
    hash_short = composite_hash[7:15] if composite_hash.startswith("sha256:") else composite_hash[:8]
    fields = [
        {"name": "Skill", "value": skill_name, "inline": True},
        {"name": "Score", "value": str(score), "inline": True},
        {"name": "Risk", "value": risk_level, "inline": True},
        {"name": "Hash", "value": f"`{hash_short}...`", "inline": True},
        {"name": "Scan ID", "value": str(scan_id), "inline": True},
    ]
    if skill_url:
        fields.append({"name": "URL", "value": skill_url, "inline": False})
    _post({"embeds": [{"title": "Novo Scan", "color": color, "fields": fields}]})


def notify_new_report(report_id: int, composite_hash: str, reason: str) -> None:
    hash_short = composite_hash[7:15] if composite_hash.startswith("sha256:") else composite_hash[:8]
    _post(
        {
            "embeds": [
                {
                    "title": "Novo Report",
                    "color": _COLOR_ORANGE,
                    "fields": [
                        {"name": "Report ID", "value": str(report_id), "inline": True},
                        {"name": "Hash", "value": f"`{hash_short}...`", "inline": True},
                        {"name": "Reason", "value": reason[:200], "inline": False},
                    ],
                }
            ]
        }
    )


def notify_crucible_result(scan_id: int, verdict: str, score: float, certified: bool) -> None:
    color = _COLOR_GREEN if verdict == "clean" else _COLOR_RED
    _post(
        {
            "embeds": [
                {
                    "title": "Crucible Callback",
                    "color": color,
                    "fields": [
                        {"name": "Scan ID", "value": str(scan_id), "inline": True},
                        {"name": "Verdict", "value": verdict, "inline": True},
                        {"name": "Score", "value": f"{score:.1f}", "inline": True},
                        {"name": "Certified", "value": "yes" if certified else "no", "inline": True},
                    ],
                }
            ]
        }
    )
