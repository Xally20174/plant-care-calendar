"""Общие зависимости FastAPI."""

from fastapi import Request

from .service import CareService


def get_service(request: Request) -> CareService:
    """Вернуть сервис, созданный при старте приложения (хранится в app.state)."""
    return request.app.state.service
