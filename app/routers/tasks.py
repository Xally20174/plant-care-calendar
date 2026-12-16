"""Эндпоинты для работы с задачами ухода."""

from fastapi import APIRouter, Depends, Query, Response, status

from ..deps import get_service
from ..models import CustomTaskCreate, Task
from ..service import CareService

router = APIRouter(prefix="/tasks", tags=["Задачи"])


@router.post(
    "",
    response_model=Task,
    status_code=status.HTTP_201_CREATED,
    summary="Создать разовую задачу",
    description="Например, «Пересадить» или «Купить грунт». Может быть привязана к растению или быть общей.",
)
def create_custom_task(
    payload: CustomTaskCreate, service: CareService = Depends(get_service)
) -> Task:
    return service.create_custom_task(payload)


@router.get("", response_model=list[Task], summary="Список задач")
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
)
def delete_custom_task(
    task_id: int, service: CareService = Depends(get_service)
) -> Response:
    service.delete_custom_task(task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
