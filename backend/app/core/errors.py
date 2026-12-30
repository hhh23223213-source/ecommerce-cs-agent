"""Uniform API error helper: raise HTTPException with {"code", "message"} detail."""

from __future__ import annotations

from fastapi import HTTPException


def api_error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


def not_found(message: str = "资源不存在") -> HTTPException:
    return api_error(404, "not_found", message)


def forbidden(message: str = "无权访问该资源") -> HTTPException:
    return api_error(403, "forbidden", message)


def conflict(code: str, message: str) -> HTTPException:
    return api_error(409, code, message)
