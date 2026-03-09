"""Community report endpoint — submit reports for suspicious skills."""

import sqlite3

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status

from ..clients import discord
from ..database import get_db
from ..middleware.auth import get_api_key
from ..models import ReportResponse, ReportSubmission

router = APIRouter(prefix="/report", tags=["report"])

DAILY_REPORT_LIMIT = 999999  # TEMPORARILY DISABLED for external testing


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ReportResponse)
def submit_report(
    body: ReportSubmission,
    background_tasks: BackgroundTasks,
    api_key: dict = Depends(get_api_key),
    db: sqlite3.Connection = Depends(get_db),
):
    try:
        # Use BEGIN IMMEDIATE to hold write lock for the count-then-insert sequence,
        # preventing a TOCTOU race where two concurrent requests both pass the limit check
        # before either has inserted, allowing more than DAILY_REPORT_LIMIT reports/day.
        db.execute("BEGIN IMMEDIATE")

        # 1. Check daily report limit for this key
        count_row = db.execute(
            """SELECT COUNT(*) as cnt FROM reports
               WHERE api_key_id = ? AND date(created_at) = date('now')""",
            (api_key["id"],),
        ).fetchone()
        if count_row["cnt"] >= DAILY_REPORT_LIMIT:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Report limit exceeded ({DAILY_REPORT_LIMIT}/day)",
            )

        # 2. Look up skill by composite_hash
        skill = db.execute(
            "SELECT id FROM skills WHERE composite_hash = ?",
            (body.composite_hash,),
        ).fetchone()
        if not skill:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Unknown skill hash — scan the skill first before reporting",
            )

        # 3. Deduplication — TEMPORARILY DISABLED for external testing.
        # dup_row = db.execute(
        #     """SELECT 1 FROM reports
        #        WHERE api_key_id = ? AND skill_id = ? AND date(created_at) = date('now')
        #        LIMIT 1""",
        #     (api_key["id"], skill["id"]),
        # ).fetchone()
        # if dup_row:
        #     db.rollback()
        #     raise HTTPException(
        #         status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        #         detail="Already reported this skill today",
        #     )

        # 4. Insert report
        cursor = db.execute(
            """INSERT INTO reports (skill_id, api_key_id, reason, details)
               VALUES (?, ?, ?, ?)""",
            (skill["id"], api_key["id"], body.reason, body.details),
        )
        report_id = cursor.lastrowid

        db.commit()

    except HTTPException:
        raise
    except sqlite3.Error as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error",
        ) from e

    background_tasks.add_task(discord.notify_new_report, report_id, body.composite_hash, body.reason)
    return ReportResponse(report_id=report_id, status="pending")
