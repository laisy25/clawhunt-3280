"""应用工厂：装配会话、令牌目录、路由与统一错误结构。"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.router import router
from app.config import Settings
from app.db.session import build_engine, build_session_factory
from app.errors import ApiError
from app.iam.tokens import load_token_directory

logger = logging.getLogger("taxonomy")
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")


def create_app(
    settings: Settings | None = None,
    *,
    session_factory=None,
    token_directory=None,
) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(
        title="字典与标签中心 · 权限矩阵（S2-TAX-019）",
        version="1.0.0",
        description="taxonomy.read / propose / review / write / import_init 五个权限点",
    )

    if session_factory is None:
        engine = build_engine(settings)
        app.state.engine = engine
        app.state.session_factory = build_session_factory(engine)
    else:
        app.state.engine = None
        app.state.session_factory = session_factory

    app.state.tokens = token_directory or load_token_directory(
        settings.token_file or None
    )
    app.state.settings = settings
    logger.info("数据库 %s（连接串仅记录库名）", settings.log_target)

    @app.exception_handler(ApiError)
    async def api_error_handler(_request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(status_code=exc.status, content=exc.payload())

    @app.exception_handler(RequestValidationError)
    async def validation_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": "请求体校验失败",
                    "details": {"errors": exc.errors()},
                }
            },
        )

    @app.get("/healthz", tags=["ops"])
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(router)
    return app


app = create_app()
