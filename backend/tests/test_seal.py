"""Tests for GET /seal/{hash}.svg — animated industrial certification seal."""

from .conftest import ADMIN_SECRET, HASH_CLEAN, _backdate_key, make_scan_payload


def _certify(client, db, composite_hash, level="V1"):
    """Helper: scan a skill then certify it."""
    resp = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
    key = resp.json()["api_key"]
    _backdate_key(db, key[:12])
    client.post("/scan", json=make_scan_payload(composite_hash), headers={"X-API-Key": key})
    client.post(
        "/admin/certify",
        json={"composite_hash": composite_hash, "level": level},
        headers={"X-Admin-Secret": ADMIN_SECRET},
    )


def test_seal_unknown_hash(client):
    """Unknown hash returns grey 'NOT CERTIFIED' seal."""
    unknown = "sha256:" + "0" * 64
    resp = client.get(f"/seal/{unknown}.svg")
    assert resp.status_code == 200
    assert "NOT CERTIFIED" in resp.text


def test_seal_certified_skill(client, db):
    """Certified skill returns full industrial seal with level, hash, and score."""
    _certify(client, db, HASH_CLEAN, "V1")
    resp = client.get(f"/seal/{HASH_CLEAN}.svg")
    assert resp.status_code == 200
    assert "SKVIL" in resp.text
    assert "SKILL CERTIFIED" in resp.text
    assert "LEVEL V1" in resp.text
    # SHA256 hash should be present (split into two 32-char lines)
    hex_part = HASH_CLEAN.replace("sha256:", "")
    assert hex_part[:32] in resp.text
    assert hex_part[32:] in resp.text


def test_seal_no_cert(client, api_key):
    """Skill exists but has no certification — grey seal."""
    client.post("/scan", json=make_scan_payload(HASH_CLEAN), headers={"X-API-Key": api_key})
    resp = client.get(f"/seal/{HASH_CLEAN}.svg")
    assert resp.status_code == 200
    assert "NOT CERTIFIED" in resp.text


def test_seal_revoked_cert(client, db):
    """Revoked certification treated as not certified."""
    _certify(client, db, HASH_CLEAN)
    client.delete(f"/admin/certify/{HASH_CLEAN}", headers={"X-Admin-Secret": ADMIN_SECRET})
    resp = client.get(f"/seal/{HASH_CLEAN}.svg")
    assert resp.status_code == 200
    assert "NOT CERTIFIED" in resp.text


def test_seal_content_type(client):
    """Response Content-Type is image/svg+xml."""
    unknown = "sha256:" + "a" * 64
    resp = client.get(f"/seal/{unknown}.svg")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/svg+xml"


def test_seal_cache_control(client):
    """Cache-Control header is present."""
    unknown = "sha256:" + "b" * 64
    resp = client.get(f"/seal/{unknown}.svg")
    assert resp.status_code == 200
    assert "max-age=300" in resp.headers["cache-control"]
    assert "s-maxage=60" in resp.headers["cache-control"]


def test_seal_has_css_animations(client):
    """SVG contains CSS @keyframes for gear rotation (works in <img> tags)."""
    unknown = "sha256:" + "c" * 64
    resp = client.get(f"/seal/{unknown}.svg")
    assert "@keyframes" in resp.text
    assert "animation:" in resp.text


def test_seal_has_gear_elements(client, db):
    """Certified seal has gear teeth, rivets, and dot ring."""
    _certify(client, db, HASH_CLEAN, "V2")
    resp = client.get(f"/seal/{HASH_CLEAN}.svg")
    # 48 gear teeth = 48 rects with rotation
    assert 'class="gt"' in resp.text
    # Rivets (procedural palette fills)
    assert "r=" in resp.text
    # Engraved circular text with hash fragment
    assert "SKVIL" in resp.text
    assert "CERTIFIED" in resp.text


def test_seal_invalid_hash(client):
    """Invalid hash format returns 422."""
    resp = client.get("/seal/not-a-hash.svg")
    assert resp.status_code == 422


def test_seal_serial_from_hash(client, db):
    """Serial number is derived from the composite hash."""
    _certify(client, db, HASH_CLEAN)
    resp = client.get(f"/seal/{HASH_CLEAN}.svg")
    # Serial should be formatted hex from the hash
    hex_part = HASH_CLEAN[7:19].upper()
    expected = f"{hex_part[:4]}-{hex_part[4:8]}-{hex_part[8:12]}"
    assert expected in resp.text


def test_hash_params_deterministic():
    """Same hash always produces identical params."""
    from app.routers.seal import _hash_params

    h = "sha256:" + "ab" * 32
    assert _hash_params(h) == _hash_params(h)


def test_hash_params_different_hashes():
    """Different hashes produce different params."""
    from app.routers.seal import _hash_params

    p1 = _hash_params("sha256:" + "ab" * 32)
    p2 = _hash_params("sha256:" + "cd" * 32)
    assert p1["hue_primary"] != p2["hue_primary"]


def test_hash_params_ranges():
    """All params fall within their valid ranges."""
    from app.routers.seal import _hash_params

    for seed in ["00", "55", "aa", "ff"]:
        p = _hash_params("sha256:" + seed * 32)
        assert 0 <= p["hue_primary"] < 360
        assert 0 <= p["hue_secondary"] < 360
        assert 40 <= p["saturation"] <= 69
        assert 24 <= p["tooth_count"] <= 56
        assert 6 <= p["tooth_height"] <= 14
        assert 6 <= p["rivet_count"] <= 12
        assert 3.0 <= p["rivet_radius"] <= 6.0
        assert 40 <= p["dot_count"] <= 80
        assert 40 <= p["speed_outer"] <= 142
        assert 60 <= p["speed_teeth"] <= 137
        assert 30 <= p["speed_fingerprint"] <= 107
        assert 4.0 <= p["speed_sweep"] <= 9.1


def test_hsl_palette_returns_all_keys():
    """Palette dict has all required color keys."""
    from app.routers.seal import _hsl_palette

    p = _hsl_palette(200, 270, 50)
    for key in [
        "primary",
        "primary_dim",
        "primary_bright",
        "primary_glow",
        "accent",
        "accent_dim",
        "accent_bright",
        "base_300",
        "base_400",
        "base_500",
        "base_600",
        "base_700",
        "base_800",
        "base_900",
    ]:
        assert key in p, f"Missing key: {key}"


def test_hsl_palette_hue_affects_base_tones():
    """Base tones shift toward primary hue."""
    from app.routers.seal import _hsl_palette

    red = _hsl_palette(0, 60, 50)
    blue = _hsl_palette(240, 300, 50)
    assert red["base_500"] != blue["base_500"]


def test_seal_different_hashes_produce_different_svg(client, db):
    """Two different certified skills produce visually distinct SVGs."""
    from .conftest import ADMIN_SECRET, HASH_CLEAN, HASH_OTHER, _backdate_key, make_scan_payload

    for h in [HASH_CLEAN, HASH_OTHER]:
        resp = client.post("/keys", headers={"X-Admin-Secret": ADMIN_SECRET})
        key = resp.json()["api_key"]
        _backdate_key(db, key[:12])
        client.post("/scan", json=make_scan_payload(h), headers={"X-API-Key": key})
        client.post(
            "/admin/certify",
            json={"composite_hash": h, "level": "V1"},
            headers={"X-Admin-Secret": ADMIN_SECRET},
        )

    svg1 = client.get(f"/seal/{HASH_CLEAN}.svg").text
    svg2 = client.get(f"/seal/{HASH_OTHER}.svg").text

    assert svg1 != svg2
    assert "hsl(" in svg1
    assert "hsl(" in svg2
    import re

    hsl1 = re.findall(r"hsl\(\d+", svg1)
    hsl2 = re.findall(r"hsl\(\d+", svg2)
    assert hsl1[0] != hsl2[0], "Primary hue should differ between hashes"
