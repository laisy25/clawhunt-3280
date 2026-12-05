"""统一错误结构与异常。"""

from __future__ import annotations

from typing import Any


class ApiError(Exception):
    """业务错误：统一由 main.py 的异常处理器转成 {"error": {...}}。"""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details or {}

    def payload(self) -> dict[str, Any]:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "details": self.details,
            }
        }


def unauthorized(reason: str, message: str) -> ApiError:
    return ApiError(401, "unauthorized", message, {"reason": reason})


def forbidden(permission: str, role: str, message: str | None = None) -> ApiError:
    return ApiError(
        403,
        "forbidden",
        message or f"角色 {role} 缺少权限点 {permission}",
        {"required_permission": permission, "role": role},
    )


def not_found(noun: str, noun_id: str) -> ApiError:
    return ApiError(404, "not_found", f"{noun} 不存在或不在当前组织范围内", {"id": noun_id})


def conflict(code: str, message: str, details: dict[str, Any] | None = None) -> ApiError:
    return ApiError(409, code, message, details)


def validation_error(message: str, details: dict[str, Any] | None = None) -> ApiError:
    return ApiError(422, "validation_error", message, details)
