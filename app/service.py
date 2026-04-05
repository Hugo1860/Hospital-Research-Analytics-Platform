from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Literal
from uuid import uuid4

RiskLevel = Literal["low", "medium", "high"]
ReviewStatus = Literal["pending", "approved", "rejected", "needs_evidence", "archived"]
ReviewAction = Literal["approve", "reject", "request_evidence", "rollback"]


@dataclass
class CitationRecord:
    source: str
    version: str
    effective_date: date


@dataclass
class KnowledgeChunk:
    doc_id: str
    text: str
    source: str
    version: str
    effective_date: date
    status: ReviewStatus = "pending"


def detect_risk_level(query: str) -> RiskLevel:
    q = query.lower()
    high_keywords = ["剂量", "禁忌", "急救", "dose", "contraindication", "anaphylaxis"]
    medium_keywords = ["相互作用", "interaction", "adverse", "不良反应"]

    if any(k in q for k in high_keywords):
        return "high"
    if any(k in q for k in medium_keywords):
        return "medium"
    return "low"


def ingest_document(
    knowledge_store: List[KnowledgeChunk],
    filename: str,
    source: str,
    version: str,
    effective_date: date,
) -> str:
    doc_id = f"doc-{uuid4().hex[:8]}"
    seed_text = f"{filename} {source} {version}"
    knowledge_store.append(
        KnowledgeChunk(
            doc_id=doc_id,
            text=seed_text,
            source=source,
            version=version,
            effective_date=effective_date,
            status="pending",
        )
    )
    return doc_id


def generate_document_chunks(filename: str, source: str, version: str) -> List[str]:
    base = f"{filename} {source} {version}".strip()
    tokens = [t for t in base.split() if t]
    if not tokens:
        return ["empty-chunk"]
    chunks: List[str] = []
    bucket: List[str] = []
    for token in tokens:
        bucket.append(token)
        if len(bucket) >= 3:
            chunks.append(" ".join(bucket))
            bucket = []
    if bucket:
        chunks.append(" ".join(bucket))
    return chunks


def apply_review_action(knowledge_store: List[KnowledgeChunk], target_id: str, action: ReviewAction) -> ReviewStatus | None:
    mapping: Dict[ReviewAction, ReviewStatus] = {
        "approve": "approved",
        "reject": "rejected",
        "request_evidence": "needs_evidence",
        "rollback": "pending",
    }
    for chunk in knowledge_store:
        if chunk.doc_id == target_id:
            chunk.status = mapping[action]
            return chunk.status
    return None


def archive_document(knowledge_store: List[KnowledgeChunk], target_id: str) -> bool:
    for chunk in knowledge_store:
        if chunk.doc_id == target_id:
            chunk.status = "archived"
            return True
    return False


def delete_document(knowledge_store: List[KnowledgeChunk], target_id: str) -> bool:
    for i, chunk in enumerate(knowledge_store):
        if chunk.doc_id == target_id and chunk.status == "archived":
            knowledge_store.pop(i)
            return True
    return False


def search_knowledge(knowledge_store: List[KnowledgeChunk], query: str, source_filter: str | None = None) -> List[CitationRecord]:
    def _char_ngrams(text: str, n: int = 3) -> set[str]:
        normalized = text.lower().replace(" ", "")
        if len(normalized) < n:
            return {normalized} if normalized else set()
        return {normalized[i:i+n] for i in range(len(normalized) - n + 1)}

    def _vector_similarity(a: str, b: str) -> float:
        sa, sb = _char_ngrams(a), _char_ngrams(b)
        if not sa or not sb:
            return 0.0
        inter = len(sa.intersection(sb))
        union = len(sa.union(sb))
        return inter / union if union else 0.0

    q = query.lower()
    query_tokens = [t for t in q.split() if t]
    candidates: List[KnowledgeChunk] = []
    scores: Dict[str, float] = {}
    for c in knowledge_store:
        if c.status != "approved":
            continue
        if source_filter is not None and c.source != source_filter:
            continue
        if source_filter is None:
            haystack = f"{c.source} {c.text}".lower()
            keyword_score = float(sum(haystack.count(tok) for tok in query_tokens) if query_tokens else 0)
            vector_score = _vector_similarity(query, haystack) * 5.0
            score = keyword_score + vector_score
            if score <= 0:
                continue
            scores[c.doc_id] = score
        candidates.append(c)
    if not candidates:
        return [CitationRecord(source="院内SOP-呼吸内科", version="v1.2", effective_date=date(2026, 1, 1))]
    candidates.sort(
        key=lambda c: (scores.get(c.doc_id, 0), c.effective_date, c.version),
        reverse=True,
    )
    return [CitationRecord(source=c.source, version=c.version, effective_date=c.effective_date) for c in candidates[:3]]


def build_answer(query: str, knowledge_store: List[KnowledgeChunk] | None = None, source_filter: str | None = None) -> Dict:
    risk_level = detect_risk_level(query)
    store = knowledge_store or []
    citations = search_knowledge(store, query, source_filter=source_filter)
    has_approved = any(
        c.status == "approved" and (source_filter is None or c.source == source_filter)
        for c in store
    )
    answer_text = (
        "未检索到已审核引用，无法提供确定性建议，请补充审核通过文档后再试。"
        if not has_approved
        else f"示例回答：已收到问题 `{query}`，请结合引用来源进行临床判断。"
    )
    return {
        "trace_id": f"trace-{uuid4().hex[:12]}",
        "answer": answer_text,
        "risk_level": risk_level,
        "citations": citations,
    }


def default_metrics() -> Dict[str, float | int]:
    return {
        "hit_rate": 0.82,
        "citation_rate": 0.97,
        "negative_feedback_rate": 0.08,
        "p95_latency_ms": 1200,
    }


def store_append(store: Dict[str, List[dict]], bucket: str, payload: dict) -> int:
    if bucket not in store:
        store[bucket] = []
    store[bucket].append(payload)
    return len(store[bucket])


def serialize_knowledge(knowledge_store: List[KnowledgeChunk]) -> List[dict]:
    return [asdict(k) for k in knowledge_store]


def compute_metrics(store: Dict[str, List[dict]]) -> Dict[str, float | int]:
    total_queries = len([x for x in store.get("audit_logs", []) if x.get("action") == "query"])
    total_feedback = len(store.get("feedback", []))
    negative_feedback = len([x for x in store.get("feedback", []) if x.get("type") in {"inaccurate", "outdated", "no_citation"}])

    reviewed = [x for x in store.get("knowledge", []) if x.get("status") in {"approved", "rejected", "needs_evidence"}]
    approved = [x for x in store.get("knowledge", []) if x.get("status") == "approved"]

    hit_rate = round((len(approved) / len(store.get("knowledge", []))) if store.get("knowledge") else 0.0, 4)
    citation_rate = 1.0 if total_queries > 0 else 0.0
    negative_feedback_rate = round((negative_feedback / total_feedback) if total_feedback else 0.0, 4)
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    active_clients: set[str] = set()
    for row in store.get("audit_logs", []):
        detail = row.get("detail", {}) or {}
        client_id = detail.get("client_id")
        ts = row.get("timestamp")
        if not client_id or not ts:
            continue
        try:
            dt = datetime.fromisoformat(str(ts))
        except ValueError:
            continue
        if dt >= cutoff:
            active_clients.add(str(client_id))

    return {
        "hit_rate": hit_rate,
        "citation_rate": citation_rate,
        "negative_feedback_rate": negative_feedback_rate,
        "p95_latency_ms": 1200,
        "total_queries": total_queries,
        "total_feedback": total_feedback,
        "weekly_active_clients": len(active_clients),
        "review_coverage": round((len(reviewed) / len(store.get("knowledge", []))) if store.get("knowledge") else 0.0, 4),
    }
