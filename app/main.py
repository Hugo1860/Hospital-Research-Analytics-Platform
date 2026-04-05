import os
import csv
import hmac
from pathlib import Path
import importlib.util
import sys
from importlib.metadata import PackageNotFoundError, version
from datetime import date, datetime, timezone
from typing import Callable, Dict, List, Literal, Optional
from uuid import uuid4

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field, constr

from app.rate_limit import RateLimiter
from app.packaging import package_preview, package_project, sha256_file
from app.integrity import collect_integrity
from app.reporting import build_weekly_report, weekly_metrics
from app.repository import load_store, save_store
from app.service import apply_review_action, archive_document, build_answer, compute_metrics, delete_document, generate_document_chunks, ingest_document, serialize_knowledge, store_append

app = FastAPI(title="Healthcare AI Knowledge Engine API", version="0.1.0")


class QueryRequest(BaseModel):
    query: str = Field(min_length=1)
    user_role: Literal["doctor", "nurse", "pharmacist", "admin"]
    source: Optional[str] = Field(default=None, min_length=1)


class Citation(BaseModel):
    source: str
    version: str
    effective_date: date


class QueryResponse(BaseModel):
    trace_id: str
    answer: str
    risk_level: Literal["low", "medium", "high"]
    citations: List[Citation]


class FeedbackRequest(BaseModel):
    trace_id: str = Field(min_length=1)
    type: Literal["inaccurate", "outdated", "no_citation"]
    comment: Optional[str] = Field(default=None, max_length=1000)


class FeedbackStatusUpdateRequest(BaseModel):
    trace_id: str = Field(min_length=1)
    status: Literal["open", "in_progress", "resolved", "rejected"]


class ReviewRequest(BaseModel):
    target_id: str = Field(min_length=1)
    reviewer: str = Field(min_length=1)
    action: Literal["approve", "reject", "request_evidence", "rollback"]


class BulkReviewRequest(BaseModel):
    doc_ids: List[constr(min_length=1)] = Field(min_length=1)
    action: Literal["approve", "reject", "request_evidence", "rollback"]
    reviewer: str = Field(min_length=1)


class SnapshotImportRequest(BaseModel):
    feedback: List[dict] = Field(default_factory=list)
    uploads: List[dict] = Field(default_factory=list)
    reviews: List[dict] = Field(default_factory=list)
    knowledge: List[dict] = Field(default_factory=list)
    audit_logs: List[dict] = Field(default_factory=list)


BASE_DIR = Path(__file__).resolve().parents[1]
STORE_PATH = BASE_DIR / "data" / "store.json"
BACKLOG_PATH = BASE_DIR / "docs" / "implementation-backlog.csv"
STORE: Dict[str, List[dict]] = load_store(STORE_PATH)
API_KEY = os.getenv("HEALTHCARE_AI_API_KEY", "demo-key")
QUERY_LIMITER = RateLimiter(max_requests=60, window_seconds=60)
FEEDBACK_LIMITER = RateLimiter(max_requests=120, window_seconds=60)

ROLE_PERMISSIONS = {
    "admin": {"upload", "review", "reset", "audit", "read_doc"},
    "reviewer": {"upload", "review", "audit", "read_doc"},
    "uploader": {"upload", "read_doc"},
}

MASKED_TEXT = "***"
FEEDBACK_TYPES = {"inaccurate", "outdated", "no_citation"}
AUDIT_ACTIONS = {
    "query", "feedback", "upload", "review", "review_bulk", "archive", "delete",
    "reset", "purge_audit", "export_snapshot", "import_snapshot", "report_weekly", "package_project", "package_preview", "integrity_check",
}
SUPPORTED_UPLOAD_EXTENSIONS = {".pdf", ".doc", ".docx", ".txt"}


def parse_env_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    return default


ALLOW_DEMO_API_KEY = parse_env_bool(os.getenv("ALLOW_DEMO_API_KEY"), default=True)


def api_keys_match(provided: str | None, expected: str) -> bool:
    if provided is None:
        return False
    return hmac.compare_digest(provided, expected)


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    if API_KEY == "demo-key" and not ALLOW_DEMO_API_KEY:
        raise HTTPException(status_code=503, detail="Server misconfigured: demo api key disabled")
    if not api_keys_match(x_api_key, API_KEY):
        raise HTTPException(status_code=401, detail="Unauthorized")




def require_permission(permission: str) -> Callable:
    def _checker(x_role: str | None = Header(default="uploader")) -> None:
        role = (x_role or "uploader").lower()
        allowed = ROLE_PERMISSIONS.get(role, set())
        if permission not in allowed:
            raise HTTPException(status_code=403, detail="Forbidden")
    return _checker



def enforce_rate_limit(limiter: RateLimiter, key: str, endpoint: str) -> None:
    if not limiter.allow(key):
        raise HTTPException(status_code=429, detail=f"Rate limit exceeded for {endpoint}")


def normalize_client_id(raw: str | None) -> str:
    cid = (raw or "").strip()
    if not cid:
        return "public"
    if len(cid) > 64:
        raise HTTPException(status_code=400, detail="Invalid x-client-id")
    return cid


def _mask_feedback_item(item: dict, role: str) -> dict:
    if role == "admin":
        return item
    payload = dict(item)
    if payload.get("comment"):
        payload["comment"] = MASKED_TEXT
    return payload

def trim_audit_logs(max_entries: int = 5000) -> None:
    if len(STORE["audit_logs"]) > max_entries:
        STORE["audit_logs"] = STORE["audit_logs"][-max_entries:]


def write_audit_log(action: str, endpoint: str, detail: dict | None = None) -> None:
    payload = {
        "id": f"audit-{uuid4().hex[:12]}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "action": action,
        "endpoint": endpoint,
        "detail": detail or {},
    }
    store_append(STORE, "audit_logs", payload)
    trim_audit_logs()


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/healthz")
def healthz() -> dict:
    return {
        "status": "ok",
        "store_exists": STORE_PATH.exists(),
        "store_path": str(STORE_PATH),
        "knowledge_count": len(STORE.get("knowledge", [])),
        "audit_count": len(STORE.get("audit_logs", [])),
        "dependencies": {
            "fastapi": importlib.util.find_spec("fastapi") is not None,
            "uvicorn": importlib.util.find_spec("uvicorn") is not None,
        },
        "security": {
            "allow_demo_api_key": ALLOW_DEMO_API_KEY,
        },
        "runtime": {
            "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        },
    }


@app.post("/api/v1/query", response_model=QueryResponse)
def query(
    payload: QueryRequest,
    x_client_id: str = Header(default="public"),
    _: None = Depends(require_api_key),
) -> QueryResponse:
    client_id = normalize_client_id(x_client_id)
    enforce_rate_limit(QUERY_LIMITER, client_id, "/api/v1/query")
    result = build_answer(payload.query, STORE["knowledge"], source_filter=payload.source)
    response = QueryResponse(
        trace_id=result["trace_id"],
        answer=result["answer"],
        risk_level=result["risk_level"],
        citations=[Citation(**c.__dict__) for c in result["citations"]],
    )
    write_audit_log("query", "/api/v1/query", {"risk_level": response.risk_level, "trace_id": response.trace_id, "source": payload.source, "client_id": client_id})
    save_store(STORE_PATH, STORE)
    return response


@app.post("/api/v1/feedback")
def feedback(
    payload: FeedbackRequest,
    x_client_id: str = Header(default="public"),
    _: None = Depends(require_api_key),
) -> dict:
    client_id = normalize_client_id(x_client_id)
    enforce_rate_limit(FEEDBACK_LIMITER, client_id, "/api/v1/feedback")
    record = payload.model_dump()
    record["status"] = "open"
    count = store_append(STORE, "feedback", record)
    write_audit_log("feedback", "/api/v1/feedback", {"count": count, "client_id": client_id, "trace_id": payload.trace_id})
    save_store(STORE_PATH, STORE)
    return {"status": "accepted", "count": count}


@app.get("/api/v1/feedback/logs")
def list_feedback(
    trace_id: str | None = None,
    feedback_type: str | None = None,
    limit: int = 100,
    offset: int = 0,
    x_role: str | None = Header(default="uploader"),
    _: None = Depends(require_api_key),
    __: None = Depends(require_permission("audit")),
) -> dict:
    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    if feedback_type and feedback_type not in FEEDBACK_TYPES:
        raise HTTPException(status_code=400, detail="Invalid feedback_type")
    items = STORE["feedback"]
    if trace_id:
        items = [x for x in items if x.get("trace_id") == trace_id]
    if feedback_type:
        items = [x for x in items if x.get("type") == feedback_type]
    ordered = list(reversed(items))
    role = (x_role or "uploader").lower()
    page_items = [_mask_feedback_item(x, role) for x in ordered[offset: offset + limit]]
    return {
        "count": len(items),
        "limit": limit,
        "offset": offset,
        "items": page_items,
    }


@app.get("/api/v1/feedback/stats")
def feedback_stats(
    trace_id: str | None = None,
    _: None = Depends(require_api_key),
    __: None = Depends(require_permission("audit")),
) -> dict:
    counts: Dict[str, int] = {}
    items = STORE["feedback"]
    if trace_id:
        items = [x for x in items if x.get("trace_id") == trace_id]
    for item in items:
        key = str(item.get("type", "unknown"))
        counts[key] = counts.get(key, 0) + 1
    return {"count": len(items), "trace_filter": trace_id, "types": counts}


@app.post("/api/v1/feedback/status")
def update_feedback_status(
    payload: FeedbackStatusUpdateRequest,
    _: None = Depends(require_api_key),
    __: None = Depends(require_permission("review")),
) -> dict:
    updated = 0
    for item in STORE["feedback"]:
        if item.get("trace_id") == payload.trace_id:
            item["status"] = payload.status
            updated += 1
    if updated == 0:
        raise HTTPException(status_code=404, detail="Feedback not found")
    write_audit_log("feedback_status_update", "/api/v1/feedback/status", {"trace_id": payload.trace_id, "status": payload.status, "updated": updated})
    save_store(STORE_PATH, STORE)
    return {"status": "ok", "updated": updated, "trace_id": payload.trace_id, "feedback_status": payload.status}


@app.post("/api/v1/docs/upload")
async def upload_doc(
    file: UploadFile = File(...),
    source: str = Form(..., min_length=1, max_length=100),
    version: str = Form(..., min_length=1, max_length=50),
    effective_date: date = Form(...),
    _: None = Depends(require_api_key),
    __: None = Depends(require_permission("upload")),
) -> dict:
    filename = file.filename or "unnamed"
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_UPLOAD_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Unsupported file type")
    doc_id = ingest_document(STORE["knowledge"], filename, source, version, effective_date)
    chunks = generate_document_chunks(filename, source, version)
    count = store_append(
        STORE,
        "uploads",
        {
            "doc_id": doc_id,
            "filename": file.filename,
            "source": source,
            "version": version,
            "effective_date": str(effective_date),
            "chunk_count": len(chunks),
            "chunks": chunks,
        },
    )
    write_audit_log("upload", "/api/v1/docs/upload", {"doc_id": doc_id})
    save_store(STORE_PATH, STORE)
    return {"status": "queued", "count": count, "doc_id": doc_id, "chunk_count": len(chunks)}


@app.post("/api/v1/review/approve")
def review(payload: ReviewRequest, _: None = Depends(require_api_key), __: None = Depends(require_permission("review"))) -> dict:
    review_payload = payload.model_dump()
    review_status = apply_review_action(STORE["knowledge"], payload.target_id, payload.action)
    if review_status is None:
        raise HTTPException(status_code=404, detail="Document not found")
    review_payload["review_status"] = review_status
    count = store_append(STORE, "reviews", review_payload)
    write_audit_log("review", "/api/v1/review/approve", {"target_id": payload.target_id, "review_status": review_status})
    save_store(STORE_PATH, STORE)
    return {"status": "recorded", "count": count, "review_status": review_status}


@app.post("/api/v1/review/bulk")
def bulk_review(payload: BulkReviewRequest, _: None = Depends(require_api_key), __: None = Depends(require_permission("review"))) -> dict:
    updated = 0
    missing = []
    for doc_id in payload.doc_ids:
        status = apply_review_action(STORE["knowledge"], doc_id, payload.action)
        if status is None:
            missing.append(doc_id)
            continue
        store_append(STORE, "reviews", {
            "target_id": doc_id,
            "reviewer": payload.reviewer,
            "action": payload.action,
            "review_status": status,
        })
        updated += 1
    write_audit_log("bulk_review", "/api/v1/review/bulk", {"updated": updated, "missing": len(missing)})
    save_store(STORE_PATH, STORE)
    return {"status": "ok", "updated": updated, "missing": missing}


@app.get("/api/v1/metrics/overview")
def metrics(_: None = Depends(require_api_key)) -> dict:
    return compute_metrics(STORE)


@app.get("/api/v1/reports/weekly")
def weekly_report(
    days: int = 7,
    format: Literal["json", "markdown"] = "json",
    now: str | None = None,
    _: None = Depends(require_api_key),
    __: None = Depends(require_permission("audit")),
) -> dict:
    requested_days = days
    days = max(1, min(days, 90))
    anchor = None
    if now:
        try:
            anchor = datetime.fromisoformat(now)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid now")
        if anchor.tzinfo is None:
            anchor = anchor.replace(tzinfo=timezone.utc)
    if format == "markdown":
        payload = {
            "format": "markdown",
            "requested_days": requested_days,
            "days": days,
            "now": anchor.isoformat() if anchor else None,
            "report": build_weekly_report(STORE, now=anchor, days=days),
        }
    else:
        payload = {
            "format": "json",
            "requested_days": requested_days,
            "days": days,
            "now": anchor.isoformat() if anchor else None,
            "metrics": weekly_metrics(STORE, now=anchor, days=days),
        }
    write_audit_log("report_weekly", "/api/v1/reports/weekly", {"days": days, "format": format, "now": now})
    save_store(STORE_PATH, STORE)
    return payload


@app.get("/api/v1/query/stats")
def query_stats(
    source: str | None = None,
    _: None = Depends(require_api_key),
    __: None = Depends(require_permission("audit")),
) -> dict:
    risks: Dict[str, int] = {}
    total = 0
    for item in STORE["audit_logs"]:
        if item.get("action") != "query":
            continue
        if source and item.get("detail", {}).get("source") != source:
            continue
        total += 1
        risk = str(item.get("detail", {}).get("risk_level", "unknown"))
        risks[risk] = risks.get(risk, 0) + 1
    return {"count": total, "source_filter": source, "risk_levels": risks}


@app.get("/api/v1/query/sources")
def query_source_stats(_: None = Depends(require_api_key), __: None = Depends(require_permission("audit"))) -> dict:
    sources: Dict[str, int] = {}
    total = 0
    for item in STORE["audit_logs"]:
        if item.get("action") != "query":
            continue
        total += 1
        src = str(item.get("detail", {}).get("source") or "__default__")
        sources[src] = sources.get(src, 0) + 1
    return {"count": total, "sources": sources}


@app.get("/api/v1/query/risk-levels")
def query_risk_levels(_: None = Depends(require_api_key), __: None = Depends(require_permission("audit"))) -> dict:
    levels = sorted({str(item.get("detail", {}).get("risk_level", "unknown")) for item in STORE["audit_logs"] if item.get("action") == "query"})
    return {"count": len(levels), "risk_levels": levels}


@app.get("/api/v1/query/traces")
def query_traces(
    limit: int = 100,
    offset: int = 0,
    source: str | None = None,
    risk_level: str | None = None,
    _: None = Depends(require_api_key),
    __: None = Depends(require_permission("audit")),
) -> dict:
    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    if risk_level and risk_level not in {"low", "medium", "high"}:
        raise HTTPException(status_code=400, detail="Invalid risk_level")
    items = [x for x in STORE["audit_logs"] if x.get("action") == "query"]
    if source:
        items = [x for x in items if x.get("detail", {}).get("source") == source]
    if risk_level:
        items = [x for x in items if x.get("detail", {}).get("risk_level") == risk_level]
    ordered = list(reversed(items))
    payload = []
    for row in ordered[offset: offset + limit]:
        detail = row.get("detail", {})
        payload.append({
            "trace_id": detail.get("trace_id"),
            "risk_level": detail.get("risk_level"),
            "source": detail.get("source"),
            "timestamp": row.get("timestamp"),
        })
    return {"count": len(items), "limit": limit, "offset": offset, "items": payload}


@app.get("/api/v1/query/traces/{trace_id}")
def query_trace_detail(trace_id: str, _: None = Depends(require_api_key), __: None = Depends(require_permission("audit"))) -> dict:
    for row in reversed(STORE["audit_logs"]):
        if row.get("action") == "query" and row.get("detail", {}).get("trace_id") == trace_id:
            detail = row.get("detail", {})
            return {
                "status": "ok",
                "item": {
                    "trace_id": detail.get("trace_id"),
                    "risk_level": detail.get("risk_level"),
                    "source": detail.get("source"),
                    "timestamp": row.get("timestamp"),
                },
            }
    raise HTTPException(status_code=404, detail="Trace not found")


@app.get("/api/v1/query/stats/traces")
def query_trace_stats(
    source: str | None = None,
    risk_level: str | None = None,
    _: None = Depends(require_api_key),
    __: None = Depends(require_permission("audit")),
) -> dict:
    if risk_level and risk_level not in {"low", "medium", "high"}:
        raise HTTPException(status_code=400, detail="Invalid risk_level")
    items = [x for x in STORE["audit_logs"] if x.get("action") == "query"]
    if source:
        items = [x for x in items if x.get("detail", {}).get("source") == source]
    if risk_level:
        items = [x for x in items if x.get("detail", {}).get("risk_level") == risk_level]
    latest = items[-1]["timestamp"] if items else None
    return {"count": len(items), "source_filter": source, "risk_filter": risk_level, "latest_timestamp": latest}


@app.get("/api/v1/knowledge")
def knowledge(_: None = Depends(require_api_key)) -> dict:
    return {"count": len(STORE["knowledge"]), "items": serialize_knowledge(STORE["knowledge"])}


@app.post("/api/v1/admin/reset")
def reset_store(_: None = Depends(require_api_key), __: None = Depends(require_permission("reset")) ) -> dict:
    STORE["feedback"].clear()
    STORE["uploads"].clear()
    STORE["reviews"].clear()
    STORE["knowledge"].clear()
    write_audit_log("admin_reset", "/api/v1/admin/reset", {})
    save_store(STORE_PATH, STORE)
    return {"status": "reset", "count": 0}


@app.get("/api/v1/audit")
def audit_logs(
    action: str | None = None,
    limit: int = 100,
    offset: int = 0,
    _: None = Depends(require_api_key),
    __: None = Depends(require_permission("audit")),
) -> dict:
    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    items = STORE["audit_logs"]
    if action:
        items = [x for x in items if x.get("action") == action]
    ordered = list(reversed(items))
    return {
        "count": len(items),
        "limit": limit,
        "offset": offset,
        "items": ordered[offset: offset + limit],
    }


@app.get("/api/v1/audit/{audit_id}")
def get_audit(audit_id: str, _: None = Depends(require_api_key), __: None = Depends(require_permission("audit"))) -> dict:
    for row in STORE["audit_logs"]:
        if row.get("id") == audit_id:
            return {"status": "ok", "item": row}
    raise HTTPException(status_code=404, detail="Audit record not found")


@app.get("/api/v1/audit/trace/{trace_id}")
def get_audit_by_trace(
    trace_id: str,
    limit: int = 100,
    offset: int = 0,
    _: None = Depends(require_api_key),
    __: None = Depends(require_permission("audit")),
) -> dict:
    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    items = [x for x in STORE["audit_logs"] if x.get("detail", {}).get("trace_id") == trace_id]
    ordered = list(reversed(items))
    return {
        "count": len(items),
        "limit": limit,
        "offset": offset,
        "items": ordered[offset: offset + limit],
    }


@app.get("/api/v1/audit/stats")
def audit_stats(_: None = Depends(require_api_key), __: None = Depends(require_permission("audit"))) -> dict:
    actions: Dict[str, int] = {}
    endpoints: Dict[str, int] = {}
    for item in STORE["audit_logs"]:
        action = str(item.get("action", "unknown"))
        endpoint = str(item.get("endpoint", "unknown"))
        actions[action] = actions.get(action, 0) + 1
        endpoints[endpoint] = endpoints.get(endpoint, 0) + 1
    return {"count": len(STORE["audit_logs"]), "actions": actions, "endpoints": endpoints}


@app.get("/api/v1/audit/actions")
def audit_action_catalog(_: None = Depends(require_api_key), __: None = Depends(require_permission("audit"))) -> dict:
    observed = {str(item.get("action")) for item in STORE["audit_logs"] if item.get("action")}
    actions = sorted(AUDIT_ACTIONS.union(observed))
    return {"count": len(actions), "actions": actions}


@app.get("/api/v1/docs/{doc_id}")
def get_doc(doc_id: str, _: None = Depends(require_api_key), __: None = Depends(require_permission("read_doc"))) -> dict:
    for item in STORE["knowledge"]:
        if item.get("doc_id") == doc_id:
            return {"status": "ok", "item": item}
    raise HTTPException(status_code=404, detail="Document not found")


@app.get("/api/v1/stats/docs")
def docs_stats(_: None = Depends(require_api_key), __: None = Depends(require_permission("audit"))) -> dict:
    status_counts: Dict[str, int] = {}
    source_counts: Dict[str, int] = {}
    for item in STORE["knowledge"]:
        status = str(item.get("status", "unknown"))
        source = str(item.get("source", "unknown"))
        status_counts[status] = status_counts.get(status, 0) + 1
        source_counts[source] = source_counts.get(source, 0) + 1
    return {"count": len(STORE["knowledge"]), "statuses": status_counts, "sources": source_counts}


@app.get("/api/v1/docs")
def list_docs(
    status: str | None = None,
    source: str | None = None,
    limit: int = 50,
    offset: int = 0,
    _: None = Depends(require_api_key),
    __: None = Depends(require_permission("read_doc")),
) -> dict:
    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    items = STORE["knowledge"]
    if status:
        items = [x for x in items if x.get("status") == status]
    if source:
        items = [x for x in items if x.get("source") == source]
    ordered = list(reversed(items))
    return {
        "count": len(items),
        "limit": limit,
        "offset": offset,
        "items": ordered[offset: offset + limit],
    }


@app.get("/api/v1/reviews")
def list_reviews(
    limit: int = 100,
    offset: int = 0,
    _: None = Depends(require_api_key),
    __: None = Depends(require_permission("audit")),
) -> dict:
    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    items = STORE["reviews"]
    ordered = list(reversed(items))
    return {
        "count": len(items),
        "limit": limit,
        "offset": offset,
        "items": ordered[offset: offset + limit],
    }


@app.get("/api/v1/reviews/{target_id}")
def get_reviews_by_target(
    target_id: str,
    limit: int = 100,
    offset: int = 0,
    _: None = Depends(require_api_key),
    __: None = Depends(require_permission("audit")),
) -> dict:
    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    items = [x for x in STORE["reviews"] if x.get("target_id") == target_id]
    ordered = list(reversed(items))
    return {
        "count": len(items),
        "limit": limit,
        "offset": offset,
        "items": ordered[offset: offset + limit],
    }


@app.get("/api/v1/reviews/stats")
def review_stats(_: None = Depends(require_api_key), __: None = Depends(require_permission("audit"))) -> dict:
    actions: Dict[str, int] = {}
    statuses: Dict[str, int] = {}
    for item in STORE["reviews"]:
        action = str(item.get("action", "unknown"))
        status = str(item.get("review_status", "unknown"))
        actions[action] = actions.get(action, 0) + 1
        statuses[status] = statuses.get(status, 0) + 1
    return {"count": len(STORE["reviews"]), "actions": actions, "statuses": statuses}


@app.get("/api/v1/system/config")
def system_config(_: None = Depends(require_api_key), __: None = Depends(require_permission("reset"))) -> dict:
    return {
        "api_version": app.version,
        "query_rate_limit": {"max_requests": QUERY_LIMITER.max_requests, "window_seconds": int(QUERY_LIMITER.window.total_seconds())},
        "feedback_rate_limit": {"max_requests": FEEDBACK_LIMITER.max_requests, "window_seconds": int(FEEDBACK_LIMITER.window.total_seconds())},
        "roles": {k: sorted(list(v)) for k, v in ROLE_PERMISSIONS.items()},
        "store_path": str(STORE_PATH),
        "allow_demo_api_key": ALLOW_DEMO_API_KEY,
        "store_buckets": {k: len(v) for k, v in STORE.items()},
        "dependencies": {
            "fastapi": importlib.util.find_spec("fastapi") is not None,
            "uvicorn": importlib.util.find_spec("uvicorn") is not None,
        },
    }


@app.get("/api/v1/system/capabilities")
def system_capabilities(
    x_role: str | None = Header(default="uploader"),
    _: None = Depends(require_api_key),
) -> dict:
    role = (x_role or "uploader").lower()
    permissions = sorted(list(ROLE_PERMISSIONS.get(role, set())))
    sections = ["home", "query", "docs"]
    if "review" in permissions:
        sections.extend(["review", "feedback"])
    if "audit" in permissions:
        sections.extend(["audit", "metrics", "reports"])
    if "reset" in permissions:
        sections.append("system_admin")
    return {"role": role, "permissions": permissions, "sections": sections}


@app.get("/api/v1/system/dependencies")
def system_dependencies(_: None = Depends(require_api_key), __: None = Depends(require_permission("reset"))) -> dict:
    names = ["fastapi", "uvicorn", "pydantic", "pytest", "httpx"]
    details: Dict[str, dict] = {}
    for name in names:
        installed = importlib.util.find_spec(name) is not None
        item = {"installed": installed, "version": None}
        if installed:
            try:
                item["version"] = version(name)
            except PackageNotFoundError:
                item["version"] = None
        details[name] = item
    return {"count": len(details), "dependencies": details}


@app.get("/api/v1/system/package")
def system_package(
    format: Literal["tar.gz", "zip"] = "tar.gz",
    exclude: List[str] | None = None,
    _: None = Depends(require_api_key),
    __: None = Depends(require_permission("reset")),
) -> dict:
    suffix = "tar.gz" if format == "tar.gz" else "zip"
    output = BASE_DIR / "artifacts" / f"{BASE_DIR.name}-package.{suffix}"
    archive = package_project(BASE_DIR, output, format, set(exclude or []))
    digest = sha256_file(archive)
    write_audit_log("package_project", "/api/v1/system/package", {"format": format, "exclude": exclude or []})
    save_store(STORE_PATH, STORE)
    return {
        "format": format,
        "output": str(archive),
        "sha256": digest,
        "size_bytes": archive.stat().st_size,
        "exclude": exclude or [],
    }


@app.get("/api/v1/system/package/preview")
def system_package_preview(
    exclude: List[str] | None = None,
    sample_limit: int = 20,
    _: None = Depends(require_api_key),
    __: None = Depends(require_permission("reset")),
) -> dict:
    sample_limit = max(1, min(sample_limit, 100))
    preview = package_preview(BASE_DIR, set(exclude or []), sample_limit=sample_limit)
    write_audit_log("package_preview", "/api/v1/system/package/preview", {"exclude": exclude or [], "sample_limit": sample_limit})
    save_store(STORE_PATH, STORE)
    return {"sample_limit": sample_limit, **preview}


@app.get("/api/v1/system/integrity")
def system_integrity(
    _: None = Depends(require_api_key),
    __: None = Depends(require_permission("reset")),
) -> dict:
    payload = collect_integrity(STORE, STORE_PATH, BACKLOG_PATH)
    write_audit_log("integrity_check", "/api/v1/system/integrity", {"status": payload["status"], "issue_count": payload["issue_count"]})
    save_store(STORE_PATH, STORE)
    return payload


@app.get("/api/v1/system/backlog")
def system_backlog_progress(
    _: None = Depends(require_api_key),
    __: None = Depends(require_permission("audit")),
) -> dict:
    counts = {"DONE": 0, "PARTIAL": 0, "TODO": 0}
    items = 0
    if BACKLOG_PATH.exists():
        with BACKLOG_PATH.open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if not any(str(v or "").strip() for v in row.values()):
                    continue
                status = str(row.get("status", "")).strip().upper()
                if status not in counts:
                    status = "TODO"
                counts[status] += 1
                items += 1
    completion_rate = round((counts["DONE"] / items), 4) if items else 0.0
    weighted_progress = round(((counts["DONE"] + 0.5 * counts["PARTIAL"]) / items), 4) if items else 0.0
    return {
        "items": items,
        "counts": counts,
        "completion_rate": completion_rate,
        "weighted_progress": weighted_progress,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "path": str(BACKLOG_PATH),
    }


@app.post("/api/v1/docs/{doc_id}/archive")
def archive_doc(doc_id: str, _: None = Depends(require_api_key), __: None = Depends(require_permission("review"))) -> dict:
    ok = archive_document(STORE["knowledge"], doc_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Document not found")
    write_audit_log("archive", "/api/v1/docs/{doc_id}/archive", {"doc_id": doc_id})
    save_store(STORE_PATH, STORE)
    return {"status": "archived", "doc_id": doc_id}


@app.post("/api/v1/audit/purge")
def purge_audit(keep: int = 1000, _: None = Depends(require_api_key), __: None = Depends(require_permission("reset"))) -> dict:
    keep = max(0, min(keep, 10000))
    before = len(STORE["audit_logs"])
    if keep == 0:
        STORE["audit_logs"].clear()
    else:
        STORE["audit_logs"] = STORE["audit_logs"][-keep:]
    removed = before - len(STORE["audit_logs"])
    save_store(STORE_PATH, STORE)
    return {"status": "ok", "before": before, "after": len(STORE["audit_logs"]), "removed": removed}


@app.delete("/api/v1/docs/{doc_id}")
def delete_doc(doc_id: str, _: None = Depends(require_api_key), __: None = Depends(require_permission("reset"))) -> dict:
    ok = delete_document(STORE["knowledge"], doc_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Document not found or not archived")
    write_audit_log("delete", "/api/v1/docs/{doc_id}", {"doc_id": doc_id})
    save_store(STORE_PATH, STORE)
    return {"status": "deleted", "doc_id": doc_id}


@app.get("/api/v1/export/snapshot")
def export_snapshot(_: None = Depends(require_api_key), __: None = Depends(require_permission("reset"))) -> dict:
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "counts": {
            "knowledge": len(STORE["knowledge"]),
            "reviews": len(STORE["reviews"]),
            "feedback": len(STORE["feedback"]),
            "audit_logs": len(STORE["audit_logs"]),
        },
        "latest_docs": STORE["knowledge"][-20:],
        "latest_reviews": STORE["reviews"][-20:],
    }


@app.post("/api/v1/import/snapshot")
def import_snapshot(payload: SnapshotImportRequest, _: None = Depends(require_api_key), __: None = Depends(require_permission("reset"))) -> dict:
    STORE["feedback"] = payload.feedback
    STORE["uploads"] = payload.uploads
    STORE["reviews"] = payload.reviews
    STORE["knowledge"] = payload.knowledge
    STORE["audit_logs"] = payload.audit_logs
    save_store(STORE_PATH, STORE)
    return {
        "status": "imported",
        "counts": {
            "knowledge": len(STORE["knowledge"]),
            "reviews": len(STORE["reviews"]),
            "feedback": len(STORE["feedback"]),
            "audit_logs": len(STORE["audit_logs"]),
        },
    }


@app.get("/api/v1/stats/sources")
def source_stats(_: None = Depends(require_api_key), __: None = Depends(require_permission("audit"))) -> dict:
    stats: Dict[str, Dict[str, int]] = {}
    for item in STORE["knowledge"]:
        src = item.get("source", "unknown")
        status = item.get("status", "unknown")
        if src not in stats:
            stats[src] = {}
        stats[src][status] = stats[src].get(status, 0) + 1
    return {"count": len(stats), "sources": stats}


@app.get("/api/v1/metrics/trend")
def metrics_trend(
    limit: int = 200,
    action: str | None = None,
    _: None = Depends(require_api_key),
    __: None = Depends(require_permission("audit")),
) -> dict:
    limit = max(1, min(limit, 2000))
    logs = STORE["audit_logs"][-limit:]
    known_actions = AUDIT_ACTIONS.union({str(x.get("action")) for x in STORE["audit_logs"] if x.get("action")})
    if action and action not in known_actions:
        raise HTTPException(status_code=400, detail="Invalid action")
    if action:
        logs = [x for x in logs if x.get("action") == action]
    actions: Dict[str, int] = {}
    for row in logs:
        a = row.get("action", "unknown")
        actions[a] = actions.get(a, 0) + 1
    return {"count": len(logs), "action_filter": action, "actions": actions}
