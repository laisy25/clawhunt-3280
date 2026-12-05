"""一次性收集全部交付证据到 evidence/（UTF-8、LF）。

用法：python scripts/collect_evidence.py
"""

from __future__ import annotations

import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence"
PY = sys.executable


def env() -> dict[str, str]:
    values = dict(os.environ)
    values["PYTHONPATH"] = str(ROOT)
    values.setdefault(
        "DATABASE_URL", "postgresql+psycopg://postgres@127.0.0.1:5433/clawhunt3280"
    )
    values.setdefault(
        "TEST_DATABASE_URL", "postgresql+psycopg://postgres@127.0.0.1:5433/clawhunt3280_test"
    )
    values["PYTHONIOENCODING"] = "utf-8"
    return values


def run(args: list[str]) -> tuple[int, str]:
    completed = subprocess.run(
        args,
        cwd=ROOT,
        env=env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    output = (completed.stdout or "") + (completed.stderr or "")
    return completed.returncode, output


def write(name: str, text: str) -> None:
    EVIDENCE.mkdir(exist_ok=True)
    (EVIDENCE / name).write_text(text, encoding="utf-8", newline="\n")
    print(f"  -> evidence/{name} ({len(text)} 字符)")


def ensure_main_database() -> None:
    """证据脚本连的是业务库 clawhunt3280；首次运行先建库，避免采集因缺库中断。"""
    code, output = run([
        PY, "-c",
        "import os;"
        "from sqlalchemy import create_engine, text;"
        "from sqlalchemy.engine import make_url;"
        "url=os.environ['DATABASE_URL'];"
        "u=make_url(url);"
        "admin=create_engine(u.set(database='postgres'), isolation_level='AUTOCOMMIT');"
        "conn=admin.connect();"
        "exists=conn.execute(text('select 1 from pg_database where datname = :n'), {'n': u.database}).scalar();"
        "conn.execute(text(f'CREATE DATABASE \"{u.database}\"')) if not exists else None;"
        "conn.close(); admin.dispose(); print('database', u.database, 'ready')",
    ])
    print(f"  {output.strip()} (exit={code})")


def pg_version() -> None:
    code, output = run([
        PY, "-c",
        "from sqlalchemy import create_engine, text; import os;"
        "e=create_engine(os.environ['DATABASE_URL'],future=True);"
        "c=e.connect();"
        "print(c.execute(text('select version()')).scalar_one());"
        "print('current_database:', c.execute(text('select current_database()')).scalar_one());"
        "print('server_encoding:', c.execute(text('show server_encoding')).scalar_one());"
        "c.close(); e.dispose()",
    ])
    write("pg-version.txt", f"$ python -c <select version()>\n{output}\nexit={code}\n")


def migrations() -> None:
    lines = []
    for step in (
        ["-m", "alembic", "upgrade", "head"],
        ["-m", "alembic", "downgrade", "base"],
        ["-m", "alembic", "upgrade", "head"],
    ):
        code, output = run([PY, *step])
        lines.append(f"$ python {' '.join(step)}")
        lines.append(output.rstrip())
        lines.append(f"exit={code}\n")
        if code != 0:
            break
    write("migrate.txt", "\n".join(lines) + "\n")


def tests() -> None:
    code, output = run([PY, "-m", "pytest"])
    write("tests.txt", output + ("" if output.endswith("\n") else "\n"))
    print(f"  pytest exit={code}")
    if code != 0:
        raise SystemExit("pytest 未通过，停止收集证据")


def matrix() -> None:
    code, output = run([PY, "scripts/dump_matrix_from_db.py"])
    write("matrix-db.txt", output + f"\nexit={code}\n")
    if code != 0:
        raise SystemExit("库中授权与代码目录不一致")


def openapi() -> None:
    code, output = run([PY, "scripts/export_openapi.py"])
    write("openapi.txt", output + f"\nexit={code}\n")


def smoke() -> None:
    code, output = run([PY, "scripts/http_smoke.py"])
    write("http-smoke-console.txt", output + f"\nexit={code}\n")
    if code != 0:
        raise SystemExit("HTTP 冒烟未通过")


def main() -> None:
    print("收集证据：")
    ensure_main_database()
    pg_version()
    migrations()
    tests()
    matrix()
    openapi()
    smoke()
    print("完成")


if __name__ == "__main__":
    main()
