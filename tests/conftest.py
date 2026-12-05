"""pytest 夹具：真 PostgreSQL 16 + Alembic 迁移 + 虚构令牌目录。"""

from __future__ import annotations

import os
import pathlib
import uuid
from datetime import datetime, timezone

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.db.models import TaxonomyProposal, TaxonomyTerm
from app.iam.catalog import ROLES
from app.iam.tokens import DEFAULT_ORG, OTHER_ORG, load_token_directory
from app.main import create_app

ROOT = pathlib.Path(__file__).resolve().parents[1]
TEST_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://postgres@127.0.0.1:5433/clawhunt3280_test",
)
ORG_ID = uuid.UUID(DEFAULT_ORG)
OTHER = uuid.UUID(OTHER_ORG)
SITE_ID = uuid.UUID("33333333-3333-4333-8333-333333333333")

# 与业务无关的固定 UUID：403 用例在鉴权阶段就该被挡下，不会碰库
GHOST_ID = "99999999-9999-4999-8999-999999999999"


def _ensure_database(url: str) -> None:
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
    finally:
        admin.dispose()


@pytest.fixture(scope="session")
def engine():
    _ensure_database(TEST_URL)
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", TEST_URL)
    command.upgrade(cfg, "head")
    eng = create_engine(TEST_URL, pool_pre_ping=True, future=True)
    yield eng
    eng.dispose()


@pytest.fixture(scope="session")
def session_factory(engine):
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)


@pytest.fixture(autouse=True)
def clean_business_tables(engine):
    """每个用例前清空业务表；IAM 种子保持不动（它由迁移负责）。"""
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE taxonomy_audit_log, taxonomy_proposal, taxonomy_term "
                "RESTART IDENTITY CASCADE"
            )
        )
    yield


@pytest.fixture(scope="session")
def token_directory():
    return load_token_directory()


@pytest.fixture()
def app(session_factory, token_directory):
    application = create_app(
        session_factory=session_factory, token_directory=token_directory
    )
    application.state.session_factory = session_factory
    return application


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client


def headers_for(role: str) -> dict[str, str]:
    return {"Authorization": f"Bearer tok_{role}"}


@pytest.fixture()
def auth():
    return headers_for


@pytest.fixture()
def make_term(session_factory):
    def _make(**overrides) -> TaxonomyTerm:
        values = dict(
            org_id=ORG_ID,
            site_id=SITE_ID,
            kind="tag",
            code="member-tier",
            name="会员等级",
            description="会员等级标签",
            status="active",
            sort_order=10,
            created_by="fixture",
            updated_by="fixture",
        )
        values.update(overrides)
        with session_factory() as session:
            term = TaxonomyTerm(**values)
            session.add(term)
            session.commit()
            session.refresh(term)
            return term

    return _make


@pytest.fixture()
def make_proposal(session_factory):
    def _make(**overrides) -> TaxonomyProposal:
        values = dict(
            org_id=ORG_ID,
            kind="tag",
            code="industry-cluster",
            name="产业集群",
            payload={"description": "产业集群标签", "sort_order": 20},
            status="pending",
            proposed_by="fixture-proposer",
            proposed_role="operator",
            created_by="fixture-proposer",
            updated_by="fixture-proposer",
        )
        values.update(overrides)
        with session_factory() as session:
            proposal = TaxonomyProposal(**values)
            session.add(proposal)
            session.commit()
            session.refresh(proposal)
            return proposal

    return _make


@pytest.fixture()
def audit_rows(session_factory):
    def _rows(**filters):
        sql = (
            "select actor_id, actor_role, permission_code, method, path, decision, reason "
            "from taxonomy_audit_log"
        )
        clauses, params = [], {}
        for key, value in filters.items():
            clauses.append(f"{key} = :{key}")
            params[key] = value
        if clauses:
            sql += " where " + " and ".join(clauses)
        sql += " order by id"
        with session_factory() as session:
            return [dict(row._mapping) for row in session.execute(text(sql), params)]

    return _rows


@pytest.fixture()
def db_session(session_factory):
    with session_factory() as session:
        yield session


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


ROLE_CODES = tuple(role.code for role in ROLES)
