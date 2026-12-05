"""请求体模型。"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class TermCreate(BaseModel):
    kind: Literal["dictionary", "tag"]
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    description: str = ""
    status: Literal["active", "disabled"] = "active"
    sort_order: int = 0


class TermUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = None
    status: Literal["active", "disabled"] | None = None
    sort_order: int | None = None
    code: str | None = None
    kind: str | None = None


class ProposalCreate(BaseModel):
    kind: Literal["dictionary", "tag"]
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    description: str = ""
    sort_order: int = 0


class ProposalReview(BaseModel):
    decision: Literal["approve", "reject"]
    note: str = ""


class ImportRow(BaseModel):
    kind: Literal["dictionary", "tag"]
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    description: str = ""
    sort_order: int = 0


class ImportRequest(BaseModel):
    terms: list[ImportRow]
    mode: Literal["upsert", "insert_only"] = "upsert"


JsonDict = dict[str, Any]
