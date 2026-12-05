"""权限决策留痕。

用独立短会话写入，保证「被拒绝」也一定留痕：业务请求随后 4xx 回滚也不会带走
审计行。写审计失败只记 warning，不影响主流程（可用性优先，且日志里仍有记录）。
"""

from __future__ import annotations

import logging

from app.db.models import TaxonomyAuditLog

logger = logging.getLogger("taxonomy.audit")

ALLOW = "allow"
DENY = "deny"


def record_decision(
    session_factory,
    *,
    org_id,
    actor_id: str,
    actor_role: str,
    permission_code: str,
    method: str,
    path: str,
    decision: str,
    reason: str = "",
    noun: str = "",
    noun_id: str = "",
    request_id: str = "",
) -> None:
    try:
        with session_factory() as session:
            session.add(
                TaxonomyAuditLog(
                    org_id=org_id,
                    actor_id=actor_id,
                    actor_role=actor_role,
                    permission_code=permission_code,
                    method=method,
                    path=path,
                    decision=decision,
                    reason=reason,
                    noun=noun,
                    noun_id=noun_id,
                    request_id=request_id,
                )
            )
            session.commit()
    except Exception:  # pragma: no cover - 审计不阻断业务
        logger.warning(
            "审计写入失败 permission=%s role=%s decision=%s path=%s",
            permission_code,
            actor_role,
            decision,
            path,
            exc_info=True,
        )
