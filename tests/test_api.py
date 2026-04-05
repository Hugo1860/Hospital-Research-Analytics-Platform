import pytest
import sys
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

import app.main as main_module
from app.main import app

client = TestClient(app)
API_HEADERS = {"x-api-key": "demo-key"}
ADMIN_HEADERS = {"x-api-key": "demo-key", "x-role": "admin"}
REVIEWER_HEADERS = {"x-api-key": "demo-key", "x-role": "reviewer"}
UPLOADER_HEADERS = {"x-api-key": "demo-key", "x-role": "uploader"}


def test_health():
    resp = client.get('/health')
    assert resp.status_code == 200
    assert resp.json()['status'] == 'ok'


def test_healthz():
    resp = client.get('/healthz')
    assert resp.status_code == 200
    body = resp.json()
    assert body['status'] == 'ok'
    assert 'knowledge_count' in body
    assert 'dependencies' in body
    assert isinstance(body['dependencies'].get('fastapi'), bool)
    assert isinstance(body['dependencies'].get('uvicorn'), bool)
    assert isinstance(body['security'].get('allow_demo_api_key'), bool)
    assert 'runtime' in body
    assert isinstance(body['runtime'].get('python_version'), str)


def test_api_key_demo_disabled_returns_503(monkeypatch):
    monkeypatch.setattr(main_module, "ALLOW_DEMO_API_KEY", False)
    monkeypatch.setattr(main_module, "API_KEY", "demo-key")
    resp = client.get('/api/v1/knowledge', headers=API_HEADERS)
    assert resp.status_code == 503


@pytest.mark.parametrize(
    "raw,default,expected",
    [
        ("true", False, True),
        ("YES", False, True),
        ("1", False, True),
        ("false", True, False),
        ("Off", True, False),
        ("0", True, False),
        ("unexpected", True, True),
        ("unexpected", False, False),
        (None, True, True),
        (None, False, False),
    ],
)
def test_parse_env_bool(raw, default, expected):
    assert main_module.parse_env_bool(raw, default=default) is expected


def test_api_keys_match_helper():
    assert main_module.api_keys_match("demo-key", "demo-key") is True
    assert main_module.api_keys_match("wrong-key", "demo-key") is False
    assert main_module.api_keys_match(None, "demo-key") is False


def test_query_endpoint():
    resp = client.post('/api/v1/query', json={"query": "术后VTE护理路径", "user_role": "nurse"}, headers=API_HEADERS)
    assert resp.status_code == 200
    body = resp.json()
    assert body['trace_id']
    assert body['citations']


def test_query_persists_store(monkeypatch):
    called = {"count": 0}

    def _fake_save_store(*_args, **_kwargs):
        called["count"] += 1

    monkeypatch.setattr(main_module, "save_store", _fake_save_store)
    resp = client.post('/api/v1/query', json={"query": "persist me", "user_role": "doctor"}, headers=API_HEADERS)
    assert resp.status_code == 200
    assert called["count"] >= 1


def test_query_rejects_empty_query():
    resp = client.post('/api/v1/query', json={"query": "", "user_role": "doctor"}, headers=API_HEADERS)
    assert resp.status_code == 422


def test_query_rejects_overlong_client_id():
    headers = dict(API_HEADERS)
    headers["x-client-id"] = "x" * 65
    resp = client.post('/api/v1/query', json={"query": "cid", "user_role": "doctor"}, headers=headers)
    assert resp.status_code == 400


def test_feedback_endpoint():
    resp = client.post('/api/v1/feedback', json={"trace_id": "trace-demo-001", "type": "inaccurate"}, headers=API_HEADERS)
    assert resp.status_code == 200
    assert resp.json()['status'] == 'accepted'


def test_feedback_rejects_overlong_client_id():
    headers = dict(API_HEADERS)
    headers["x-client-id"] = "x" * 65
    resp = client.post('/api/v1/feedback', json={"trace_id": "trace-demo-001", "type": "inaccurate"}, headers=headers)
    assert resp.status_code == 400


def test_feedback_rejects_empty_trace_id():
    resp = client.post('/api/v1/feedback', json={"trace_id": "", "type": "inaccurate"}, headers=API_HEADERS)
    assert resp.status_code == 422


def test_feedback_rejects_overlong_comment():
    resp = client.post(
        '/api/v1/feedback',
        json={"trace_id": "trace-oversize", "type": "inaccurate", "comment": "x" * 1001},
        headers=API_HEADERS,
    )
    assert resp.status_code == 422


def test_feedback_logs_endpoint():
    _ = client.post('/api/v1/feedback', json={"trace_id": "trace-feedback-1", "type": "inaccurate", "comment": "patient-specific note"}, headers=API_HEADERS)
    _ = client.post('/api/v1/feedback', json={"trace_id": "trace-feedback-2", "type": "outdated"}, headers=API_HEADERS)

    ok = client.get('/api/v1/feedback/logs?limit=1&offset=0', headers=REVIEWER_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body['limit'] == 1
    assert body['offset'] == 0
    assert body['count'] >= 2
    assert len(body['items']) == 1

    filtered = client.get('/api/v1/feedback/logs?trace_id=trace-feedback-1', headers=REVIEWER_HEADERS)
    assert filtered.status_code == 200
    assert all(item['trace_id'] == 'trace-feedback-1' for item in filtered.json()['items'])

    by_type = client.get('/api/v1/feedback/logs?feedback_type=outdated', headers=REVIEWER_HEADERS)
    assert by_type.status_code == 200
    assert all(item['type'] == 'outdated' for item in by_type.json()['items'])
    masked = client.get('/api/v1/feedback/logs?trace_id=trace-feedback-1', headers=REVIEWER_HEADERS)
    assert masked.status_code == 200
    assert all(item.get('comment') == '***' for item in masked.json()['items'] if item.get('comment') is not None)

    admin_view = client.get('/api/v1/feedback/logs?trace_id=trace-feedback-1', headers=ADMIN_HEADERS)
    assert admin_view.status_code == 200
    assert any(item.get('comment') == 'patient-specific note' for item in admin_view.json()['items'])

    bad = client.get('/api/v1/feedback/logs?feedback_type=typo', headers=REVIEWER_HEADERS)
    assert bad.status_code == 400

    forbidden = client.get('/api/v1/feedback/logs', headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403


def test_feedback_stats_endpoint():
    _ = client.post('/api/v1/feedback', json={"trace_id": "trace-fs-1", "type": "inaccurate"}, headers=API_HEADERS)
    _ = client.post('/api/v1/feedback', json={"trace_id": "trace-fs-2", "type": "outdated"}, headers=API_HEADERS)
    ok = client.get('/api/v1/feedback/stats', headers=REVIEWER_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body['count'] >= 2
    assert body['types'].get('inaccurate', 0) >= 1
    assert body['trace_filter'] is None

    filtered = client.get('/api/v1/feedback/stats?trace_id=trace-fs-1', headers=REVIEWER_HEADERS)
    assert filtered.status_code == 200
    fbody = filtered.json()
    assert fbody['trace_filter'] == 'trace-fs-1'
    assert fbody['count'] >= 1

    forbidden = client.get('/api/v1/feedback/stats', headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403


def test_feedback_status_update_endpoint():
    _ = client.post('/api/v1/feedback', json={"trace_id": "trace-status-1", "type": "outdated"}, headers=API_HEADERS)
    update = client.post('/api/v1/feedback/status', json={"trace_id": "trace-status-1", "status": "resolved"}, headers=REVIEWER_HEADERS)
    assert update.status_code == 200
    assert update.json()['updated'] >= 1
    assert update.json()['feedback_status'] == 'resolved'

    logs = client.get('/api/v1/feedback/logs?trace_id=trace-status-1', headers=REVIEWER_HEADERS)
    assert logs.status_code == 200
    assert all(item.get('status') == 'resolved' for item in logs.json()['items'])

    missing = client.post('/api/v1/feedback/status', json={"trace_id": "trace-not-exist", "status": "resolved"}, headers=REVIEWER_HEADERS)
    assert missing.status_code == 404

    forbidden = client.post('/api/v1/feedback/status', json={"trace_id": "trace-status-1", "status": "resolved"}, headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403


def test_metrics_endpoint():
    _ = client.post('/api/v1/feedback', json={"trace_id": "trace-demo-003", "type": "inaccurate"}, headers=API_HEADERS)
    resp = client.get('/api/v1/metrics/overview', headers=API_HEADERS)
    assert resp.status_code == 200
    body = resp.json()
    assert 'hit_rate' in body
    assert 'total_feedback' in body
    assert body['total_feedback'] >= 1


def test_weekly_report_endpoint():
    _ = client.post('/api/v1/query', json={"query": "weekly-report-1", "user_role": "doctor"}, headers=API_HEADERS)
    _ = client.post('/api/v1/feedback', json={"trace_id": "trace-weekly-report", "type": "no_citation"}, headers=API_HEADERS)

    ok = client.get('/api/v1/reports/weekly?days=7&format=json', headers=REVIEWER_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body['format'] == 'json'
    assert body['days'] == 7
    assert body['requested_days'] == 7
    assert 'metrics' in body
    assert 'query_count' in body['metrics']

    md = client.get('/api/v1/reports/weekly?days=7&format=markdown', headers=REVIEWER_HEADERS)
    assert md.status_code == 200
    mbody = md.json()
    assert mbody['format'] == 'markdown'
    assert '# 试点周报（自动生成）' in mbody['report']

    clamp = client.get('/api/v1/reports/weekly?days=999&format=json', headers=REVIEWER_HEADERS)
    assert clamp.status_code == 200
    assert clamp.json()['days'] == 90
    assert clamp.json()['requested_days'] == 999

    anchored = client.get('/api/v1/reports/weekly?days=7&format=json&now=2026-03-31T00:00:00+00:00', headers=REVIEWER_HEADERS)
    assert anchored.status_code == 200
    abody = anchored.json()
    assert abody['now'] == '2026-03-31T00:00:00+00:00'
    assert abody['metrics']['window_end'].startswith('2026-03-31T00:00:00')

    naive = client.get('/api/v1/reports/weekly?days=7&format=json&now=2026-03-31T00:00:00', headers=REVIEWER_HEADERS)
    assert naive.status_code == 200
    nbody = naive.json()
    assert nbody['now'] == '2026-03-31T00:00:00+00:00'
    assert nbody['metrics']['window_end'].startswith('2026-03-31T00:00:00')

    bad_now = client.get('/api/v1/reports/weekly?days=7&format=json&now=not-a-date', headers=REVIEWER_HEADERS)
    assert bad_now.status_code == 400

    forbidden = client.get('/api/v1/reports/weekly?days=7&format=json', headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403

    trend = client.get('/api/v1/metrics/trend?limit=50&action=report_weekly', headers=REVIEWER_HEADERS)
    assert trend.status_code == 200
    tbody = trend.json()
    assert tbody['action_filter'] == 'report_weekly'
    assert tbody['actions'].get('report_weekly', 0) >= 1


def test_query_stats_endpoint():
    _ = client.post('/api/v1/query', json={"query": "dose for stats", "user_role": "doctor"}, headers=API_HEADERS)
    _ = client.post('/api/v1/query', json={"query": "source stats", "user_role": "doctor", "source": "呼吸内科SOP"}, headers=API_HEADERS)
    ok = client.get('/api/v1/query/stats', headers=REVIEWER_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body['count'] >= 1
    assert body['risk_levels'].get('high', 0) >= 1
    assert body['source_filter'] is None

    filtered = client.get('/api/v1/query/stats?source=呼吸内科SOP', headers=REVIEWER_HEADERS)
    assert filtered.status_code == 200
    fbody = filtered.json()
    assert fbody['source_filter'] == '呼吸内科SOP'

    forbidden = client.get('/api/v1/query/stats', headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403


def test_query_source_stats_endpoint():
    _ = client.post('/api/v1/query', json={"query": "source-dist", "user_role": "doctor", "source": "呼吸内科SOP"}, headers=API_HEADERS)
    _ = client.post('/api/v1/query', json={"query": "source-dist-default", "user_role": "doctor"}, headers=API_HEADERS)

    ok = client.get('/api/v1/query/sources', headers=REVIEWER_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body['count'] >= 2
    assert body['sources'].get('呼吸内科SOP', 0) >= 1

    forbidden = client.get('/api/v1/query/sources', headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403


def test_query_risk_levels_endpoint():
    _ = client.post('/api/v1/query', json={"query": "dose risk-level", "user_role": "doctor"}, headers=API_HEADERS)

    ok = client.get('/api/v1/query/risk-levels', headers=REVIEWER_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body['count'] >= 1
    assert 'high' in body['risk_levels']
    assert body['risk_levels'] == sorted(body['risk_levels'])

    forbidden = client.get('/api/v1/query/risk-levels', headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403


def test_query_traces_endpoint():
    high = client.post('/api/v1/query', json={"query": "dose trace", "user_role": "doctor", "source": "呼吸内科SOP"}, headers=API_HEADERS)
    assert high.status_code == 200
    trace_id = high.json()['trace_id']

    ok = client.get('/api/v1/query/traces?limit=5&offset=0&source=呼吸内科SOP&risk_level=high', headers=REVIEWER_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body['count'] >= 1
    assert body['limit'] == 5
    assert body['offset'] == 0
    assert any(item['trace_id'] == trace_id for item in body['items'])
    assert all(item['risk_level'] == 'high' for item in body['items'])

    forbidden = client.get('/api/v1/query/traces', headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403

    bad = client.get('/api/v1/query/traces?risk_level=critical', headers=REVIEWER_HEADERS)
    assert bad.status_code == 400


def test_query_trace_detail_endpoint():
    q = client.post('/api/v1/query', json={"query": "trace detail", "user_role": "doctor"}, headers=API_HEADERS)
    assert q.status_code == 200
    trace_id = q.json()['trace_id']

    ok = client.get(f'/api/v1/query/traces/{trace_id}', headers=REVIEWER_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body['status'] == 'ok'
    assert body['item']['trace_id'] == trace_id

    miss = client.get('/api/v1/query/traces/not-exist', headers=REVIEWER_HEADERS)
    assert miss.status_code == 404

    forbidden = client.get(f'/api/v1/query/traces/{trace_id}', headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403


def test_query_trace_stats_endpoint():
    _ = client.post('/api/v1/query', json={"query": "trace stats hi", "user_role": "doctor", "source": "呼吸内科SOP"}, headers=API_HEADERS)
    ok = client.get('/api/v1/query/stats/traces?source=呼吸内科SOP&risk_level=high', headers=REVIEWER_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body['count'] >= 1
    assert body['source_filter'] == '呼吸内科SOP'
    assert body['risk_filter'] == 'high'

    forbidden = client.get('/api/v1/query/stats/traces', headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403

    bad = client.get('/api/v1/query/stats/traces?risk_level=critical', headers=REVIEWER_HEADERS)
    assert bad.status_code == 400


def test_upload_and_review_approve():
    files = {"file": ("respiratory-guide.txt", b"sample", "text/plain")}
    data = {"source": "呼吸内科SOP", "version": "v1", "effective_date": "2026-01-01"}
    upload_resp = client.post('/api/v1/docs/upload', files=files, data=data, headers=UPLOADER_HEADERS)
    assert upload_resp.status_code == 200
    assert upload_resp.json()['chunk_count'] >= 1
    doc_id = upload_resp.json()['doc_id']

    review_resp = client.post('/api/v1/review/approve', headers=REVIEWER_HEADERS, json={
        "target_id": doc_id,
        "reviewer": "medical-chief",
        "action": "approve"
    })
    assert review_resp.status_code == 200
    assert review_resp.json()['review_status'] == 'approved'

    query_resp = client.post('/api/v1/query', json={"query": "呼吸内科SOP", "user_role": "doctor"}, headers=API_HEADERS)
    assert query_resp.status_code == 200
    assert query_resp.json()['citations'][0]['source'] == "呼吸内科SOP"


def test_upload_rejects_unsupported_extension():
    files = {"file": ("malware.exe", b"bin", "application/octet-stream")}
    data = {"source": "呼吸内科SOP", "version": "v1", "effective_date": "2026-01-01"}
    upload_resp = client.post('/api/v1/docs/upload', files=files, data=data, headers=UPLOADER_HEADERS)
    assert upload_resp.status_code == 400


def test_upload_accepts_uppercase_extension():
    files = {"file": ("guide.PDF", b"%PDF-1.4", "application/pdf")}
    data = {"source": "呼吸内科SOP", "version": "v1", "effective_date": "2026-01-01"}
    upload_resp = client.post('/api/v1/docs/upload', files=files, data=data, headers=UPLOADER_HEADERS)
    assert upload_resp.status_code == 200


def test_upload_rejects_overlong_source():
    files = {"file": ("valid.txt", b"sample", "text/plain")}
    data = {"source": "S" * 101, "version": "v1", "effective_date": "2026-01-01"}
    upload_resp = client.post('/api/v1/docs/upload', files=files, data=data, headers=UPLOADER_HEADERS)
    assert upload_resp.status_code == 422


def test_upload_rejects_overlong_version():
    files = {"file": ("valid.txt", b"sample", "text/plain")}
    data = {"source": "呼吸内科SOP", "version": "v" * 51, "effective_date": "2026-01-01"}
    upload_resp = client.post('/api/v1/docs/upload', files=files, data=data, headers=UPLOADER_HEADERS)
    assert upload_resp.status_code == 422


def test_upload_rejects_empty_version():
    files = {"file": ("valid.txt", b"sample", "text/plain")}
    data = {"source": "呼吸内科SOP", "version": "", "effective_date": "2026-01-01"}
    upload_resp = client.post('/api/v1/docs/upload', files=files, data=data, headers=UPLOADER_HEADERS)
    assert upload_resp.status_code == 422


def test_review_rollback_action():
    files = {"file": ("rollback-guide.txt", b"sample", "text/plain")}
    data = {"source": "呼吸内科SOP", "version": "v1", "effective_date": "2026-01-01"}
    upload_resp = client.post('/api/v1/docs/upload', files=files, data=data, headers=UPLOADER_HEADERS)
    assert upload_resp.status_code == 200
    doc_id = upload_resp.json()['doc_id']

    approve = client.post('/api/v1/review/approve', headers=REVIEWER_HEADERS, json={
        "target_id": doc_id,
        "reviewer": "medical-chief",
        "action": "approve",
    })
    assert approve.status_code == 200
    assert approve.json()['review_status'] == 'approved'

    rollback = client.post('/api/v1/review/approve', headers=REVIEWER_HEADERS, json={
        "target_id": doc_id,
        "reviewer": "medical-chief",
        "action": "rollback",
    })
    assert rollback.status_code == 200
    assert rollback.json()['review_status'] == 'pending'

    detail = client.get(f'/api/v1/docs/{doc_id}', headers=REVIEWER_HEADERS)
    assert detail.status_code == 200
    assert detail.json()['item']['status'] == 'pending'


def test_rejected_doc_not_used_for_citation():
    files = {"file": ("draft.txt", b"sample", "text/plain")}
    data = {"source": "草案制度", "version": "v0", "effective_date": "2026-01-01"}
    upload_resp = client.post('/api/v1/docs/upload', files=files, data=data, headers=ADMIN_HEADERS)
    doc_id = upload_resp.json()['doc_id']

    review_resp = client.post('/api/v1/review/approve', headers=ADMIN_HEADERS, json={
        "target_id": doc_id,
        "reviewer": "medical-chief",
        "action": "reject"
    })
    assert review_resp.status_code == 200
    assert review_resp.json()['review_status'] == 'rejected'

    query_resp = client.post('/api/v1/query', json={"query": "草案制度", "user_role": "doctor"}, headers=API_HEADERS)
    assert query_resp.status_code == 200
    assert query_resp.json()['citations'][0]['source'] != "草案制度"


def test_admin_reset():
    resp = client.post('/api/v1/admin/reset', headers=ADMIN_HEADERS)
    assert resp.status_code == 200
    assert resp.json()['status'] == 'reset'

    knowledge_resp = client.get('/api/v1/knowledge', headers=API_HEADERS)
    assert knowledge_resp.status_code == 200
    assert knowledge_resp.json()['count'] == 0


def test_protected_endpoints_require_api_key():
    query_resp = client.post('/api/v1/query', json={"query": "missing-key", "user_role": "doctor"})
    assert query_resp.status_code == 401

    feedback_resp = client.post('/api/v1/feedback', json={"trace_id": "trace-missing-key", "type": "inaccurate"})
    assert feedback_resp.status_code == 401

    invalid_key_resp = client.post(
        '/api/v1/query',
        headers={"x-api-key": "invalid"},
        json={"query": "bad-key", "user_role": "doctor"},
    )
    assert invalid_key_resp.status_code == 401

    metrics_resp = client.get('/api/v1/metrics/overview')
    assert metrics_resp.status_code == 401

    knowledge_resp = client.get('/api/v1/knowledge')
    assert knowledge_resp.status_code == 401

    files = {"file": ("noauth.txt", b"sample", "text/plain")}
    data = {"source": "呼吸内科SOP", "version": "v1", "effective_date": "2026-01-01"}
    upload_resp = client.post('/api/v1/docs/upload', files=files, data=data)
    assert upload_resp.status_code == 401

    review_resp = client.post('/api/v1/review/approve', json={
        "target_id": "doc-x",
        "reviewer": "medical-chief",
        "action": "approve"
    })
    assert review_resp.status_code == 401

    reset_resp = client.post('/api/v1/admin/reset')
    assert reset_resp.status_code == 401


def test_audit_log_endpoint():
    _ = client.post('/api/v1/feedback', json={"trace_id": "trace-demo-002", "type": "outdated"}, headers=API_HEADERS)
    audit_resp = client.get('/api/v1/audit', headers=ADMIN_HEADERS)
    assert audit_resp.status_code == 200
    body = audit_resp.json()
    assert body['count'] >= 1
    assert body['limit'] == 100
    assert body['offset'] == 0


def test_audit_log_filter():
    _ = client.post('/api/v1/query', json={"query": "呼吸内科SOP", "user_role": "doctor"}, headers=API_HEADERS)
    resp = client.get('/api/v1/audit?action=query&limit=10', headers=ADMIN_HEADERS)
    assert resp.status_code == 200
    data = resp.json()
    assert data['count'] >= 1
    assert all(item['action'] == 'query' for item in data['items'])


def test_audit_log_offset_pagination():
    _ = client.post('/api/v1/query', json={"query": "offset-1", "user_role": "doctor"}, headers=API_HEADERS)
    _ = client.post('/api/v1/query', json={"query": "offset-2", "user_role": "doctor"}, headers=API_HEADERS)
    _ = client.post('/api/v1/query', json={"query": "offset-3", "user_role": "doctor"}, headers=API_HEADERS)

    first = client.get('/api/v1/audit?action=query&limit=2&offset=0', headers=ADMIN_HEADERS)
    second = client.get('/api/v1/audit?action=query&limit=2&offset=2', headers=ADMIN_HEADERS)
    assert first.status_code == 200
    assert second.status_code == 200

    first_items = first.json()['items']
    second_items = second.json()['items']
    assert first.json()['limit'] == 2
    assert first.json()['offset'] == 0
    assert second.json()['limit'] == 2
    assert second.json()['offset'] == 2
    assert len(first_items) <= 2
    assert len(second_items) <= 2
    if len(first_items) >= 2:
        assert first_items[0]['timestamp'] >= first_items[1]['timestamp']
    if first_items and second_items:
        assert first_items[0]['id'] != second_items[0]['id']


def test_review_missing_doc_returns_404():
    resp = client.post('/api/v1/review/approve', headers=ADMIN_HEADERS, json={
        "target_id": "doc-not-exist",
        "reviewer": "medical-chief",
        "action": "approve"
    })
    assert resp.status_code == 404


def test_review_rejects_empty_target_id():
    resp = client.post('/api/v1/review/approve', headers=ADMIN_HEADERS, json={
        "target_id": "",
        "reviewer": "medical-chief",
        "action": "approve"
    })
    assert resp.status_code == 422


def test_review_rejects_missing_action():
    resp = client.post('/api/v1/review/approve', headers=ADMIN_HEADERS, json={
        "target_id": "doc-any",
        "reviewer": "medical-chief",
    })
    assert resp.status_code == 422


def test_get_doc_endpoint():
    files = {"file": ("respiratory-guide-2.txt", b"sample", "text/plain")}
    data = {"source": "呼吸内科SOP", "version": "v2", "effective_date": "2026-02-01"}
    upload_resp = client.post('/api/v1/docs/upload', files=files, data=data, headers=ADMIN_HEADERS)
    doc_id = upload_resp.json()['doc_id']

    doc_resp = client.get(f'/api/v1/docs/{doc_id}', headers=ADMIN_HEADERS)
    assert doc_resp.status_code == 200
    assert doc_resp.json()['item']['doc_id'] == doc_id


def test_rbac_forbidden_on_reset_for_reviewer():
    resp = client.post('/api/v1/admin/reset', headers=REVIEWER_HEADERS)
    assert resp.status_code == 403


def test_rbac_allows_reviewer_audit():
    resp = client.get('/api/v1/audit', headers=REVIEWER_HEADERS)
    assert resp.status_code == 200


def test_list_docs_with_filters():
    files = {"file": ("filter-doc.txt", b"sample", "text/plain")}
    data = {"source": "护理部SOP", "version": "v1", "effective_date": "2026-03-01"}
    up = client.post('/api/v1/docs/upload', files=files, data=data, headers=ADMIN_HEADERS)
    doc_id = up.json()['doc_id']

    _ = client.post('/api/v1/review/approve', headers=ADMIN_HEADERS, json={
        "target_id": doc_id,
        "reviewer": "medical-chief",
        "action": "approve"
    })

    resp = client.get('/api/v1/docs?status=approved&source=护理部SOP&limit=10&offset=0', headers=ADMIN_HEADERS)
    assert resp.status_code == 200
    body = resp.json()
    assert body['count'] >= 1
    assert body['limit'] == 10
    assert body['offset'] == 0
    assert any(item['doc_id'] == doc_id for item in body['items'])


def test_docs_stats_endpoint():
    files = {"file": ("docs-stats.txt", b"sample", "text/plain")}
    data = {"source": "文档统计SOP", "version": "v1", "effective_date": "2026-03-11"}
    up = client.post('/api/v1/docs/upload', files=files, data=data, headers=ADMIN_HEADERS)
    doc_id = up.json()['doc_id']
    _ = client.post('/api/v1/review/approve', headers=ADMIN_HEADERS, json={
        "target_id": doc_id,
        "reviewer": "medical-chief",
        "action": "approve"
    })

    ok = client.get('/api/v1/stats/docs', headers=REVIEWER_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body['count'] >= 1
    assert body['statuses'].get('approved', 0) >= 1
    assert body['sources'].get('文档统计SOP', 0) >= 1

    forbidden = client.get('/api/v1/stats/docs', headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403


def test_list_reviews_endpoint():
    resp = client.get('/api/v1/reviews?limit=20&offset=0', headers=ADMIN_HEADERS)
    assert resp.status_code == 200
    body = resp.json()
    assert 'count' in body
    assert body['limit'] == 20
    assert body['offset'] == 0


def test_list_reviews_forbidden_for_uploader():
    resp = client.get('/api/v1/reviews?limit=20', headers=UPLOADER_HEADERS)
    assert resp.status_code == 403


def test_get_reviews_by_target():
    files = {"file": ("review-target.txt", b"sample", "text/plain")}
    data = {"source": "按目标查询SOP", "version": "v1", "effective_date": "2026-03-10"}
    up = client.post('/api/v1/docs/upload', files=files, data=data, headers=ADMIN_HEADERS)
    doc_id = up.json()['doc_id']
    _ = client.post('/api/v1/review/approve', headers=ADMIN_HEADERS, json={
        "target_id": doc_id,
        "reviewer": "medical-chief",
        "action": "approve"
    })

    ok = client.get(f'/api/v1/reviews/{doc_id}?limit=5&offset=0', headers=ADMIN_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body['count'] >= 1
    assert body['limit'] == 5
    assert body['offset'] == 0
    assert all(item['target_id'] == doc_id for item in body['items'])

    forbidden = client.get(f'/api/v1/reviews/{doc_id}', headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403


def test_review_stats_endpoint():
    files = {"file": ("review-stats.txt", b"sample", "text/plain")}
    data = {"source": "审核统计SOP", "version": "v1", "effective_date": "2026-03-12"}
    up = client.post('/api/v1/docs/upload', files=files, data=data, headers=ADMIN_HEADERS)
    doc_id = up.json()['doc_id']
    _ = client.post('/api/v1/review/approve', headers=ADMIN_HEADERS, json={
        "target_id": doc_id,
        "reviewer": "medical-chief",
        "action": "approve"
    })

    ok = client.get('/api/v1/reviews/stats', headers=ADMIN_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body['count'] >= 1
    assert body['actions'].get('approve', 0) >= 1

    forbidden = client.get('/api/v1/reviews/stats', headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403


def test_query_rate_limit():
    # Trigger a tiny client bucket burst by using a unique client id
    headers = {"x-client-id": "burst-client", "x-api-key": "demo-key"}
    # 60 allowed in current limiter settings
    for _ in range(60):
        r = client.post('/api/v1/query', headers=headers, json={"query": "test", "user_role": "doctor"})
        assert r.status_code == 200
    blocked = client.post('/api/v1/query', headers=headers, json={"query": "test", "user_role": "doctor"})
    assert blocked.status_code == 429


def test_system_config_admin_only():
    ok = client.get('/api/v1/system/config', headers=ADMIN_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body['api_version']
    assert body['query_rate_limit']['max_requests'] == 60
    assert 'store_buckets' in body
    assert 'audit_logs' in body['store_buckets']
    assert isinstance(body['allow_demo_api_key'], bool)
    assert 'dependencies' in body
    assert isinstance(body['dependencies'].get('fastapi'), bool)

    forbidden = client.get('/api/v1/system/config', headers=REVIEWER_HEADERS)
    assert forbidden.status_code == 403


def test_system_dependencies_admin_only():
    ok = client.get('/api/v1/system/dependencies', headers=ADMIN_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body['count'] >= 1
    assert 'fastapi' in body['dependencies']
    assert 'installed' in body['dependencies']['fastapi']

    forbidden = client.get('/api/v1/system/dependencies', headers=REVIEWER_HEADERS)
    assert forbidden.status_code == 403


def test_system_capabilities_endpoint():
    reviewer = client.get('/api/v1/system/capabilities', headers=REVIEWER_HEADERS)
    assert reviewer.status_code == 200
    rbody = reviewer.json()
    assert rbody["role"] == "reviewer"
    assert "audit" in rbody["permissions"]
    assert "reports" in rbody["sections"]

    uploader = client.get('/api/v1/system/capabilities', headers=UPLOADER_HEADERS)
    assert uploader.status_code == 200
    ubody = uploader.json()
    assert ubody["role"] == "uploader"
    assert "review" not in ubody["permissions"]
    assert "audit" not in ubody["permissions"]
    assert "audit" not in ubody["sections"]

    bad_key = client.get('/api/v1/system/capabilities')
    assert bad_key.status_code == 401


def test_system_package_admin_only(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "BASE_DIR", tmp_path)
    (tmp_path / "docs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "docs" / "readme.txt").write_text("x", encoding="utf-8")

    ok = client.get('/api/v1/system/package?format=zip&exclude=*.txt', headers=ADMIN_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body["format"] == "zip"
    assert body["exclude"] == ["*.txt"]
    assert body["sha256"]
    assert body["size_bytes"] > 0
    assert body["output"].endswith(".zip")

    trend = client.get('/api/v1/metrics/trend?limit=50&action=package_project', headers=REVIEWER_HEADERS)
    assert trend.status_code == 200
    assert trend.json()['actions'].get('package_project', 0) >= 1

    forbidden = client.get('/api/v1/system/package?format=zip', headers=REVIEWER_HEADERS)
    assert forbidden.status_code == 403


def test_system_package_preview_admin_only(tmp_path, monkeypatch):
    monkeypatch.setattr(main_module, "BASE_DIR", tmp_path)
    (tmp_path / "docs").mkdir(parents=True, exist_ok=True)
    (tmp_path / "docs" / "keep.md").write_text("a", encoding="utf-8")
    (tmp_path / "docs" / "skip.log").write_text("b", encoding="utf-8")

    ok = client.get('/api/v1/system/package/preview?exclude=*.log&sample_limit=1', headers=ADMIN_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body["sample_limit"] == 1
    assert body["files"] >= 1
    assert body["total_bytes"] >= 1
    assert body["exclude"] == ["*.log"]
    assert len(body["sample"]) == 1
    assert all(not item.endswith(".log") for item in body["sample"])

    trend = client.get('/api/v1/metrics/trend?limit=50&action=package_preview', headers=REVIEWER_HEADERS)
    assert trend.status_code == 200
    assert trend.json()['actions'].get('package_preview', 0) >= 1

    forbidden = client.get('/api/v1/system/package/preview', headers=REVIEWER_HEADERS)
    assert forbidden.status_code == 403


def test_system_integrity_admin_only(monkeypatch):
    ok = client.get('/api/v1/system/integrity', headers=ADMIN_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body["status"] in {"ok", "degraded"}
    assert body["severity"] in {"none", "warning", "critical"}
    assert "T" in body["checked_at"]
    assert isinstance(body["issues"], list)
    assert isinstance(body["remediations"], list)
    assert isinstance(body["checks"], dict)
    assert isinstance(body["checks"].get("dependencies_ready"), bool)
    assert "dependencies" in body
    assert isinstance(body["dependencies"].get("fastapi"), bool)

    trend = client.get('/api/v1/metrics/trend?limit=50&action=integrity_check', headers=REVIEWER_HEADERS)
    assert trend.status_code == 200
    assert trend.json()['actions'].get('integrity_check', 0) >= 1

    forbidden = client.get('/api/v1/system/integrity', headers=REVIEWER_HEADERS)
    assert forbidden.status_code == 403


def test_system_backlog_progress_endpoint():
    ok = client.get('/api/v1/system/backlog', headers=REVIEWER_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body['items'] >= 1
    assert body['counts'].get('DONE', 0) >= 1
    assert body['items'] == sum(body['counts'].values())
    assert 0.0 <= body['completion_rate'] <= 1.0
    assert body['completion_rate'] == round(body['counts']['DONE'] / body['items'], 4)
    assert 0.0 <= body['weighted_progress'] <= 1.0
    assert body['weighted_progress'] == round((body['counts']['DONE'] + 0.5 * body['counts']['PARTIAL']) / body['items'], 4)
    assert isinstance(body.get('generated_at'), str) and "T" in body['generated_at']
    generated_at = datetime.fromisoformat(body['generated_at'])
    assert generated_at.tzinfo is not None
    assert body['path'].endswith('docs/implementation-backlog.csv')
    assert Path(body['path']).is_absolute()
    with open(ROOT / "docs" / "implementation-backlog.csv", "r", encoding="utf-8") as f:
        expected_items = max(0, len(f.readlines()) - 1)
    assert body['items'] == expected_items

    forbidden = client.get('/api/v1/system/backlog', headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403


def test_system_backlog_unknown_status_falls_back_to_todo(tmp_path, monkeypatch):
    backlog = tmp_path / "implementation-backlog.csv"
    backlog.write_text(
        "epic,story,status\n"
        "E1,S1,DONE\n"
        "E1,S2,UNKNOWN\n"
        "E1,S3,\n"
        ",,\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("app.main.BACKLOG_PATH", backlog)

    ok = client.get('/api/v1/system/backlog', headers=REVIEWER_HEADERS)
    assert ok.status_code == 200
    body = ok.json()

    assert body["items"] == 3
    assert body["counts"]["DONE"] == 1
    assert body["counts"]["PARTIAL"] == 0
    assert body["counts"]["TODO"] == 2
    assert body["items"] == sum(body["counts"].values())


def test_query_with_source_filter():
    files = {"file": ("src-filter.txt", b"sample", "text/plain")}
    data = {"source": "源过滤SOP", "version": "v1", "effective_date": "2026-03-15"}
    up = client.post('/api/v1/docs/upload', files=files, data=data, headers=ADMIN_HEADERS)
    doc_id = up.json()['doc_id']
    _ = client.post('/api/v1/review/approve', headers=ADMIN_HEADERS, json={
        "target_id": doc_id,
        "reviewer": "medical-chief",
        "action": "approve"
    })

    r = client.post('/api/v1/query', json={"query": "SOP", "user_role": "doctor", "source": "源过滤SOP"}, headers=API_HEADERS)
    assert r.status_code == 200
    assert r.json()['citations'][0]['source'] == "源过滤SOP"


def test_query_rejects_empty_source_filter():
    r = client.post('/api/v1/query', json={"query": "SOP", "user_role": "doctor", "source": ""}, headers=API_HEADERS)
    assert r.status_code == 422


def test_archive_doc_endpoint():
    files = {"file": ("archive-doc.txt", b"sample", "text/plain")}
    data = {"source": "归档SOP", "version": "v1", "effective_date": "2026-03-20"}
    up = client.post('/api/v1/docs/upload', files=files, data=data, headers=ADMIN_HEADERS)
    doc_id = up.json()['doc_id']

    ar = client.post(f'/api/v1/docs/{doc_id}/archive', headers=REVIEWER_HEADERS)
    assert ar.status_code == 200
    assert ar.json()['status'] == 'archived'

    doc = client.get(f'/api/v1/docs/{doc_id}', headers=ADMIN_HEADERS)
    assert doc.status_code == 200
    assert doc.json()['item']['status'] == 'archived'


def test_purge_audit_admin_only():
    _ = client.post('/api/v1/query', json={"query": "audit purge test", "user_role": "doctor"}, headers=API_HEADERS)
    _ = client.post('/api/v1/query', json={"query": "audit purge test2", "user_role": "doctor"}, headers=API_HEADERS)

    forbidden = client.post('/api/v1/audit/purge?keep=1', headers=REVIEWER_HEADERS)
    assert forbidden.status_code == 403

    ok = client.post('/api/v1/audit/purge?keep=1', headers=ADMIN_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body['after'] <= 1


def test_delete_archived_doc_admin_only():
    files = {"file": ("delete-doc.txt", b"sample", "text/plain")}
    data = {"source": "删除SOP", "version": "v1", "effective_date": "2026-03-21"}
    up = client.post('/api/v1/docs/upload', files=files, data=data, headers=ADMIN_HEADERS)
    doc_id = up.json()['doc_id']

    # cannot delete non-archived doc
    bad = client.delete(f'/api/v1/docs/{doc_id}', headers=ADMIN_HEADERS)
    assert bad.status_code == 404

    _ = client.post(f'/api/v1/docs/{doc_id}/archive', headers=REVIEWER_HEADERS)

    forbidden = client.delete(f'/api/v1/docs/{doc_id}', headers=REVIEWER_HEADERS)
    assert forbidden.status_code == 403

    ok = client.delete(f'/api/v1/docs/{doc_id}', headers=ADMIN_HEADERS)
    assert ok.status_code == 200
    assert ok.json()['status'] == 'deleted'


def test_export_snapshot_admin_only():
    ok = client.get('/api/v1/export/snapshot', headers=ADMIN_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert 'generated_at' in body
    assert 'counts' in body

    forbidden = client.get('/api/v1/export/snapshot', headers=REVIEWER_HEADERS)
    assert forbidden.status_code == 403


def test_import_snapshot_admin_only():
    payload = {
        "feedback": [{"trace_id": "t-import", "type": "inaccurate"}],
        "uploads": [],
        "reviews": [],
        "knowledge": [],
        "audit_logs": []
    }

    forbidden = client.post('/api/v1/import/snapshot', headers=REVIEWER_HEADERS, json=payload)
    assert forbidden.status_code == 403

    ok = client.post('/api/v1/import/snapshot', headers=ADMIN_HEADERS, json=payload)
    assert ok.status_code == 200
    assert ok.json()['counts']['feedback'] == 1


def test_source_stats_endpoint():
    # reuse existing data; endpoint should always return shape
    ok = client.get('/api/v1/stats/sources', headers=REVIEWER_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert 'sources' in body

    forbidden = client.get('/api/v1/stats/sources', headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403


def test_bulk_review_endpoint():
    files1 = {"file": ("bulk-a.txt", b"sample", "text/plain")}
    files2 = {"file": ("bulk-b.txt", b"sample", "text/plain")}
    data = {"source": "批量审核SOP", "version": "v1", "effective_date": "2026-03-22"}
    up1 = client.post('/api/v1/docs/upload', files=files1, data=data, headers=ADMIN_HEADERS)
    up2 = client.post('/api/v1/docs/upload', files=files2, data=data, headers=ADMIN_HEADERS)

    payload = {
        "doc_ids": [up1.json()['doc_id'], up2.json()['doc_id'], "missing-doc"],
        "action": "approve",
        "reviewer": "medical-chief"
    }
    resp = client.post('/api/v1/review/bulk', headers=REVIEWER_HEADERS, json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert body['updated'] == 2
    assert "missing-doc" in body['missing']


def test_bulk_review_rejects_empty_doc_ids():
    payload = {
        "doc_ids": [],
        "action": "approve",
        "reviewer": "medical-chief"
    }
    resp = client.post('/api/v1/review/bulk', headers=REVIEWER_HEADERS, json=payload)
    assert resp.status_code == 422


def test_bulk_review_rejects_empty_reviewer():
    payload = {
        "doc_ids": ["doc-any"],
        "action": "approve",
        "reviewer": ""
    }
    resp = client.post('/api/v1/review/bulk', headers=REVIEWER_HEADERS, json=payload)
    assert resp.status_code == 422


def test_bulk_review_rejects_empty_doc_id_item():
    payload = {
        "doc_ids": [""],
        "action": "approve",
        "reviewer": "medical-chief"
    }
    resp = client.post('/api/v1/review/bulk', headers=REVIEWER_HEADERS, json=payload)
    assert resp.status_code == 422


def test_bulk_review_rollback_action():
    files = {"file": ("bulk-rollback.txt", b"sample", "text/plain")}
    data1 = {"source": "呼吸内科SOP", "version": "v1", "effective_date": "2026-01-01"}
    data2 = {"source": "呼吸内科SOP", "version": "v2", "effective_date": "2026-01-02"}
    u1 = client.post('/api/v1/docs/upload', files=files, data=data1, headers=UPLOADER_HEADERS)
    u2 = client.post('/api/v1/docs/upload', files=files, data=data2, headers=UPLOADER_HEADERS)
    assert u1.status_code == 200 and u2.status_code == 200
    d1, d2 = u1.json()['doc_id'], u2.json()['doc_id']

    approve = client.post('/api/v1/review/bulk', headers=REVIEWER_HEADERS, json={
        "doc_ids": [d1, d2],
        "action": "approve",
        "reviewer": "medical-chief",
    })
    assert approve.status_code == 200
    assert approve.json()['updated'] == 2

    rollback = client.post('/api/v1/review/bulk', headers=REVIEWER_HEADERS, json={
        "doc_ids": [d1, d2],
        "action": "rollback",
        "reviewer": "medical-chief",
    })
    assert rollback.status_code == 200
    assert rollback.json()['updated'] == 2
    assert all(item['review_status'] == 'pending' for item in rollback.json()['items'])

    check1 = client.get(f"/api/v1/docs/{d1}", headers=REVIEWER_HEADERS)
    check2 = client.get(f"/api/v1/docs/{d2}", headers=REVIEWER_HEADERS)
    assert check1.status_code == 200 and check2.status_code == 200
    assert check1.json()['item']['status'] == 'pending'
    assert check2.json()['item']['status'] == 'pending'


def test_metrics_trend_endpoint():
    _ = client.post('/api/v1/query', json={"query": "trend-1", "user_role": "doctor"}, headers=API_HEADERS)
    _ = client.post('/api/v1/query', json={"query": "trend-2", "user_role": "doctor"}, headers=API_HEADERS)

    ok = client.get('/api/v1/metrics/trend?limit=50', headers=REVIEWER_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert 'actions' in body
    assert body['count'] >= 1
    assert body['action_filter'] is None

    filtered = client.get('/api/v1/metrics/trend?limit=50&action=query', headers=REVIEWER_HEADERS)
    assert filtered.status_code == 200
    fbody = filtered.json()
    assert fbody['action_filter'] == 'query'
    assert set(fbody['actions'].keys()) <= {'query'}

    bad = client.get('/api/v1/metrics/trend?limit=50&action=not_real_action', headers=REVIEWER_HEADERS)
    assert bad.status_code == 400

    forbidden = client.get('/api/v1/metrics/trend?limit=50', headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403

    no_key = client.get('/api/v1/metrics/trend?limit=50')
    assert no_key.status_code == 401


def test_get_audit_by_id():
    _ = client.post('/api/v1/query', json={"query": "audit-id", "user_role": "doctor"}, headers=API_HEADERS)
    logs = client.get('/api/v1/audit?limit=1', headers=REVIEWER_HEADERS)
    assert logs.status_code == 200
    item = logs.json()['items'][-1]

    ok = client.get(f"/api/v1/audit/{item['id']}", headers=REVIEWER_HEADERS)
    assert ok.status_code == 200
    assert ok.json()['item']['id'] == item['id']

    miss = client.get('/api/v1/audit/not-exist', headers=REVIEWER_HEADERS)
    assert miss.status_code == 404
    assert miss.json()['detail'] == 'Audit record not found'

    forbidden = client.get(f"/api/v1/audit/{item['id']}", headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403

    no_key = client.get(f"/api/v1/audit/{item['id']}")
    assert no_key.status_code == 401


def test_get_audit_by_trace_id():
    q = client.post('/api/v1/query', json={"query": "trace-search", "user_role": "doctor"}, headers=API_HEADERS)
    assert q.status_code == 200
    trace_id = q.json()['trace_id']

    ok = client.get(f'/api/v1/audit/trace/{trace_id}?limit=5&offset=0', headers=REVIEWER_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body['count'] >= 1
    assert body['limit'] == 5
    assert body['offset'] == 0
    assert all(item.get('detail', {}).get('trace_id') == trace_id for item in body['items'])

    forbidden = client.get(f'/api/v1/audit/trace/{trace_id}', headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403


def test_audit_stats_endpoint():
    _ = client.post('/api/v1/query', json={"query": "audit-stats", "user_role": "doctor"}, headers=API_HEADERS)
    ok = client.get('/api/v1/audit/stats', headers=REVIEWER_HEADERS)
    assert ok.status_code == 200
    body = ok.json()
    assert body['count'] >= 1
    assert body['actions'].get('query', 0) >= 1
    assert '/api/v1/query' in body['endpoints']

    forbidden = client.get('/api/v1/audit/stats', headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403


def test_audit_action_catalog_endpoint():
    _ = client.post('/api/v1/query', json={"query": "audit-actions", "user_role": "doctor"}, headers=API_HEADERS)
    try:
        main_module.STORE["audit_logs"].append({"id": "audit-bad", "action": None, "endpoint": "/bad", "detail": {}})
        ok = client.get('/api/v1/audit/actions', headers=REVIEWER_HEADERS)
        assert ok.status_code == 200
        body = ok.json()
        assert body['count'] >= 1
        assert 'query' in body['actions']
        assert 'feedback' in body['actions']
        assert 'unknown' not in body['actions']
        assert body['actions'] == sorted(body['actions'])
    finally:
        main_module.STORE["audit_logs"] = [x for x in main_module.STORE["audit_logs"] if x.get("id") != "audit-bad"]

    forbidden = client.get('/api/v1/audit/actions', headers=UPLOADER_HEADERS)
    assert forbidden.status_code == 403
