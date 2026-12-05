"""提案 → 审核 → 落库的完整链路，以及审核权限的边界。"""

from __future__ import annotations

from sqlalchemy import select

from app.db.models import TaxonomyProposal, TaxonomyTerm


def _proposal_payload(code: str = "industry-cluster") -> dict:
    return {
        "kind": "tag",
        "code": code,
        "name": "产业集群",
        "description": "按产业链归集的会员标签",
        "sort_order": 30,
    }


def test_propose_then_approve_creates_term(client, auth, audit_rows):
    proposed = client.post(
        "/api/v1/taxonomy/proposals",
        headers=auth("operator"),
        json=_proposal_payload(),
    )
    assert proposed.status_code == 201
    proposal = proposed.json()
    assert proposal["status"] == "pending"
    assert proposal["proposed_role"] == "operator"

    reviewed = client.post(
        f"/api/v1/taxonomy/proposals/{proposal['id']}/review",
        headers=auth("knowledge_admin"),
        json={"decision": "approve", "note": "词表口径一致"},
    )
    assert reviewed.status_code == 200
    body = reviewed.json()
    assert body["status"] == "approved"
    assert body["reviewed_by"].startswith("user-knowledge_admin")
    assert body["term_id"]

    detail = client.get(
        f"/api/v1/taxonomy/terms/{body['term_id']}", headers=auth("staff")
    )
    assert detail.status_code == 200
    assert detail.json()["code"] == "industry-cluster"
    assert detail.json()["description"] == "按产业链归集的会员标签"

    allowed = {r["permission_code"] for r in audit_rows(decision="allow")}
    assert {"taxonomy.propose", "taxonomy.review"} <= allowed


def test_reject_does_not_create_term(client, auth, session_factory):
    proposal = client.post(
        "/api/v1/taxonomy/proposals",
        headers=auth("member_manager"),
        json=_proposal_payload("reject-me"),
    ).json()
    rejected = client.post(
        f"/api/v1/taxonomy/proposals/{proposal['id']}/review",
        headers=auth("knowledge_admin"),
        json={"decision": "reject", "note": "与现有词表重复"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["term_id"] is None
    with session_factory() as session:
        assert session.execute(
            select(TaxonomyTerm).where(TaxonomyTerm.code == "reject-me")
        ).scalar_one_or_none() is None


def test_knowledge_admin_cannot_propose_but_can_review(client, auth):
    denied = client.post(
        "/api/v1/taxonomy/proposals",
        headers=auth("knowledge_admin"),
        json=_proposal_payload("ka-propose"),
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["details"]["required_permission"] == "taxonomy.propose"


def test_operator_cannot_review(client, auth, make_proposal):
    proposal = make_proposal(code="op-review")
    denied = client.post(
        f"/api/v1/taxonomy/proposals/{proposal.id}/review",
        headers=auth("operator"),
        json={"decision": "approve"},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["details"]["required_permission"] == "taxonomy.review"


def test_double_review_conflicts(client, auth, make_proposal):
    proposal = make_proposal(code="double-review")
    first = client.post(
        f"/api/v1/taxonomy/proposals/{proposal.id}/review",
        headers=auth("knowledge_admin"),
        json={"decision": "approve"},
    )
    assert first.status_code == 200
    second = client.post(
        f"/api/v1/taxonomy/proposals/{proposal.id}/review",
        headers=auth("knowledge_admin"),
        json={"decision": "reject"},
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "already_reviewed"


def test_approve_conflicts_when_code_exists(client, auth, make_proposal, make_term):
    make_term(code="dup-code")
    proposal = make_proposal(code="dup-code")
    response = client.post(
        f"/api/v1/taxonomy/proposals/{proposal.id}/review",
        headers=auth("knowledge_admin"),
        json={"decision": "approve"},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "code_conflict"
    with client.app.state.session_factory() as session:
        stored = session.get(TaxonomyProposal, proposal.id)
        assert stored.status == "pending"  # 冲突时回滚，提案仍可处理


def test_propose_on_existing_code_is_rejected(client, auth, make_term):
    make_term(code="already-there")
    response = client.post(
        "/api/v1/taxonomy/proposals",
        headers=auth("opportunity_manager"),
        json=_proposal_payload("already-there"),
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "code_conflict"


def test_invalid_kind_is_422_with_error_envelope(client, auth):
    response = client.post(
        "/api/v1/taxonomy/terms",
        headers=auth("knowledge_admin"),
        json={"kind": "folder", "code": "bad-kind", "name": "非法类型"},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
