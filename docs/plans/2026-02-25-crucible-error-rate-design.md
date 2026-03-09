# Design: Reduce Crucible Error Rate

**Date:** 2026-02-25
**Problem:** 69.6% of scans have `crucible_status = 'error'` because `skill_url` points to private/deleted/fabricated GitHub repos.

## Root Cause

The scan router forwards every scan with a non-null `skill_url` to Crucible. The Crucible client's `_probe_repo()` does a HEAD check and marks scans as `error` when the repo returns 404. Most `skill_url` values submitted by clients aren't valid public GitHub repos.

## Solution: Two-Layer Filtering

### Layer 1 — URL validation in scan router (sync)

New `_is_crucible_eligible(skill_url)` function filters obviously invalid URLs before setting `crucible_status = 'pending'`:
- Rejects URLs with `#` fragments (monorepo skill references)
- Rejects non-GitHub URLs or malformed GitHub URLs
- Rejects fabricated namespaces (`github.com/skills/*`, `github.com/plugins/*`)

If URL fails validation → `crucible_status = 'skipped'` at INSERT time (no background task).

### Layer 2 — Probe status fix in crucible client (async)

When `_probe_repo()` detects a 404 (private/deleted repo), change status from `'error'` to `'skipped'`. Log level changes from `warning` to `info`.

`'error'` is now reserved for real Crucible communication failures (HTTP errors from /submit, network timeouts).

## Files Changed

| File | Change |
|---|---|
| `backend/app/routers/scan.py` | Add `_is_crucible_eligible()`, update forwarding condition |
| `backend/app/clients/crucible.py` | Change 404 probe status from `'error'` to `'skipped'`, log level to info |
| `backend/tests/test_crucible_client.py` | Update expected status in probe-404 tests |
| `backend/tests/test_scan.py` | Add tests for `_is_crucible_eligible()` |

## Expected Impact

- Fabricated/fragment URLs (~5%) → blocked at router, zero network cost
- Private/deleted repos (~95%) → HEAD request still happens, but status = `'skipped'`
- Real `'error'` rate drops from 69.6% to ~0%
