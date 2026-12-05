"""S2-IAM 接口桩：令牌 → 身份（user_id / role / org_id）。

真实环境把 `load_token_directory()` 换成 S2-IAM 的令牌自省接口即可，本文件之外
没有任何地方假设身份来源（对接点见 README「依赖与对接点」）。令牌目录里的用户
全部是虚构夹具，不含真实个人信息。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from app.iam.catalog import ROLE_CODES

DEFAULT_ORG = "11111111-1111-4111-8111-111111111111"
OTHER_ORG = "22222222-2222-4222-8222-222222222222"


@dataclass(frozen=True)
class Principal:
    user_id: str
    role: str
    org_id: str
    token: str
    expires_at: datetime | None = None

    @property
    def expired(self) -> bool:
        return self.expires_at is not None and self.expires_at <= datetime.now(timezone.utc)


def _iso(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def default_tokens() -> dict[str, dict]:
    """每个角色一个虚构账号（含跨组织的同名角色，用于数据范围测试）。"""
    rows: dict[str, dict] = {}
    for index, role in enumerate(ROLE_CODES, start=1):
        rows[f"tok_{role}"] = {
            "user_id": f"user-{role}-{index:02d}",
            "role": role,
            "org_id": DEFAULT_ORG,
        }
    rows["tok_operator_other_org"] = {
        "user_id": "user-operator-other",
        "role": "operator",
        "org_id": OTHER_ORG,
    }
    rows["tok_knowledge_admin_other_org"] = {
        "user_id": "user-knowledge-admin-other",
        "role": "knowledge_admin",
        "org_id": OTHER_ORG,
    }
    rows["tok_staff_expired"] = {
        "user_id": "user-staff-expired",
        "role": "staff",
        "org_id": DEFAULT_ORG,
        "expires_at": "2026-01-01T00:00:00+00:00",
    }
    rows["tok_operator_unknown_role"] = {
        "user_id": "user-ghost",
        "role": "outsourced_contractor",
        "org_id": DEFAULT_ORG,
    }
    return rows


def load_token_directory(path: str | None = None) -> dict[str, Principal]:
    raw = default_tokens()
    if path:
        overrides = json.loads(Path(path).read_text(encoding="utf-8"))
        for token, payload in overrides.items():
            raw[token] = payload
    directory: dict[str, Principal] = {}
    for token, payload in raw.items():
        directory[token] = Principal(
            user_id=payload["user_id"],
            role=payload["role"],
            org_id=payload["org_id"],
            token=token,
            expires_at=_iso(payload["expires_at"]) if payload.get("expires_at") else None,
        )
    return directory
