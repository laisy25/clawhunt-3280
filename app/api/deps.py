"""FastAPI 依赖：令牌鉴权 → 角色 → 权限点校验（默认拒绝）。"""

from __future__ import annotations

from typing import Iterator

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import RolePermission
from app.errors import forbidden, unauthorized
from app.iam.catalog import permissions_for_role
from app.iam.tokens import Principal
from app.services import audit


def get_session(request: Request) -> Iterator[Session]:
    factory = request.app.state.session_factory
    with factory() as session:
        yield session


def _bearer(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    return token.strip()


def get_principal(request: Request) -> Principal:
    token = _bearer(request)
    if token is None:
        raise unauthorized("missing_token", "缺少 Bearer 令牌")
    directory: dict[str, Principal] = request.app.state.tokens
    principal = directory.get(token)
    if principal is None:
        raise unauthorized("unknown_token", "令牌无效或已吊销")
    if principal.expired:
        raise unauthorized("token_expired", "令牌已过期，请重新登录")
    return principal


def load_role_permissions(session: Session, role_code: str) -> frozenset[str]:
    """以库里 iam_role_permission 为准；同时与代码目录求交，防止种子被误删后越权。"""
    rows = session.execute(
        select(RolePermission.permission_code).where(RolePermission.role_code == role_code)
    ).scalars().all()
    return frozenset(rows) & permissions_for_role(role_code)


def require_permission(permission_code: str):
    """返回一个依赖：校验权限点，命中拒绝时先留痕再抛 403。"""

    def dependency(
        request: Request,
        principal: Principal = Depends(get_principal),
        session: Session = Depends(get_session),
    ) -> Principal:
        from uuid import UUID

        try:
            org_id = UUID(principal.org_id)
        except ValueError:
            org_id = None
        granted = load_role_permissions(session, principal.role)
        decision = audit.ALLOW if permission_code in granted else audit.DENY
        reason = "granted" if decision == audit.ALLOW else "role_missing_permission"
        audit.record_decision(
            request.app.state.session_factory,
            org_id=org_id,
            actor_id=principal.user_id,
            actor_role=principal.role,
            permission_code=permission_code,
            method=request.method,
            path=request.url.path,
            decision=decision,
            reason=reason,
            request_id=request.headers.get("x-request-id", ""),
        )
        if decision == audit.DENY:
            raise forbidden(permission_code, principal.role)
        return principal

    return dependency
