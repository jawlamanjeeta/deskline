"""Aggregate archived workspace calls and verified appointment actions."""

from datetime import datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import text

from apps.backend.accounts import Account, engine_for
from apps.backend.appointments import business_for_account

router = APIRouter(prefix="/api", tags=["analytics"])


@router.get("/analytics")
async def get_analytics(request: Request, response: Response, account: Account, days: Literal["7", "30"] = "7"):
    response.headers["Cache-Control"] = "no-store"
    async with engine_for(request).connect() as conn:
        business = await business_for_account(conn, account.id)
        if business is None:
            raise HTTPException(403, "Set up your business first.")
        zone = ZoneInfo(business.timezone)
        today = datetime.now(zone).date()
        first = today - timedelta(days=int(days) - 1)
        result = await conn.execute(text("""
            WITH calls AS MATERIALIZED (
                SELECT id, status, tool_log_truncated, CAST(timezone(:zone, started_at) AS date) AS day
                FROM conversations WHERE business_id=:business AND started_at>=:start AND started_at<:end
            ), call_totals AS (
                SELECT day, count(*) AS calls,
                    count(*) FILTER (WHERE status='completed') AS ended,
                    count(*) FILTER (WHERE status='failed') AS failed,
                    count(*) FILTER (WHERE status='interrupted') AS interrupted
                FROM calls GROUP BY GROUPING SETS ((day), ())
            ), reply_totals AS (
                SELECT c.day, count(*) AS replies, CAST(round(avg(m.latency_ms)) AS integer) AS average_ms,
                    CAST(round(percentile_cont(0.5) WITHIN GROUP (ORDER BY m.latency_ms)) AS integer) AS median_ms,
                    CAST(round(percentile_cont(0.95) WITHIN GROUP (ORDER BY m.latency_ms)) AS integer) AS p95_ms
                FROM calls c JOIN conversation_reply_metrics m ON m.conversation_id=c.id
                GROUP BY GROUPING SETS ((c.day), ())
            ), task_totals AS (
                SELECT c.day, count(*) AS tasks,
                    count(*) FILTER (WHERE t.status='finished') AS completed_tasks
                FROM calls c JOIN conversation_tools t ON t.conversation_id=c.id
                WHERE NOT c.tool_log_truncated
                  AND t.name IN ('book_appointment', 'reschedule_appointment', 'cancel_appointment')
                GROUP BY GROUPING SETS ((c.day), ())
            ), dates AS (
                SELECT CAST(:first AS date) + n AS day FROM generate_series(0, :last) AS n
                UNION ALL SELECT CAST(NULL AS date)
            )
            SELECT d.day, coalesce(c.calls, 0) AS calls, coalesce(c.ended, 0) AS ended,
                coalesce(c.failed, 0) AS failed, coalesce(c.interrupted, 0) AS interrupted,
                coalesce(r.replies, 0) AS replies, r.average_ms, r.median_ms, r.p95_ms,
                coalesce(t.tasks, 0) AS tasks, coalesce(t.completed_tasks, 0) AS completed_tasks
            FROM dates d
            LEFT JOIN call_totals c ON c.day IS NOT DISTINCT FROM d.day
            LEFT JOIN reply_totals r ON r.day IS NOT DISTINCT FROM d.day
            LEFT JOIN task_totals t ON t.day IS NOT DISTINCT FROM d.day
            ORDER BY d.day NULLS LAST
        """), {
            "zone": business.timezone, "business": business.id, "first": first, "last": int(days) - 1,
            "start": datetime.combine(first, time.min, zone),
            "end": datetime.combine(today + timedelta(days=1), time.min, zone),
        })
        rows = [dict(row) for row in result.mappings()]
    summary = rows.pop()
    del summary["day"]
    return {"timezone": business.timezone, "summary": summary, "daily": rows}
