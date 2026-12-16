"""Эндпоинты для работы с задачами ухода."""

from fastapi import APIRouter, Depends, Query, Response, status

from ..deps import get_service
from ..models import CustomTaskCreate, ErrorResponse, Task
from ..service import CareService

router = APIRouter(prefix="/tasks", tags=["Задачи"])

PLANT_NOT_FOUND = {
    404: {"model": ErrorResponse, "description": "Растение с указанным id не найдено"}
}
TASK_NOT_FOUND = {
    404: {"model": ErrorResponse, "description": "Задача с указанным id не найдена"}
}


@router.post(
    "",
    response_model=Task,
    status_code=status.HTTP_201_CREATED,
    summary="Создать разовую задачу",
    description="Например, «Пересадить» или «Купить грунт». Может быть привязана к растению или быть общей.",
    responses=PLANT_NOT_FOUND,
)
def create_custom_task(
    payload: CustomTaskCreate, service: CareService = Depends(get_service)
) -> Task:
    return service.create_custom_task(payload)


@router.get(
    "",
    response_model=list[Task],
    summary="Список задач",
    responses=PLANT_NOT_FOUND,
)
def list_tasks(
    plant_id: int | None = Query(
        default=None, description="Показать только задачи указанного растения"
    ),
    service: CareService = Depends(get_service),
) -> list[Task]:
    return service.list_tasks(plant_id=plant_id)


@router.post(
    "/{task_id}/complete",
    response_model=Task,
    summary="Отметить задачу выполненной",
    description=(
        "Фиксирует дату выполнения. Для полива и подкормки обновляет дату "
        "последнего ухода у растения и создаёт следующую задачу по интервалу."
    ),
    responses={
        **TASK_NOT_FOUND,
        409: {"model": ErrorResponse, "description": "Задача уже выполнена"},
    },
)
def complete_task(
    task_id: int, service: CareService = Depends(get_service)
) -> Task:
    return service.complete_task(task_id)


@router.delete(
    "/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удалить разовую задачу",
    description="Регулярные задачи (полив, подкормка) вручную не удаляются — только вместе с растением.",
    responses={
        **TASK_NOT_FOUND,
        409: {
            "model": ErrorResponse,
            "description": "Задача регулярная: вручную удаляются только разовые задачи",
        },
    },
)
def delete_custom_task(
    task_id: int, service: CareService = Depends(get_service)
) -> Response:
    service.delete_custom_task(task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
