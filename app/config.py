"""运行配置：全部来自环境变量，密钥不落盘。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str) -> str:
    value = os.environ.get(name, "").strip()
    return value or default


@dataclass(frozen=True)
class Settings:
    database_url: str = field(
        default_factory=lambda: _env(
            "DATABASE_URL",
            "postgresql+psycopg://postgres@127.0.0.1:5433/clawhunt3280",
        )
    )
    token_file: str = field(default_factory=lambda: _env("IAM_TOKEN_FILE", ""))
    default_org_id: str = field(
        default_factory=lambda: _env(
            "DEFAULT_ORG_ID", "11111111-1111-4111-8111-111111111111"
        )
    )
    sql_echo: bool = field(
        default_factory=lambda: _env("SQL_ECHO", "0").lower() in {"1", "true", "yes"}
    )

    @property
    def log_target(self) -> str:
        """日志只打库名，不打完整连接串（避免泄漏口令）。"""
        tail = self.database_url.rsplit("/", 1)[-1]
        return tail.split("?")[0]
