"""导出 OpenAPI 契约到 evidence/openapi.json。"""

from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.main import create_app  # noqa: E402


def main() -> None:
    app = create_app(session_factory=lambda: None)
    schema = app.openapi()
    path = ROOT / "evidence" / "openapi.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    paths = sorted(schema["paths"])
    print(f"已导出 {len(paths)} 个路径到 {path.relative_to(ROOT)}：")
    for item in paths:
        methods = ",".join(sorted(m.upper() for m in schema["paths"][item]))
        print(f"  {methods:18} {item}")


if __name__ == "__main__":
    main()
