"""字典与标签中心业务实现（权限校验在 api/deps.py，此处只管领域规则）。"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import TaxonomyProposal, TaxonomyTerm
from app.errors import conflict, not_found, validation_error

KINDS = ("dictionary", "tag")
STATUSES = ("active", "disabled")
CODE_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")
PROPOSAL_DECISIONS = ("approve", "reject")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _escape_like(value: str) -> str:
    """ILIKE 通配符转义：% _ \\ 均转义，避免用户输入变成通配。"""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def term_to_dict(term: TaxonomyTerm) -> dict[str, Any]:
    return {
        "id": str(term.id),
        "org_id": str(term.org_id),
        "site_id": str(term.site_id) if term.site_id else None,
        "kind": term.kind,
        "code": term.code,
        "name": term.name,
        "description": term.description,
        "status": term.status,
        "sort_order": term.sort_order,
        "created_at": term.created_at.isoformat() if term.created_at else None,
        "created_by": term.created_by,
        "updated_at": term.updated_at.isoformat() if term.updated_at else None,
        "updated_by": term.updated_by,
        "deleted_at": term.deleted_at.isoformat() if term.deleted_at else None,
    }


def proposal_to_dict(proposal: TaxonomyProposal) -> dict[str, Any]:
    return {
        "id": str(proposal.id),
        "org_id": str(proposal.org_id),
        "kind": proposal.kind,
        "code": proposal.code,
        "name": proposal.name,
        "payload": proposal.payload,
        "status": proposal.status,
        "proposed_by": proposal.proposed_by,
        "proposed_role": proposal.proposed_role,
        "reviewed_by": proposal.reviewed_by,
        "reviewed_at": proposal.reviewed_at.isoformat() if proposal.reviewed_at else None,
        "review_note": proposal.review_note,
        "term_id": str(proposal.term_id) if proposal.term_id else None,
        "created_at": proposal.created_at.isoformat() if proposal.created_at else None,
    }


def _validate_kind(kind: str) -> str:
    if kind not in KINDS:
        raise validation_error("kind 只允许 dictionary 或 tag", {"kind": kind})
    return kind


def _validate_code(code: str) -> str:
    code = (code or "").strip().lower()
    if not CODE_RE.match(code):
        raise validation_error(
            "code 需为 1–64 位小写字母/数字/-_. 且以字母或数字开头", {"code": code}
        )
    return code


def _validate_name(name: str) -> str:
    name = (name or "").strip()
    if not 1 <= len(name) <= 128:
        raise validation_error("name 长度需在 1–128 字符", {"name": name})
    return name


def _live_term(session: Session, org_id: uuid.UUID, code: str) -> TaxonomyTerm | None:
    return session.execute(
        select(TaxonomyTerm).where(
            TaxonomyTerm.org_id == org_id,
            TaxonomyTerm.code == code,
            TaxonomyTerm.deleted_at.is_(None),
        )
    ).scalar_one_or_none()


def create_term(
    session: Session, org_id: uuid.UUID, actor: str, payload: dict[str, Any]
) -> TaxonomyTerm:
    kind = _validate_kind(payload.get("kind", ""))
    code = _validate_code(payload.get("code", ""))
    name = _validate_name(payload.get("name", ""))
    status = payload.get("status", "active")
    if status not in STATUSES:
        raise validation_error("status 只允许 active 或 disabled", {"status": status})
    if _live_term(session, org_id, code) is not None:
        raise conflict("code_conflict", f"词条编码 {code} 已存在", {"code": code})

    term = TaxonomyTerm(
        org_id=org_id,
        kind=kind,
        code=code,
        name=name,
        description=str(payload.get("description", "")),
        status=status,
        sort_order=int(payload.get("sort_order", 0)),
        created_by=actor,
        updated_by=actor,
    )
    session.add(term)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise conflict("code_conflict", f"词条编码 {code} 已存在（并发写入）", {"code": code})
    session.refresh(term)
    return term


def get_term(session: Session, org_id: uuid.UUID, term_id: uuid.UUID) -> TaxonomyTerm:
    term = session.execute(
        select(TaxonomyTerm).where(
            TaxonomyTerm.id == term_id,
            TaxonomyTerm.org_id == org_id,
            TaxonomyTerm.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if term is None:
        raise not_found("词条", str(term_id))
    return term


def list_terms(
    session: Session,
    org_id: uuid.UUID,
    *,
    kind: str | None = None,
    q: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[TaxonomyTerm], int]:
    if kind is not None and kind not in KINDS:
        raise validation_error("kind 只允许 dictionary 或 tag", {"kind": kind})
    if status is not None and status not in STATUSES:
        raise validation_error("status 只允许 active 或 disabled", {"status": status})
    limit = max(1, min(int(limit), 200))
    offset = max(0, int(offset))

    conditions = [TaxonomyTerm.org_id == org_id, TaxonomyTerm.deleted_at.is_(None)]
    if kind:
        conditions.append(TaxonomyTerm.kind == kind)
    if status:
        conditions.append(TaxonomyTerm.status == status)
    if q:
        pattern = f"%{_escape_like(q)}%"
        # ctype=C 的实例上 pg_trgm 不产出汉字 trigram，这里统一走 ILIKE + ESCAPE
        conditions.append(
            TaxonomyTerm.name.ilike(pattern, escape="\\")
            | TaxonomyTerm.code.ilike(pattern, escape="\\")
        )
    total = session.execute(
        select(func.count()).select_from(TaxonomyTerm).where(*conditions)
    ).scalar_one()
    items = session.execute(
        select(TaxonomyTerm)
        .where(*conditions)
        .order_by(TaxonomyTerm.sort_order, TaxonomyTerm.created_at, TaxonomyTerm.code)
        .limit(limit)
        .offset(offset)
    ).scalars().all()
    return list(items), int(total)


def update_term(
    session: Session,
    org_id: uuid.UUID,
    actor: str,
    term_id: uuid.UUID,
    payload: dict[str, Any],
) -> TaxonomyTerm:
    term = get_term(session, org_id, term_id)
    if "kind" in payload and payload["kind"] != term.kind:
        raise validation_error("kind 不允许修改；如需换类请停用后新建", {"kind": payload["kind"]})
    if "code" in payload and _validate_code(payload["code"]) != term.code:
        raise validation_error("code 不允许修改", {"code": payload["code"]})
    if "name" in payload:
        term.name = _validate_name(payload["name"])
    if "description" in payload:
        term.description = str(payload["description"])
    if "status" in payload:
        if payload["status"] not in STATUSES:
            raise validation_error("status 只允许 active 或 disabled", {"status": payload["status"]})
        term.status = payload["status"]
    if "sort_order" in payload:
        term.sort_order = int(payload["sort_order"])
    term.updated_by = actor
    term.updated_at = _now()
    session.commit()
    session.refresh(term)
    return term


def delete_term(
    session: Session, org_id: uuid.UUID, actor: str, term_id: uuid.UUID
) -> None:
    term = get_term(session, org_id, term_id)
    term.deleted_at = _now()
    term.updated_by = actor
    session.commit()


def create_proposal(
    session: Session, org_id: uuid.UUID, principal, payload: dict[str, Any]
) -> TaxonomyProposal:
    kind = _validate_kind(payload.get("kind", ""))
    code = _validate_code(payload.get("code", ""))
    name = _validate_name(payload.get("name", ""))
    if _live_term(session, org_id, code) is not None:
        raise conflict("code_conflict", f"词条编码 {code} 已存在，无需提议", {"code": code})
    proposal = TaxonomyProposal(
        org_id=org_id,
        kind=kind,
        code=code,
        name=name,
        payload={"description": str(payload.get("description", "")),
                 "sort_order": int(payload.get("sort_order", 0))},
        status="pending",
        proposed_by=principal.user_id,
        proposed_role=principal.role,
        created_by=principal.user_id,
        updated_by=principal.user_id,
    )
    session.add(proposal)
    session.commit()
    session.refresh(proposal)
    return proposal


def get_proposal(
    session: Session, org_id: uuid.UUID, proposal_id: uuid.UUID
) -> TaxonomyProposal:
    proposal = session.execute(
        select(TaxonomyProposal).where(
            TaxonomyProposal.id == proposal_id,
            TaxonomyProposal.org_id == org_id,
            TaxonomyProposal.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if proposal is None:
        raise not_found("提案", str(proposal_id))
    return proposal


def review_proposal(
    session: Session,
    org_id: uuid.UUID,
    reviewer,
    proposal_id: uuid.UUID,
    decision: str,
    note: str = "",
) -> TaxonomyProposal:
    if decision not in PROPOSAL_DECISIONS:
        raise validation_error("decision 只允许 approve 或 reject", {"decision": decision})
    proposal = get_proposal(session, org_id, proposal_id)
    if proposal.status != "pending":
        raise conflict(
            "already_reviewed",
            f"提案已处理（当前 {proposal.status}），不能重复审核",
            {"proposal_id": str(proposal_id), "status": proposal.status},
        )
    proposal.status = "approved" if decision == "approve" else "rejected"
    proposal.reviewed_by = reviewer.user_id
    proposal.reviewed_at = _now()
    proposal.review_note = note or ""
    proposal.updated_by = reviewer.user_id

    if decision == "approve":
        existing = _live_term(session, org_id, proposal.code)
        if existing is not None:
            session.rollback()
            raise conflict(
                "code_conflict",
                f"词条编码 {proposal.code} 已存在，无法通过审核",
                {"code": proposal.code},
            )
        term = TaxonomyTerm(
            org_id=org_id,
            kind=proposal.kind,
            code=proposal.code,
            name=proposal.name,
            description=str(proposal.payload.get("description", "")),
            status="active",
            sort_order=int(proposal.payload.get("sort_order", 0) or 0),
            created_by=reviewer.user_id,
            updated_by=reviewer.user_id,
        )
        session.add(term)
        session.flush()
        proposal.term_id = term.id
    session.commit()
    session.refresh(proposal)
    return proposal


def import_terms(
    session: Session,
    org_id: uuid.UUID,
    actor: str,
    terms: list[dict[str, Any]],
    *,
    mode: str = "upsert",
) -> dict[str, int]:
    """初始导入：按 (org_id, code) 幂等落库；软删除的同 code 词条会被恢复。

    mode=upsert：存在则更新名称/描述/排序并恢复；mode=insert_only：已存在则跳过。
    """
    if mode not in ("upsert", "insert_only"):
        raise validation_error("mode 只允许 upsert 或 insert_only", {"mode": mode})
    if not isinstance(terms, list):
        raise validation_error("terms 必须是数组")
    created = updated = skipped = 0
    for row in terms:
        kind = _validate_kind(str(row.get("kind", "")))
        code = _validate_code(str(row.get("code", "")))
        name = _validate_name(str(row.get("name", "")))
        existing = session.execute(
            select(TaxonomyTerm).where(
                TaxonomyTerm.org_id == org_id, TaxonomyTerm.code == code
            )
        ).scalar_one_or_none()
        if existing is None:
            session.add(
                TaxonomyTerm(
                    org_id=org_id,
                    kind=kind,
                    code=code,
                    name=name,
                    description=str(row.get("description", "")),
                    status="active",
                    sort_order=int(row.get("sort_order", 0) or 0),
                    created_by=actor,
                    updated_by=actor,
                )
            )
            created += 1
            continue
        if mode == "insert_only" and existing.deleted_at is None:
            skipped += 1
            continue
        existing.kind = kind
        existing.name = name
        existing.description = str(row.get("description", ""))
        existing.sort_order = int(row.get("sort_order", 0) or 0)
        existing.status = "active"
        existing.deleted_at = None
        existing.updated_by = actor
        existing.updated_at = _now()
        updated += 1
    session.commit()
    return {
        "created": created,
        "updated": updated,
        "skipped": skipped,
        "total": len(terms),
    }
