"""从库里导出授权矩阵并与代码目录比对，用于证明「迁移种子没有漂移」。

用法：python scripts/dump_matrix_from_db.py [--out evidence/matrix-from-db.csv]
退出码 1 表示库与目录不一致（CI/验收可直接用）。
"""

from __future__ import annotations

import csv
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, text  # noqa: E402

from app.iam.catalog import PERMISSIONS, ROLES  # noqa: E402


def main() -> int:
    url = os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://postgres@127.0.0.1:5433/clawhunt3280_test",
    )
    out = ROOT / "evidence" / "matrix-from-db.csv"
    if "--out" in sys.argv:
        out = pathlib.Path(sys.argv[sys.argv.index("--out") + 1])

    engine = create_engine(url, future=True)
    with engine.connect() as conn:
        role_codes = [r for (r,) in conn.execute(text("select code from iam_role order by code"))]
        points = [p for (p,) in conn.execute(
            text("select code from iam_permission_point order by sort_order")
        )]
        grants = {
            (role, permission)
            for role, permission in conn.execute(
                text("select role_code, permission_code from iam_role_permission")
            )
        }
    engine.dispose()

    expected = {
        (role.code, permission.code)
        for permission in PERMISSIONS
        for role in ROLES
        if role.code in permission.granted_roles
    }
    missing = expected - grants
    extra = grants - expected

    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["role_code", "permission_code", "granted"])
        for role in role_codes:
            for point in points:
                writer.writerow([role, point, "yes" if (role, point) in grants else "no"])

    print(f"库中角色 {len(role_codes)} 个：{', '.join(role_codes)}")
    print(f"库中权限点 {len(points)} 个：{', '.join(points)}")
    print(f"库中授权 {len(grants)} 条 / 目录期望 {len(expected)} 条")
    if missing or extra:
        print(f"MISMATCH missing={sorted(missing)} extra={sorted(extra)}")
        return 1
    print(f"OK 种子与代码目录一致，已导出 {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
