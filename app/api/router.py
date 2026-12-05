"""字典与标签中心接口（8 个关键接口，全部挂权限点）。"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api import schemas
from app.api.deps import get_session, require_permission
from app.errors import validation_error
from app.iam.catalog import ENDPOINTS
from app.iam.tokens import Principal
from app.services import taxonomy as service

router = APIRouter(prefix="/api/v1/taxonomy", tags=["taxonomy"])

_PERMISSION = {e.key: e.permission for e in ENDPOINTS}


def _org(principal: Principal) -> uuid.UUID:
    try:
        return uuid.UUID(principal.org_id)
    except ValueError as exc:
        raise validation_error("令牌中的 org_id 不是合法 UUID") from exc


def _term_id(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except ValueError as exc:
        raise validation_error("term_id 需为 UUID", {"term_id": raw}) from exc


@router.get("/terms", summary="词条列表（taxonomy.read）")
def list_terms(
    kind: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=64),
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: Principal = Depends(require_permission(_PERMISSION["read_list"])),
    session: Session = Depends(get_session),
):
    items, total = service.list_terms(
        session,
        _org(principal),
        kind=kind,
        q=q,
        status=status_filter,
        limit=limit,
        offset=offset,
    )
    return {
        "items": [service.term_to_dict(t) for t in items],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/terms/{term_id}", summary="词条详情（taxonomy.read）")
def get_term(
    term_id: str,
    principal: Principal = Depends(require_permission(_PERMISSION["read_detail"])),
    session: Session = Depends(get_session),
):
    return service.term_to_dict(service.get_term(session, _org(principal), _term_id(term_id)))


@router.post("/proposals", status_code=status.HTTP_201_CREATED, summary="提交提案（taxonomy.propose）")
def create_proposal(
    body: schemas.ProposalCreate,
    principal: Principal = Depends(require_permission(_PERMISSION["propose"])),
    session: Session = Depends(get_session),
):
    proposal = service.create_proposal(session, _org(principal), principal, body.model_dump())
    return service.proposal_to_dict(proposal)


@router.post(
    "/proposals/{proposal_id}/review",
    summary="审核提案（taxonomy.review）",
)
def review_proposal(
    proposal_id: str,
    body: schemas.ProposalReview,
    principal: Principal = Depends(require_permission(_PERMISSION["review"])),
    session: Session = Depends(get_session),
):
    proposal = service.review_proposal(
        session, _org(principal), principal, _term_id(proposal_id), body.decision, body.note
    )
    return service.proposal_to_dict(proposal)


@router.post("/terms", status_code=status.HTTP_201_CREATED, summary="新增词条（taxonomy.write）")
def create_term(
    body: schemas.TermCreate,
    principal: Principal = Depends(require_permission(_PERMISSION["write_create"])),
    session: Session = Depends(get_session),
):
    term = service.create_term(session, _org(principal), principal.user_id, body.model_dump())
    return service.term_to_dict(term)


@router.patch("/terms/{term_id}", summary="修改词条（taxonomy.write）")
def update_term(
    term_id: str,
    body: schemas.TermUpdate,
    principal: Principal = Depends(require_permission(_PERMISSION["write_update"])),
    session: Session = Depends(get_session),
):
    term = service.update_term(
        session,
        _org(principal),
        principal.user_id,
        _term_id(term_id),
        body.model_dump(exclude_unset=True),
    )
    return service.term_to_dict(term)


@router.delete("/terms/{term_id}", status_code=status.HTTP_204_NO_CONTENT,
               summary="软删除词条（taxonomy.write）")
def delete_term(
    term_id: str,
    principal: Principal = Depends(require_permission(_PERMISSION["write_delete"])),
    session: Session = Depends(get_session),
):
    service.delete_term(session, _org(principal), principal.user_id, _term_id(term_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/import/init", summary="初始导入（taxonomy.import_init）")
def import_init(
    body: schemas.ImportRequest,
    principal: Principal = Depends(require_permission(_PERMISSION["import_init"])),
    session: Session = Depends(get_session),
):
    result = service.import_terms(
        session,
        _org(principal),
        principal.user_id,
        [row.model_dump() for row in body.terms],
        mode=body.mode,
    )
    result["mode"] = body.mode
    return result
