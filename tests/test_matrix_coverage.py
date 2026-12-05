"""矩阵一致性：代码目录 == 迁移种子 == 交付文档，三处任一漂移都失败。"""

from __future__ import annotations

import csv
import pathlib

from sqlalchemy import select

from app.db.models import PermissionPoint, Role, RolePermission
from app.iam.catalog import ENDPOINTS, PERMISSIONS, ROLE_CODES, matrix

ROOT = pathlib.Path(__file__).resolve().parents[1]

SPEC = {
    "taxonomy.read": {"system_admin", "knowledge_admin", "ops_supervisor", "operator",
                      "member_manager", "opportunity_manager", "staff"},
    "taxonomy.propose": {"operator", "member_manager", "opportunity_manager"},
    "taxonomy.review": {"knowledge_admin"},
    "taxonomy.write": {"knowledge_admin", "ops_supervisor"},
    "taxonomy.import_init": {"system_admin"},
}


def test_five_permission_points_match_spec():
    assert [p.code for p in PERMISSIONS] == [
        "taxonomy.read",
        "taxonomy.propose",
        "taxonomy.review",
        "taxonomy.write",
        "taxonomy.import_init",
    ]
    for permission in PERMISSIONS:
        assert set(permission.granted_roles) == SPEC[permission.code]


def test_read_goes_to_every_employee():
    assert set(SPEC["taxonomy.read"]) == set(ROLE_CODES)


def test_database_seed_matches_catalog(db_session):
    roles = set(db_session.execute(select(Role.code)).scalars().all())
    points = set(db_session.execute(select(PermissionPoint.code)).scalars().all())
    grants = {
        (row.role_code, row.permission_code)
        for row in db_session.execute(
            select(RolePermission.role_code, RolePermission.permission_code)
        ).all()
    }
    assert roles == set(ROLE_CODES)
    assert points == {p.code for p in PERMISSIONS}
    expected = {
        (role, permission.code)
        for permission in PERMISSIONS
        for role in permission.granted_roles
    }
    assert grants == expected


def test_csv_matrix_matches_catalog():
    path = ROOT / "docs" / "permission-matrix.csv"
    assert path.exists(), "缺少 docs/permission-matrix.csv（先跑 scripts/gen_matrix.py）"
    rows = list(csv.DictReader(path.read_text(encoding="utf-8").splitlines()))
    assert len(rows) == len(ROLE_CODES) * len(PERMISSIONS) == 35
    catalog = matrix()
    for row in rows:
        assert row["role_code"] in catalog
        expected = catalog[row["role_code"]][row["permission_code"]]
        assert (row["granted"] == "yes") is expected, row


def test_markdown_matrix_lists_all_roles_points_and_endpoints():
    text = (ROOT / "docs" / "permission-matrix.md").read_text(encoding="utf-8")
    for role in ROLE_CODES:
        assert role in text
    for permission in PERMISSIONS:
        assert permission.code in text
    for endpoint in ENDPOINTS:
        assert endpoint.path in text
        assert endpoint.permission in text
    assert "403" in text


def test_endpoint_permission_mapping_is_total():
    keys = {e.key for e in ENDPOINTS}
    assert len(keys) == len(ENDPOINTS) == 8
    granted = {p.code for p in PERMISSIONS}
    for endpoint in ENDPOINTS:
        assert endpoint.permission in granted
