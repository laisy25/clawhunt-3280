"""初始导入：仅系统管理员；按 (org, code) 幂等；软删除词条可被恢复。"""

from __future__ import annotations

import uuid

from sqlalchemy import select

from app.db.models import TaxonomyTerm
from app.iam.tokens import OTHER_ORG

INITIAL = {
    "terms": [
        {"kind": "dictionary", "code": "industry", "name": "行业", "sort_order": 10},
        {"kind": "dictionary", "code": "region", "name": "区域", "sort_order": 20},
        {"kind": "tag", "code": "key-account", "name": "重点会员", "sort_order": 30},
    ]
}


def test_system_admin_imports_initial_terms(client, auth):
    response = client.post(
        "/api/v1/taxonomy/import/init", headers=auth("system_admin"), json=INITIAL
    )
    assert response.status_code == 200
    assert response.json() == {
        "created": 3, "updated": 0, "skipped": 0, "total": 3, "mode": "upsert"
    }
    listing = client.get(
        "/api/v1/taxonomy/terms", headers=auth("staff"), params={"limit": 10}
    )
    assert listing.json()["total"] == 3


def test_reimport_is_idempotent(client, auth):
    client.post("/api/v1/taxonomy/import/init", headers=auth("system_admin"), json=INITIAL)
    again = client.post(
        "/api/v1/taxonomy/import/init", headers=auth("system_admin"), json=INITIAL
    )
    assert again.json()["created"] == 0
    assert again.json()["updated"] == 3
    listing = client.get("/api/v1/taxonomy/terms", headers=auth("staff"))
    assert listing.json()["total"] == 3


def test_insert_only_skips_existing(client, auth):
    client.post("/api/v1/taxonomy/import/init", headers=auth("system_admin"), json=INITIAL)
    payload = {"terms": INITIAL["terms"], "mode": "insert_only"}
    response = client.post(
        "/api/v1/taxonomy/import/init", headers=auth("system_admin"), json=payload
    )
    assert response.json()["created"] == 0
    assert response.json()["skipped"] == 3


def test_non_admin_cannot_import(client, auth, audit_rows):
    for role in ("knowledge_admin", "ops_supervisor", "operator", "staff"):
        response = client.post(
            "/api/v1/taxonomy/import/init", headers=auth(role), json=INITIAL
        )
        assert response.status_code == 403, role
        assert (
            response.json()["error"]["details"]["required_permission"]
            == "taxonomy.import_init"
        )
    assert audit_rows(permission_code="taxonomy.import_init", decision="deny")


def test_import_restores_soft_deleted_term(client, auth, make_term, session_factory):
    term = make_term(code="industry", name="行业（旧）")
    client.delete(f"/api/v1/taxonomy/terms/{term.id}", headers=auth("knowledge_admin"))
    response = client.post(
        "/api/v1/taxonomy/import/init", headers=auth("system_admin"), json=INITIAL
    )
    assert response.json()["created"] == 2
    assert response.json()["updated"] == 1  # industry 被软删除过，按 upsert 恢复
    with session_factory() as session:
        restored = session.execute(
            select(TaxonomyTerm).where(TaxonomyTerm.code == "industry")
        ).scalars().all()
    assert len(restored) == 1
    assert restored[0].deleted_at is None
    assert restored[0].name == "行业"


def test_import_is_scoped_to_caller_org(client, auth):
    client.post("/api/v1/taxonomy/import/init", headers=auth("system_admin"), json=INITIAL)
    other = client.get(
        "/api/v1/taxonomy/terms",
        headers={"Authorization": "Bearer tok_operator_other_org"},
    )
    assert other.json()["total"] == 0
    # 另一组织的运营没有 import_init
    denied = client.post(
        "/api/v1/taxonomy/import/init",
        headers={"Authorization": "Bearer tok_operator_other_org"},
        json=INITIAL,
    )
    assert denied.status_code == 403


def test_import_validation_rejects_bad_row(client, auth):
    response = client.post(
        "/api/v1/taxonomy/import/init",
        headers=auth("system_admin"),
        json={"terms": [{"kind": "tag", "code": "Bad Code!", "name": "非法编码"}]},
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    with client.app.state.session_factory() as session:
        assert session.execute(
            select(TaxonomyTerm).where(TaxonomyTerm.org_id == uuid.UUID(
                "11111111-1111-4111-8111-111111111111"))
        ).scalars().all() == []
