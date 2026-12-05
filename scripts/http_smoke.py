"""真 uvicorn + 真 PostgreSQL 的 HTTP 冒烟：把 403/201 的实际状态码写进证据。

用法：python scripts/http_smoke.py [--port 5800]
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import threading
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import uvicorn  # noqa: E402

from app.config import Settings  # noqa: E402
from app.db.session import build_engine, build_session_factory  # noqa: E402
from app.main import create_app  # noqa: E402


def request(base: str, method: str, path: str, token: str | None, body: dict | None = None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(f"{base}{path}", data=data, method=method)
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if data:
        req.add_header("Content-Type", "application/json")
    # 打本地回环，显式禁用环境代理（等价于 requests 的 trust_env=False）
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=10) as response:
            raw = response.read().decode("utf-8")
            return response.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        return exc.code, (json.loads(raw) if raw else None)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=5800)
    args = parser.parse_args()

    settings = Settings()
    engine = build_engine(settings)
    app = create_app(settings, session_factory=build_session_factory(engine))
    config = uvicorn.Config(app, host="127.0.0.1", port=args.port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base = f"http://127.0.0.1:{args.port}"
    for _ in range(100):
        try:
            status, _ = request(base, "GET", "/healthz", None)
            if status == 200:
                break
        except Exception:
            time.sleep(0.1)
    else:
        print("服务未在 10 秒内就绪")
        return 1

    lines: list[str] = []
    failures = 0

    def step(label: str, method: str, path: str, token: str | None,
             body: dict | None, expected: int) -> None:
        nonlocal failures
        status, payload = request(base, method, path, token, body)
        ok = status == expected
        failures += 0 if ok else 1
        detail = ""
        if isinstance(payload, dict) and "error" in payload:
            detail = json.dumps(payload["error"].get("details", {}), ensure_ascii=False)
        lines.append(
            f"{'PASS' if ok else 'FAIL'} {method:6} {path:44} 期望 {expected} 实际 {status} {detail}"
        )

    try:
        step("health", "GET", "/healthz", None, None, 200)
        step("staff read", "GET", "/api/v1/taxonomy/terms", "tok_staff", None, 200)
        step("staff write denied", "POST", "/api/v1/taxonomy/terms", "tok_staff",
             {"kind": "tag", "code": "smoke-denied", "name": "冒烟拒绝"}, 403)
        step("operator write denied", "POST", "/api/v1/taxonomy/terms", "tok_operator",
             {"kind": "tag", "code": "smoke-denied-2", "name": "冒烟拒绝 2"}, 403)
        step("knowledge_admin create", "POST", "/api/v1/taxonomy/terms",
             "tok_knowledge_admin",
             {"kind": "tag", "code": "smoke-created", "name": "冒烟新增"}, 201)
        step("operator propose", "POST", "/api/v1/taxonomy/proposals", "tok_operator",
             {"kind": "tag", "code": "smoke-proposal", "name": "冒烟提案"}, 201)
        step("system_admin import", "POST", "/api/v1/taxonomy/import/init",
             "tok_system_admin",
             {"terms": [{"kind": "dictionary", "code": "smoke-industry", "name": "行业"}]},
             200)
        step("missing token", "GET", "/api/v1/taxonomy/terms", None, None, 401)
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        engine.dispose()

    report = "\n".join(lines)
    path = ROOT / "evidence" / "http-smoke.txt"
    path.parent.mkdir(exist_ok=True)
    path.write_text(report + "\n", encoding="utf-8", newline="\n")
    print(report)
    print(f"\n{'OK' if failures == 0 else f'{failures} 条失败'} -> {path.relative_to(ROOT)}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
