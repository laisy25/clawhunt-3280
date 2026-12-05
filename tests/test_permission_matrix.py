"""角色 × 关键接口全矩阵测试（7 角色 × 8 接口 = 56 条组合）。

期望值逐条手写自本单范围原文（不 import 生产目录的授权结果），
因此这组用例同时校验「策略」与「实现」：
  taxonomy.read        所有员工
  taxonomy.propose     运营、会员经理、商机经理
  taxonomy.review      知识管理员
  taxonomy.write       知识管理员、运营主管
  taxonomy.import_init 系统管理员
"""

from __future__ import annotations

import uuid

import pytest

from app.iam.catalog import ENDPOINTS

ROLES = (
    "system_admin",
    "knowledge_admin",
    "ops_supervisor",
    "operator",
    "member_manager",
    "opportunity_manager",
    "staff",
)

SPEC_MATRIX: dict[str, set[str]] = {
    "taxonomy.read": set(ROLES),
    "taxonomy.propose": {"operator", "member_manager", "opportunity_manager"},
    "taxonomy.review": {"knowledge_admin"},
    "taxonomy.write": {"knowledge_admin", "ops_supervisor"},
    "taxonomy.import_init": {"system_admin"},
}

ALLOW_STATUS = {e.key: e.allow_status for e in ENDPOINTS}
ENDPOINT_KEYS = [e.key for e in ENDPOINTS]
PERMISSION_OF = {e.key: e.permission for e in ENDPOINTS}


def _request(client, headers, key, term_id, proposal_id):
    payload = {
        "read_list": lambda: client.get("/api/v1/taxonomy/terms", headers=headers),
        "read_detail": lambda: client.get(
            f"/api/v1/taxonomy/terms/{term_id}", headers=headers
        ),
        "propose": lambda: client.post(
            "/api/v1/taxonomy/proposals",
            headers=headers,
            json={"kind": "tag", "code": f"propose-{uuid.uuid4().hex[:8]}",
                  "name": "提案词条"},
        ),
        "review": lambda: client.post(
            f"/api/v1/taxonomy/proposals/{proposal_id}/review",
            headers=headers,
            json={"decision": "approve", "note": "矩阵用例"},
        ),
        "write_create": lambda: client.post(
            "/api/v1/taxonomy/terms",
            headers=headers,
            json={"kind": "tag", "code": f"write-{uuid.uuid4().hex[:8]}",
                  "name": "写入词条"},
        ),
        "write_update": lambda: client.patch(
            f"/api/v1/taxonomy/terms/{term_id}",
            headers=headers,
            json={"name": "改名后"},
        ),
        "write_delete": lambda: client.delete(
            f"/api/v1/taxonomy/terms/{term_id}", headers=headers
        ),
        "import_init": lambda: client.post(
            "/api/v1/taxonomy/import/init",
            headers=headers,
            json={"terms": [{"kind": "dictionary", "code": "industry",
                             "name": "行业"}], "mode": "upsert"},
        ),
    }
    return payload[key]()


@pytest.mark.parametrize("endpoint_key", ENDPOINT_KEYS)
@pytest.mark.parametrize("role", ROLES)
def test_role_endpoint_matrix(
    client, auth, make_term, make_proposal, role, endpoint_key
):
    term = make_term(code=f"t-{role}-{endpoint_key}"[:64], name="矩阵词条")
    proposal = make_proposal(code=f"p-{role}-{endpoint_key}"[:64])
    response = _request(
        client, auth(role), endpoint_key, term.id, proposal.id
    )
    permission = PERMISSION_OF[endpoint_key]
    allowed = role in SPEC_MATRIX[permission]

    if allowed:
        assert response.status_code == ALLOW_STATUS[endpoint_key], (
            f"{role} 应被允许 {endpoint_key}，实际 {response.status_code} "
            f"{response.text[:200]}"
        )
    else:
        assert response.status_code == 403, (
            f"{role} 应被拒绝 {endpoint_key}，实际 {response.status_code}"
        )
        body = response.json()["error"]
        assert body["code"] == "forbidden"
        assert body["details"]["required_permission"] == permission
        assert body["details"]["role"] == role


def test_matrix_covers_every_role_and_endpoint():
    assert len(ROLES) == 7
    assert len(ENDPOINT_KEYS) == 8
    for permission, roles in SPEC_MATRIX.items():
        assert roles, f"{permission} 没有任何角色"
        assert roles <= set(ROLES)
    for endpoint_key, permission in PERMISSION_OF.items():
        assert permission in SPEC_MATRIX, endpoint_key
