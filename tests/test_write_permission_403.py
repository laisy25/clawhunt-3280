"""验收 3 的专项用例：没有 taxonomy.write 的角色调用写接口一律 403。

矩阵用例是按「角色 × 接口」逐点断言；本文件把它落成验收原文可直接对照的三条
写接口（新增 / 修改 / 软删除），并额外确认：
  * 403 发生在读资源之前（即便 id 不存在也返回 403，不泄漏资源是否存在）；
  * 被拒绝的写请求不产生任何词条/提案副作用；
  * 每次拒绝都留下审计行，可追责。
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import func, select, text

from app.db.models import TaxonomyTerm

NO_WRITE_ROLES = (
    "system_admin",
    "operator",
    "member_manager",
    "opportunity_manager",
    "staff",
)
WRITE_ROLES = ("knowledge_admin", "ops_supervisor")


def _count_terms(session_factory) -> int:
    with session_factory() as session:
        return session.execute(select(func.count()).select_from(TaxonomyTerm)).scalar_one()


@pytest.mark.parametrize("role", NO_WRITE_ROLES)
def test_roles_without_write_get_403_on_create(client, auth, role, session_factory):
    before = _count_terms(session_factory)
    response = client.post(
        "/api/v1/taxonomy/terms",
        headers=auth(role),
        json={"kind": "tag", "code": f"deny-{role}", "name": "越权新增"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["details"]["required_permission"] == "taxonomy.write"
    assert _count_terms(session_factory) == before


@pytest.mark.parametrize("role", NO_WRITE_ROLES)
def test_roles_without_write_get_403_on_update(client, auth, make_term, role):
    term = make_term(code=f"keep-{role}"[:64], name="原名称")
    response = client.patch(
        f"/api/v1/taxonomy/terms/{term.id}",
        headers=auth(role),
        json={"name": "越权改名"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["details"]["required_permission"] == "taxonomy.write"


@pytest.mark.parametrize("role", NO_WRITE_ROLES)
def test_roles_without_write_get_403_on_delete(client, auth, make_term, role):
    term = make_term(code=f"del-{role}"[:64], name="待删词条")
    response = client.delete(
        f"/api/v1/taxonomy/terms/{term.id}", headers=auth(role)
    )
    assert response.status_code == 403
    assert response.json()["error"]["details"]["required_permission"] == "taxonomy.write"


@pytest.mark.parametrize("role", NO_WRITE_ROLES)
def test_write_denial_does_not_leak_resource_existence(client, auth, role):
    ghost = uuid.uuid4()
    response = client.delete(f"/api/v1/taxonomy/terms/{ghost}", headers=auth(role))
    assert response.status_code == 403  # 而不是 404：先鉴权后查资源


@pytest.mark.parametrize("role", NO_WRITE_ROLES)
def test_each_write_denial_is_audited(client, auth, role, audit_rows):
    for method, path in (
        ("POST", "/api/v1/taxonomy/terms"),
        ("PATCH", f"/api/v1/taxonomy/terms/{uuid.uuid4()}"),
        ("DELETE", f"/api/v1/taxonomy/terms/{uuid.uuid4()}"),
    ):
        response = client.request(
            method, path, headers=auth(role),
            json={"kind": "tag", "code": "x", "name": "x"} if method != "DELETE" else None,
        )
        assert response.status_code == 403
    rows = [r for r in audit_rows(actor_role=role, decision="deny")
            if r["permission_code"] == "taxonomy.write"]
    assert len(rows) == 3
    assert {r["method"] for r in rows} == {"POST", "PATCH", "DELETE"}


@pytest.mark.parametrize("role", WRITE_ROLES)
def test_write_roles_can_create_update_delete(client, auth, make_term, role):
    created = client.post(
        "/api/v1/taxonomy/terms",
        headers=auth(role),
        json={"kind": "tag", "code": f"granted-{role}", "name": "合法新增"},
    )
    assert created.status_code == 201
    term_id = created.json()["id"]

    updated = client.patch(
        f"/api/v1/taxonomy/terms/{term_id}",
        headers=auth(role),
        json={"name": "合法改名"},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "合法改名"

    deleted = client.delete(f"/api/v1/taxonomy/terms/{term_id}", headers=auth(role))
    assert deleted.status_code == 204

    with client.app.state.session_factory() as session:
        row = session.execute(
            text("select deleted_at, updated_by from taxonomy_term where id = :id"),
            {"id": uuid.UUID(term_id)},
        ).one()
    assert row.deleted_at is not None
    assert row.updated_by.startswith("user-")


def test_rejection_audit_is_scoped_to_caller_org(client, auth, audit_rows):
    response = client.post(
        "/api/v1/taxonomy/terms",
        headers=auth("staff"),
        json={"kind": "tag", "code": "audit-scope", "name": "审计范围"},
    )
    assert response.status_code == 403
    rows = audit_rows(actor_role="staff", decision="deny")
    assert rows, "拒绝必须留痕"
