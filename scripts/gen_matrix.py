"""从唯一事实来源生成交付文档：docs/permission-matrix.md 与 .csv。

用法：python scripts/gen_matrix.py
"""

from __future__ import annotations

import csv
import io
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.iam.catalog import ENDPOINTS, PERMISSIONS, ROLES, matrix  # noqa: E402


def render_markdown() -> str:
    rows = matrix()
    lines: list[str] = []
    lines.append("# 字典与标签中心 · 权限矩阵（S2-TAX-019）")
    lines.append("")
    lines.append(
        "本文件由 `scripts/gen_matrix.py` 从 `app/iam/catalog.py` 生成；迁移种子、接口校验、"
        "测试断言引用同一份矩阵，改动请改代码后重新生成，不要手改本文件。"
    )
    lines.append("")
    lines.append("## 一、权限点定义（5 个）")
    lines.append("")
    lines.append("| 编号 | 权限点 | 名称 | 说明 | 授予角色 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for index, permission in enumerate(PERMISSIONS, start=1):
        roles = "、".join(f"{r.code}（{r.name}）" for r in ROLES
                         if r.code in permission.granted_roles)
        lines.append(
            f"| P{index} | `{permission.code}` | {permission.name} "
            f"| {permission.description} | {roles} |"
        )
    lines.append("")
    lines.append("## 二、角色 × 权限点矩阵")
    lines.append("")
    header = "| 角色 | 角色名 | " + " | ".join(f"`{p.code}`" for p in PERMISSIONS) + " |"
    lines.append(header)
    lines.append("| --- | --- | " + " | ".join("---" for _ in PERMISSIONS) + " |")
    for role in ROLES:
        cells = ["✅" if rows[role.code][p.code] else "—" for p in PERMISSIONS]
        lines.append(f"| `{role.code}` | {role.name} | " + " | ".join(cells) + " |")
    lines.append("")
    lines.append("## 三、关键接口与所需权限点")
    lines.append("")
    lines.append("| 接口 | 方法与路径 | 权限点 | 无权限时 |")
    lines.append("| --- | --- | --- | --- |")
    for endpoint in ENDPOINTS:
        lines.append(
            f"| {endpoint.label}（`{endpoint.key}`） | `{endpoint.method} {endpoint.path}` "
            f"| `{endpoint.permission}` | 403 `forbidden` |"
        )
    lines.append("")
    lines.append("## 四、接口 × 角色明细（7 × 8 = 56 格，单元格为实际返回状态码）")
    lines.append("")
    lines.append("| 接口（权限点） | " + " | ".join(r.code for r in ROLES) + " |")
    lines.append("| --- | " + " | ".join("---" for _ in ROLES) + " |")
    for endpoint in ENDPOINTS:
        cells = []
        for role in ROLES:
            allowed = role.code in next(
                p.granted_roles for p in PERMISSIONS if p.code == endpoint.permission
            )
            cells.append(str(endpoint.allow_status) if allowed else "403")
        lines.append(
            f"| `{endpoint.method} {endpoint.path}`（`{endpoint.permission}`） | "
            + " | ".join(cells)
            + " |"
        )
    lines.append("")
    lines.append(
        "56 格与 `tests/test_permission_matrix.py::test_role_endpoint_matrix` 的参数化用例"
        "一一对应：有权限断言成功状态码，无权限断言 403 + `required_permission`。"
    )
    lines.append("")
    lines.append("## 五、执行口径")
    lines.append("")
    lines.append(
        "1. 鉴权顺序：Bearer 令牌 → 身份（user_id/role/org_id）→ 角色权限点 → 资源；"
        "缺令牌或令牌失效 401，角色缺权限点 403，跨组织或已软删除 404（403 先于 404，"
        "不泄漏资源是否存在）。"
    )
    lines.append(
        "2. 默认拒绝：令牌里的角色若不在 `iam_role` 中，其权限集为空，任何接口都返回 403 "
        "并留痕，不会因为「未登记」而被放行。"
    )
    lines.append(
        "3. 数据范围：本单所有角色均为 org 范围（`data_scope=org`）；跨组织读写一律 404。"
        "更细的 site 级范围由 S2-IAM 提供，本单不重复实现。"
    )
    lines.append(
        "4. 拒绝留痕：`taxonomy_audit_log` 记录 actor/role/权限点/方法/路径/decision，"
        "被拒绝的写请求也会留 `decision=deny` 行，便于审计与追责。"
    )
    lines.append(
        "5. 测试：`python -m pytest tests/test_permission_matrix.py` 覆盖 7 角色 × 8 接口 "
        "全部 56 个组合；`tests/test_write_permission_403.py` 覆盖验收第 3 条。"
    )
    lines.append("")
    return "\n".join(lines)


def render_csv() -> str:
    rows = matrix()
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["role_code", "role_name", "permission_code", "granted"])
    for role in ROLES:
        for permission in PERMISSIONS:
            writer.writerow(
                [role.code, role.name, permission.code,
                 "yes" if rows[role.code][permission.code] else "no"]
            )
    return buffer.getvalue()


def main() -> None:
    docs = ROOT / "docs"
    docs.mkdir(exist_ok=True)
    (docs / "permission-matrix.md").write_text(render_markdown(), encoding="utf-8", newline="\n")
    (docs / "permission-matrix.csv").write_text(render_csv(), encoding="utf-8", newline="\n")
    print("已生成 docs/permission-matrix.md 与 docs/permission-matrix.csv")


if __name__ == "__main__":
    main()
