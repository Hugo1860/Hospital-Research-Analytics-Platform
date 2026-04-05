import unittest
import sys
from pathlib import Path
from datetime import date, datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


from app.service import (
    KnowledgeChunk,
    apply_review_action,
    archive_document,
    build_answer,
    delete_document,
    compute_metrics,
    detect_risk_level,
    generate_document_chunks,
    ingest_document,
    search_knowledge,
    store_append,
)


class ServiceTests(unittest.TestCase):
    def test_detect_risk_high(self):
        self.assertEqual(detect_risk_level("这个药剂量怎么调"), "high")

    def test_detect_risk_medium(self):
        self.assertEqual(detect_risk_level("是否存在药物相互作用"), "medium")

    def test_build_answer_has_trace_and_citations(self):
        answer = build_answer("术后VTE护理路径")
        self.assertTrue(answer["trace_id"].startswith("trace-"))
        self.assertGreaterEqual(len(answer["citations"]), 1)

    def test_build_answer_warns_when_no_approved_citation(self):
        ks = [
            KnowledgeChunk(doc_id="d1", text="text a", source="呼吸内科SOP", version="v1", effective_date=date(2026,1,1), status="pending"),
        ]
        answer = build_answer("术后VTE护理路径", ks)
        self.assertIn("无法提供确定性建议", answer["answer"])

    def test_compute_metrics_fields(self):
        store = {
            "feedback": [{"type": "inaccurate"}],
            "knowledge": [{"status": "approved"}, {"status": "pending"}],
            "audit_logs": [{"action": "query", "timestamp": datetime.now(timezone.utc).isoformat(), "detail": {"client_id": "client-a"}}],
        }
        metrics = compute_metrics(store)
        self.assertIn("hit_rate", metrics)
        self.assertIn("p95_latency_ms", metrics)
        self.assertEqual(metrics["total_queries"], 1)
        self.assertEqual(metrics["weekly_active_clients"], 1)


    def test_build_answer_source_filter(self):
        ks = [
            KnowledgeChunk(doc_id="d1", text="text a", source="呼吸内科SOP", version="v1", effective_date=date(2026,1,1), status="approved"),
            KnowledgeChunk(doc_id="d2", text="text b", source="护理部SOP", version="v1", effective_date=date(2026,1,1), status="approved"),
        ]
        ans = build_answer("SOP", ks, source_filter="护理部SOP")
        self.assertEqual(ans["citations"][0].source, "护理部SOP")

    def test_search_knowledge_prefers_newer_effective_date(self):
        ks = [
            KnowledgeChunk(doc_id="d1", text="respiratory guide", source="呼吸内科SOP", version="v1", effective_date=date(2026, 1, 1), status="approved"),
            KnowledgeChunk(doc_id="d2", text="respiratory guide", source="呼吸内科SOP", version="v2", effective_date=date(2026, 2, 1), status="approved"),
        ]
        citations = search_knowledge(ks, "respiratory", source_filter="呼吸内科SOP")
        self.assertGreaterEqual(len(citations), 1)
        self.assertEqual(citations[0].version, "v2")

    def test_search_knowledge_prefers_higher_keyword_score(self):
        ks = [
            KnowledgeChunk(doc_id="d1", text="respiratory drug dose adjustment", source="呼吸内科SOP", version="v1", effective_date=date(2026, 1, 1), status="approved"),
            KnowledgeChunk(doc_id="d2", text="general nursing guidance", source="护理部SOP", version="v1", effective_date=date(2026, 2, 1), status="approved"),
        ]
        citations = search_knowledge(ks, "drug dose adjustment")
        self.assertGreaterEqual(len(citations), 1)
        self.assertEqual(citations[0].source, "呼吸内科SOP")

    def test_search_knowledge_uses_vector_similarity_for_ties(self):
        ks = [
            KnowledgeChunk(doc_id="d1", text="respiratory rescue plan", source="呼吸内科SOP", version="v1", effective_date=date(2026, 1, 1), status="approved"),
            KnowledgeChunk(doc_id="d2", text="cardiology rescue plan", source="心内科SOP", version="v1", effective_date=date(2026, 1, 1), status="approved"),
        ]
        citations = search_knowledge(ks, "respiratry resc plan")
        self.assertGreaterEqual(len(citations), 1)
        self.assertEqual(citations[0].source, "呼吸内科SOP")

    def test_generate_document_chunks(self):
        chunks = generate_document_chunks("guide.pdf", "呼吸内科SOP", "v1")
        self.assertGreaterEqual(len(chunks), 1)
        self.assertTrue(all(isinstance(c, str) and c for c in chunks))

    def test_archive_document(self):
        ks = []
        doc_id = ingest_document(ks, "guide.pdf", "呼吸内科SOP", "v1", date(2026, 1, 1))
        self.assertTrue(archive_document(ks, doc_id))
        self.assertEqual(ks[0].status, "archived")

    def test_delete_document_requires_archived_status(self):
        ks = []
        doc_id = ingest_document(ks, "guide.pdf", "呼吸内科SOP", "v1", date(2026, 1, 1))
        self.assertFalse(delete_document(ks, doc_id))
        self.assertTrue(archive_document(ks, doc_id))
        self.assertTrue(delete_document(ks, doc_id))

    def test_store_append(self):
        store = {}
        count = store_append(store, "feedback", {"id": 1})
        self.assertEqual(count, 1)
        self.assertEqual(len(store["feedback"]), 1)

    def test_ingest_and_review_status_lifecycle(self):
        ks = []
        doc_id = ingest_document(ks, "guide.pdf", "呼吸内科SOP", "v1", date(2026, 1, 1))
        self.assertEqual(ks[0].status, "pending")
        self.assertEqual(apply_review_action(ks, doc_id, "request_evidence"), "needs_evidence")
        self.assertEqual(ks[0].status, "needs_evidence")
        self.assertEqual(apply_review_action(ks, doc_id, "approve"), "approved")
        self.assertEqual(ks[0].status, "approved")
        self.assertEqual(apply_review_action(ks, doc_id, "rollback"), "pending")
        self.assertEqual(ks[0].status, "pending")


if __name__ == "__main__":
    unittest.main()
