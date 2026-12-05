"""引擎与会话工厂。"""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import Settings


def build_engine(settings: Settings):
    return create_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        future=True,
        echo=settings.sql_echo,
    )


def build_session_factory(engine):
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)
