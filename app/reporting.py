from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, List


def _parse_ts(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        return None


def _in_window(ts: datetime | None, start: datetime, end: datetime) -> bool:
    if ts is None:
        return False
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return start <= ts <= end


def weekly_metrics(store: Dict[str, List[dict]], now: datetime | None = None, days: int = 7) -> dict:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    days = max(1, days)
    start = now - timedelta(days=days)

    audit_logs = store.get("audit_logs", [])
    feedback = store.get("feedback", [])

    query_logs = [item for item in audit_logs if item.get("action") == "query" and _in_window(_parse_ts(item.get("timestamp")), start, now)]
    query_count = len(query_logs)
    high_risk_count = sum(1 for item in query_logs if (item.get("detail") or {}).get("risk_level") == "high")

    feedback_logs = [item for item in feedback if _in_window(_parse_ts(item.get("timestamp")), start, now)]
    negative_feedback_count = sum(1 for item in feedback_logs if item.get("type") in {"inaccurate", "outdated", "no_citation"})

    feedback_status = {"open": 0, "in_progress": 0, "resolved": 0, "rejected": 0}
    for item in feedback_logs:
        status = str(item.get("status", "open")).strip().lower()
        if status in feedback_status:
            feedback_status[status] += 1
        else:
            feedback_status["open"] += 1

    return {
        "window_start": start.isoformat(),
        "window_end": now.isoformat(),
        "query_count": query_count,
        "high_risk_count": high_risk_count,
        "high_risk_ratio": round((high_risk_count / query_count), 4) if query_count else 0.0,
        "negative_feedback_count": negative_feedback_count,
        "negative_feedback_ratio": round((negative_feedback_count / query_count), 4) if query_count else 0.0,
        "feedback_status": feedback_status,
    }


def build_weekly_report(store: Dict[str, List[dict]], now: datetime | None = None, days: int = 7) -> str:
    metrics = weekly_metrics(store, now=now, days=days)
    return (
        "# 试点周报（自动生成）\n\n"
        f"- 时间窗口：{metrics['window_start']} ~ {metrics['window_end']}\n"
        f"- Query 总量：{metrics['query_count']}\n"
        f"- 高风险 Query 数：{metrics['high_risk_count']}（占比 {metrics['high_risk_ratio']:.2%}）\n"
        f"- 负反馈数：{metrics['negative_feedback_count']}（占比 {metrics['negative_feedback_ratio']:.2%}）\n\n"
        "## 反馈状态分布\n"
        f"- open: {metrics['feedback_status']['open']}\n"
        f"- in_progress: {metrics['feedback_status']['in_progress']}\n"
        f"- resolved: {metrics['feedback_status']['resolved']}\n"
        f"- rejected: {metrics['feedback_status']['rejected']}\n"
    )
