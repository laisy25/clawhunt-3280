"""org 数据范围隔离：跨组织一律 404，不泄漏存在性；写入落到调用方组织。"""

from __future__ import annotations

import uuid

from app.iam.tokens import OTHER_ORG


def test_list_is_scoped_to_caller_org(client, auth, make_term):
    make_term(code="org-a-term", org_id=uuid.UUID("11111111-1111-4111-8111-111111111111"))
    make_term(code="org-b-term", org_id=uuid.UUID(OTHER_ORG))

    mine = client.get("/api/v1/taxonomy/terms", headers=auth("operator"))
    codes = [item["code"] for item in mine.json()["items"]]
    assert codes == ["org-a-term"]

    theirs = client.get(
        "/api/v1/taxonomy/terms", headers={"Authorization": "Bearer tok_operator_other_org"}
    )
    assert [item["code"] for item in theirs.json()["items"]] == ["org-b-term"]


def test_cross_org_detail_is_404(client, make_term):
    term = make_term(code="cross-org-detail")
    response = client.get(
        f"/api/v1/taxonomy/terms/{term.id}",
        headers={"Authorization": "Bearer tok_operator_other_org"},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_cross_org_write_is_404_not_403(client, make_term):
    term = make_term(code="cross-org-write")
    headers = {"Authorization": "Bearer tok_knowledge_admin_other_org"}
    patched = client.patch(
        f"/api/v1/taxonomy/terms/{term.id}", headers=headers, json={"name": "越组织改名"}
    )
    assert patched.status_code == 404
    deleted = client.delete(f"/api/v1/taxonomy/terms/{term.id}", headers=headers)
    assert deleted.status_code == 404

    still = client.get(
        f"/api/v1/taxonomy/terms/{term.id}", headers={"Authorization": "Bearer tok_staff"}
    )
    assert still.json()["name"] == "会员等级"


def test_cross_org_review_is_404(client, make_proposal):
    proposal = make_proposal(code="cross-org-proposal")
    response = client.post(
        f"/api/v1/taxonomy/proposals/{proposal.id}/review",
        headers={"Authorization": "Bearer tok_knowledge_admin_other_org"},
        json={"decision": "approve"},
    )
    assert response.status_code == 404


def test_create_uses_caller_org(client):
    created = client.post(
        "/api/v1/taxonomy/terms",
        headers={"Authorization": "Bearer tok_knowledge_admin_other_org"},
        json={"kind": "tag", "code": "org-b-created", "name": "B 组织新词条"},
    )
    assert created.status_code == 201
    assert created.json()["org_id"] == OTHER_ORG
    # 默认组织看不到
    listing = client.get("/api/v1/taxonomy/terms", headers={"Authorization": "Bearer tok_staff"})
    assert "org-b-created" not in [i["code"] for i in listing.json()["items"]]


def test_deleted_term_is_hidden_and_404(client, auth, make_term):
    term = make_term(code="will-delete")
    assert client.delete(
        f"/api/v1/taxonomy/terms/{term.id}", headers=auth("knowledge_admin")
    ).status_code == 204
    listing = client.get("/api/v1/taxonomy/terms", headers=auth("staff"))
    assert "will-delete" not in [i["code"] for i in listing.json()["items"]]
    assert client.get(
        f"/api/v1/taxonomy/terms/{term.id}", headers=auth("staff")
    ).status_code == 404
    # 软删除后同 code 可以重新建立
    rebuilt = client.post(
        "/api/v1/taxonomy/terms",
        headers=auth("knowledge_admin"),
        json={"kind": "tag", "code": "will-delete", "name": "重建词条"},
    )
    assert rebuilt.status_code == 201
