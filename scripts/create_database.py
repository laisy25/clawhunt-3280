"""确保 DATABASE_URL 指向的业务库存在（CI 与首次本地部署用）。

用法：python scripts/create_database.py
"""

from __future__ import annotations

import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

DEFAULT = "postgresql+psycopg://postgres@127.0.0.1:5433/clawhunt3280"


def ensure(url: str) -> str:
    parsed = make_url(url)
    admin = create_engine(parsed.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            exists = conn.execute(
                text("select 1 from pg_database where datname = :name"),
                {"name": parsed.database},
            ).scalar()
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{parsed.database}"'))
                return f"created {parsed.database}"
            return f"{parsed.database} already exists"
    finally:
        admin.dispose()


def main() -> None:
    url = os.environ.get("DATABASE_URL", DEFAULT)
    print(ensure(url))


if __name__ == "__main__":
    main()
