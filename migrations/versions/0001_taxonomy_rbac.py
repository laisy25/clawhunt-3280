"""字典与标签中心：权限底座 + 词条/提案/审计表，并种入 5 个权限点与 7 个角色的授权。

Revision ID: 0001_taxonomy_rbac
Revises:
Create Date: 2026-12-05
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_taxonomy_rbac"
down_revision = None
branch_labels = None
depends_on = None

ROLES = (
    ("system_admin", "系统管理员", "平台运维与初始化，负责字典初始导入；不参与日常标签维护", "org"),
    ("knowledge_admin", "知识管理员", "知识与 SOP 治理责任人；负责标签审核与治理写入", "org"),
    ("ops_supervisor", "运营主管", "运营团队负责人；可治理写入，不参与审核", "org"),
    ("operator", "运营", "日常运营人员；可提议新标签/字典项", "org"),
    ("member_manager", "会员经理", "会员服务与需求归集；可提议新标签/字典项", "org"),
    ("opportunity_manager", "商机经理", "资源对接与商机流转；可提议新标签/字典项", "org"),
    ("staff", "普通员工", "其他在职员工；只读", "org"),
)

PERMISSIONS = (
    ("taxonomy.read", "查看字典与标签", "读取字典/标签词表与详情", 10),
    ("taxonomy.propose", "提议字典与标签", "提交新增/修改字典项或标签的提案", 20),
    ("taxonomy.review", "审核提案", "审批或驳回待审提案", 30),
    ("taxonomy.write", "治理写入", "直接新增、修改、停用/软删除词条", 40),
    ("taxonomy.import_init", "初始导入", "首次上线批量导入初始词表", 50),
)

GRANTS = (
    ("taxonomy.read", "system_admin"),
    ("taxonomy.read", "knowledge_admin"),
    ("taxonomy.read", "ops_supervisor"),
    ("taxonomy.read", "operator"),
    ("taxonomy.read", "member_manager"),
    ("taxonomy.read", "opportunity_manager"),
    ("taxonomy.read", "staff"),
    ("taxonomy.propose", "operator"),
    ("taxonomy.propose", "member_manager"),
    ("taxonomy.propose", "opportunity_manager"),
    ("taxonomy.review", "knowledge_admin"),
    ("taxonomy.write", "knowledge_admin"),
    ("taxonomy.write", "ops_supervisor"),
    ("taxonomy.import_init", "system_admin"),
)


def upgrade() -> None:
    op.create_table(
        "iam_role",
        sa.Column("code", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("data_scope", sa.String(16), nullable=False, server_default="org"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
    )
    op.create_table(
        "iam_permission_point",
        sa.Column("code", sa.String(64), primary_key=True),
        sa.Column("module", sa.String(32), nullable=False, server_default="taxonomy"),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
    )
    op.create_table(
        "iam_role_permission",
        sa.Column("role_code", sa.String(64),
                  sa.ForeignKey("iam_role.code", ondelete="CASCADE"), primary_key=True),
        sa.Column("permission_code", sa.String(64),
                  sa.ForeignKey("iam_permission_point.code", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("granted_by", sa.String(64), nullable=False, server_default="migration"),
    )
    op.create_table(
        "taxonomy_term",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("org_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("site_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(16), nullable=False, server_default="active"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("created_by", sa.String(64), nullable=False, server_default="system"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_by", sa.String(64), nullable=False, server_default="system"),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind in ('dictionary', 'tag')", name="ck_taxonomy_term_kind"),
        sa.CheckConstraint("status in ('active', 'disabled')", name="ck_taxonomy_term_status"),
    )
    op.create_index("ix_taxonomy_term_org_id", "taxonomy_term", ["org_id"])
    op.create_index("ix_taxonomy_term_org_kind", "taxonomy_term", ["org_id", "kind"])
    op.create_index(
        "uq_taxonomy_term_org_code_live",
        "taxonomy_term",
        ["org_id", "code"],
        unique=True,
        postgresql_where=sa.text("deleted_at is null"),
    )
    op.create_table(
        "taxonomy_proposal",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("org_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("site_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("proposed_by", sa.String(64), nullable=False),
        sa.Column("proposed_role", sa.String(64), nullable=False),
        sa.Column("reviewed_by", sa.String(64), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("term_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("taxonomy_term.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("created_by", sa.String(64), nullable=False, server_default="system"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_by", sa.String(64), nullable=False, server_default="system"),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind in ('dictionary', 'tag')", name="ck_taxonomy_proposal_kind"),
        sa.CheckConstraint(
            "status in ('pending', 'approved', 'rejected')",
            name="ck_taxonomy_proposal_status",
        ),
    )
    op.create_index("ix_taxonomy_proposal_org_id", "taxonomy_proposal", ["org_id"])
    op.create_index(
        "ix_taxonomy_proposal_org_status", "taxonomy_proposal", ["org_id", "status"]
    )
    op.create_table(
        "taxonomy_audit_log",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("org_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("actor_id", sa.String(64), nullable=False, server_default=""),
        sa.Column("actor_role", sa.String(64), nullable=False, server_default=""),
        sa.Column("permission_code", sa.String(64), nullable=False, server_default=""),
        sa.Column("method", sa.String(8), nullable=False, server_default=""),
        sa.Column("path", sa.String(256), nullable=False, server_default=""),
        sa.Column("decision", sa.String(8), nullable=False),
        sa.Column("reason", sa.String(128), nullable=False, server_default=""),
        sa.Column("noun", sa.String(32), nullable=False, server_default=""),
        sa.Column("noun_id", sa.String(64), nullable=False, server_default=""),
        sa.Column("request_id", sa.String(64), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.func.now()),
    )
    op.create_index(
        "ix_taxonomy_audit_org_created", "taxonomy_audit_log", ["org_id", "created_at"]
    )

    role_table = sa.table(
        "iam_role",
        sa.column("code", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("data_scope", sa.String),
    )
    permission_table = sa.table(
        "iam_permission_point",
        sa.column("code", sa.String),
        sa.column("name", sa.String),
        sa.column("description", sa.Text),
        sa.column("sort_order", sa.Integer),
    )
    grant_table = sa.table(
        "iam_role_permission",
        sa.column("role_code", sa.String),
        sa.column("permission_code", sa.String),
        sa.column("granted_by", sa.String),
    )
    op.bulk_insert(
        role_table,
        [
            {"code": c, "name": n, "description": d, "data_scope": s}
            for c, n, d, s in ROLES
        ],
    )
    op.bulk_insert(
        permission_table,
        [
            {"code": c, "name": n, "description": d, "sort_order": o}
            for c, n, d, o in PERMISSIONS
        ],
    )
    op.bulk_insert(
        grant_table,
        [{"role_code": r, "permission_code": p, "granted_by": "0001_taxonomy_rbac"}
         for p, r in GRANTS],
    )


def downgrade() -> None:
    op.drop_index("ix_taxonomy_audit_org_created", table_name="taxonomy_audit_log")
    op.drop_table("taxonomy_audit_log")
    op.drop_index("ix_taxonomy_proposal_org_status", table_name="taxonomy_proposal")
    op.drop_index("ix_taxonomy_proposal_org_id", table_name="taxonomy_proposal")
    op.drop_table("taxonomy_proposal")
    op.drop_index("uq_taxonomy_term_org_code_live", table_name="taxonomy_term")
    op.drop_index("ix_taxonomy_term_org_kind", table_name="taxonomy_term")
    op.drop_index("ix_taxonomy_term_org_id", table_name="taxonomy_term")
    op.drop_table("taxonomy_term")
    op.drop_table("iam_role_permission")
    op.drop_table("iam_permission_point")
    op.drop_table("iam_role")
