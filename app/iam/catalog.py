"""字典与标签中心（S2-TAX-019）权限点与角色矩阵——唯一事实来源。

矩阵口径来自本单范围原文：
  taxonomy.read        所有员工
  taxonomy.propose     运营、会员经理、商机经理
  taxonomy.review      知识管理员
  taxonomy.write       知识管理员、运营主管
  taxonomy.import_init 系统管理员

代码、迁移种子、文档、测试都从本文件派生；`python scripts/gen_matrix.py`
据此重写 docs/permission-matrix.md 与 docs/permission-matrix.csv，
`python scripts/dump_matrix_from_db.py` 再从库里导一份用于比对（防止种子漂移）。
"""

from __future__ import annotations

from dataclasses import dataclass

MODULE = "taxonomy"


@dataclass(frozen=True)
class Role:
    code: str
    name: str
    description: str
    scope: str = "org"          # S2-IAM 的数据范围，本单只用到 org 内隔离


@dataclass(frozen=True)
class Permission:
    code: str
    name: str
    description: str
    granted_roles: tuple[str, ...]
    sort_order: int


@dataclass(frozen=True)
class Endpoint:
    key: str
    method: str
    path: str
    permission: str
    label: str
    allow_status: int


ROLES: tuple[Role, ...] = (
    Role("system_admin", "系统管理员", "平台运维与初始化，负责字典初始导入；不参与日常标签维护"),
    Role("knowledge_admin", "知识管理员", "知识与 SOP 治理责任人；负责标签审核与治理写入"),
    Role("ops_supervisor", "运营主管", "运营团队负责人；可治理写入，不参与审核"),
    Role("operator", "运营", "日常运营人员；可提议新标签/字典项"),
    Role("member_manager", "会员经理", "会员服务与需求归集；可提议新标签/字典项"),
    Role("opportunity_manager", "商机经理", "资源对接与商机流转；可提议新标签/字典项"),
    Role("staff", "普通员工", "其他在职员工；只读"),
)

PERMISSIONS: tuple[Permission, ...] = (
    Permission(
        "taxonomy.read",
        "查看字典与标签",
        "读取字典/标签词表与详情，用于线索、会员、商机等业务表单的选项",
        ("system_admin", "knowledge_admin", "ops_supervisor", "operator",
         "member_manager", "opportunity_manager", "staff"),
        10,
    ),
    Permission(
        "taxonomy.propose",
        "提议字典与标签",
        "提交新增/修改字典项或标签的提案，进入审核队列",
        ("operator", "member_manager", "opportunity_manager"),
        20,
    ),
    Permission(
        "taxonomy.review",
        "审核提案",
        "审批或驳回待审提案；通过后落库为正式词条",
        ("knowledge_admin",),
        30,
    ),
    Permission(
        "taxonomy.write",
        "治理写入",
        "直接新增、修改、停用/软删除词条（不经提案）",
        ("knowledge_admin", "ops_supervisor"),
        40,
    ),
    Permission(
        "taxonomy.import_init",
        "初始导入",
        "首次上线时批量导入初始词表；可覆盖同 code 词条",
        ("system_admin",),
        50,
    ),
)

# 关键接口清单：矩阵测试按此逐个角色 × 接口组合断言状态码。
ENDPOINTS: tuple[Endpoint, ...] = (
    Endpoint("read_list", "GET", "/api/v1/taxonomy/terms", "taxonomy.read",
             "词条列表", 200),
    Endpoint("read_detail", "GET", "/api/v1/taxonomy/terms/{term_id}", "taxonomy.read",
             "词条详情", 200),
    Endpoint("propose", "POST", "/api/v1/taxonomy/proposals", "taxonomy.propose",
             "提交提案", 201),
    Endpoint("review", "POST", "/api/v1/taxonomy/proposals/{proposal_id}/review",
             "taxonomy.review", "审核提案", 200),
    Endpoint("write_create", "POST", "/api/v1/taxonomy/terms", "taxonomy.write",
             "新增词条", 201),
    Endpoint("write_update", "PATCH", "/api/v1/taxonomy/terms/{term_id}", "taxonomy.write",
             "修改词条", 200),
    Endpoint("write_delete", "DELETE", "/api/v1/taxonomy/terms/{term_id}", "taxonomy.write",
             "软删除词条", 204),
    Endpoint("import_init", "POST", "/api/v1/taxonomy/import/init", "taxonomy.import_init",
             "初始导入", 200),
)

ROLE_CODES: tuple[str, ...] = tuple(r.code for r in ROLES)
PERMISSION_CODES: tuple[str, ...] = tuple(p.code for p in PERMISSIONS)


def permissions_for_role(role_code: str) -> frozenset[str]:
    """某角色被授予的权限点集合；未定义角色返回空集（默认拒绝）。"""
    if role_code not in ROLE_CODES:
        return frozenset()
    return frozenset(p.code for p in PERMISSIONS if role_code in p.granted_roles)


def roles_for_permission(permission_code: str) -> tuple[str, ...]:
    for p in PERMISSIONS:
        if p.code == permission_code:
            return p.granted_roles
    raise KeyError(permission_code)


def endpoint_permission(endpoint_key: str) -> str:
    for e in ENDPOINTS:
        if e.key == endpoint_key:
            return e.permission
    raise KeyError(endpoint_key)


def matrix() -> dict[str, dict[str, bool]]:
    """{role_code: {permission_code: bool}}，供文档、导出与测试共用。"""
    return {r.code: {p.code: r.code in p.granted_roles for p in PERMISSIONS} for r in ROLES}


def validate() -> None:
    """导入即自检：任何悬空引用都在应用启动前失败。"""
    seen_endpoints: set[str] = set()
    for endpoint in ENDPOINTS:
        if endpoint.key in seen_endpoints:
            raise ValueError(f"重复接口 key: {endpoint.key}")
        seen_endpoints.add(endpoint.key)
        if endpoint.permission not in PERMISSION_CODES:
            raise ValueError(f"接口 {endpoint.key} 引用了未定义的权限点 {endpoint.permission}")
    for permission in PERMISSIONS:
        if not permission.granted_roles:
            raise ValueError(f"权限点 {permission.code} 没有任何角色")
        for role_code in permission.granted_roles:
            if role_code not in ROLE_CODES:
                raise ValueError(f"权限点 {permission.code} 引用了未定义角色 {role_code}")
    if len(PERMISSION_CODES) != 5:
        raise ValueError("本单要求恰好 5 个权限点")


validate()
