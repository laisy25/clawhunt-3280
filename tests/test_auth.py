"""鉴权与默认拒绝：缺令牌 / 无效令牌 / 过期令牌 / 未登记角色。"""

from __future__ import annotations

import pytest


def test_healthz_needs_no_token(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_missing_token_is_401(client):
    response = client.get("/api/v1/taxonomy/terms")
    assert response.status_code == 401
    body = response.json()["error"]
    assert body["code"] == "unauthorized"
    assert body["details"]["reason"] == "missing_token"


def test_unknown_token_is_401(client):
    response = client.get(
        "/api/v1/taxonomy/terms", headers={"Authorization": "Bearer not-a-real-token"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["details"]["reason"] == "unknown_token"


def test_expired_token_is_401(client):
    response = client.get(
        "/api/v1/taxonomy/terms", headers={"Authorization": "Bearer tok_staff_expired"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["details"]["reason"] == "token_expired"


def test_non_bearer_scheme_is_401(client):
    response = client.get(
        "/api/v1/taxonomy/terms", headers={"Authorization": "Basic dXNlcjpwYXNz"}
    )
    assert response.status_code == 401


def test_unregistered_role_is_default_denied(client, audit_rows):
    response = client.get(
        "/api/v1/taxonomy/terms",
        headers={"Authorization": "Bearer tok_operator_unknown_role"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["details"]["required_permission"] == "taxonomy.read"
    rows = audit_rows(actor_role="outsourced_contractor", decision="deny")
    assert len(rows) >= 1


def test_all_roles_can_read(client, auth, make_term):
    term = make_term(code="readable")
    for role in (
        "system_admin", "knowledge_admin", "ops_supervisor", "operator",
        "member_manager", "opportunity_manager", "staff",
    ):
        listing = client.get("/api/v1/taxonomy/terms", headers=auth(role))
        assert listing.status_code == 200, role
        detail = client.get(f"/api/v1/taxonomy/terms/{term.id}", headers=auth(role))
        assert detail.status_code == 200, role


def test_search_matches_chinese_name_and_escapes_wildcards(client, auth, make_term):
    make_term(code="member-tier", name="会员等级")
    make_term(code="discount-tag", name="折扣标签")

    hit = client.get(
        "/api/v1/taxonomy/terms", headers=auth("staff"), params={"q": "会员"}
    )
    assert hit.status_code == 200
    assert [item["code"] for item in hit.json()["items"]] == ["member-tier"]

    literal = client.get(
        "/api/v1/taxonomy/terms", headers=auth("staff"), params={"q": "%"}
    )
    assert literal.status_code == 200
    assert literal.json()["items"] == []  # % 被当作字面量，不是通配


def test_filter_by_kind_and_status(client, auth, make_term):
    make_term(code="dictionary-industry", kind="dictionary", name="行业")
    make_term(code="tag-priority", kind="tag", name="重点", status="disabled")

    tags = client.get(
        "/api/v1/taxonomy/terms", headers=auth("staff"), params={"kind": "tag"}
    )
    assert [i["code"] for i in tags.json()["items"]] == ["tag-priority"]

    disabled = client.get(
        "/api/v1/taxonomy/terms", headers=auth("staff"), params={"status": "disabled"}
    )
    assert [i["code"] for i in disabled.json()["items"]] == ["tag-priority"]

    bad = client.get(
        "/api/v1/taxonomy/terms", headers=auth("staff"), params={"kind": "folder"}
    )
    assert bad.status_code == 422
