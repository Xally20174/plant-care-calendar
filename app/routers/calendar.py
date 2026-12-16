"""Эндпоинт календаря задач ухода."""

from datetime import date

from fastapi import APIRouter, Depends, Query

from ..deps import get_service
from ..models import Calendar, ErrorResponse
from ..service import CareService

router = APIRouter(prefix="/calendar", tags=["Календарь"])


@router.get(
    "",
    response_model=Calendar,
    summary="Календарь задач на период",
    description=(
        "Возвращает задачи со сроком внутри периода [start, end], а также все "
        "просроченные ожидающие задачи (с флагом overdue = true). "
        "По умолчанию период — 7 дней, начиная с сегодняшнего. "
        "Код 422 возвращается, если конец периода раньше начала или период "
        "длиннее 366 дней."
    ),
    responses={
        404: {
            "model": ErrorResponse,
            "description": "Растение с указанным plant_id не найдено",
        }
    },
)
def get_calendar(
    start: date | None = Query(
        default=None, description="Начало периода (по умолчанию — сегодня)"
    ),
    end: date | None = Query(
        default=None, description="Конец периода (по умолчанию — start + 6 дней)"
    ),
    plant_id: int | None = Query(
        default=None, description="Показать только задачи указанного растения"
    ),
    service: CareService = Depends(get_service),
) -> Calendar:
    return service.get_calendar(start=start, end=end, plant_id=plant_id)
