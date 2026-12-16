"""Эндпоинты для работы с растениями."""

from fastapi import APIRouter, Depends, Response, status

from ..deps import get_service
from ..models import ErrorResponse, Plant, PlantCreate, PlantUpdate, Task
from ..service import CareService

router = APIRouter(prefix="/plants", tags=["Растения"])

NOT_FOUND = {
    404: {"model": ErrorResponse, "description": "Растение с указанным id не найдено"}
}


@router.post(
    "",
    response_model=Plant,
    status_code=status.HTTP_201_CREATED,
    summary="Добавить растение",
    description=(
        "Создаёт растение и сразу планирует первые задачи: полив на дату "
        "«последний полив + интервал» и, если задан интервал подкормки, подкормку."
    ),
)
def create_plant(
    payload: PlantCreate, service: CareService = Depends(get_service)
) -> Plant:
    return service.create_plant(payload)


@router.get("", response_model=list[Plant], summary="Список растений")
def list_plants(service: CareService = Depends(get_service)) -> list[Plant]:
    return service.list_plants()


@router.get(
    "/{plant_id}",
    response_model=Plant,
    summary="Растение по id",
    responses=NOT_FOUND,
)
def get_plant(plant_id: int, service: CareService = Depends(get_service)) -> Plant:
    return service.get_plant(plant_id)


@router.patch(
    "/{plant_id}",
    response_model=Plant,
    summary="Изменить растение",
    description=(
        "Меняются только переданные поля. При смене интервала полива или "
        "подкормки срок ожидающей задачи пересчитывается; "
        "fertilizing_interval_days = null отключает подкормку."
    ),
    responses=NOT_FOUND,
)
def update_plant(
    plant_id: int,
    payload: PlantUpdate,
    service: CareService = Depends(get_service),
) -> Plant:
    return service.update_plant(plant_id, payload)


@router.delete(
    "/{plant_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Удалить растение вместе с его задачами",
    responses=NOT_FOUND,
)
def delete_plant(
    plant_id: int, service: CareService = Depends(get_service)
) -> Response:
    service.delete_plant(plant_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{plant_id}/tasks",
    response_model=list[Task],
    summary="Все задачи растения (включая выполненные)",
    responses=NOT_FOUND,
)
def list_plant_tasks(
    plant_id: int, service: CareService = Depends(get_service)
) -> list[Task]:
    return service.list_tasks(plant_id=plant_id)
