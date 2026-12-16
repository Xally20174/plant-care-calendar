"""Pydantic-модели предметной области «Календарь ухода за растениями».

Две основные сущности:
- Plant  — растение в коллекции с интервалами ухода;
- Task   — задача ухода (полив, подкормка или разовая задача).
"""

from datetime import date, datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class TaskKind(str, Enum):
    """Вид задачи ухода."""

    WATERING = "watering"
    FERTILIZING = "fertilizing"
    CUSTOM = "custom"


class TaskStatus(str, Enum):
    """Статус задачи."""

    PENDING = "pending"
    DONE = "done"


class PlantBase(BaseModel):
    """Общие поля растения, которые задаются при создании."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(
        min_length=1,
        max_length=100,
        description="Имя растения в коллекции, например «Монстера у окна»",
    )
    species: str | None = Field(
        default=None, max_length=100, description="Вид или сорт растения"
    )
    location: str | None = Field(
        default=None, max_length=100, description="Где стоит растение, например «Гостиная»"
    )
    watering_interval_days: int = Field(
        ge=1, le=365, description="Интервал полива в днях"
    )
    fertilizing_interval_days: int | None = Field(
        default=None,
        ge=1,
        le=365,
        description="Интервал подкормки в днях; null — подкормка не планируется",
    )
    notes: str = Field(default="", max_length=1000, description="Заметки о растении")


class PlantCreate(PlantBase):
    """Данные для добавления растения в коллекцию."""

    last_watered_on: date | None = Field(
        default=None,
        description="Дата последнего полива; если не указана — берётся сегодняшняя",
    )
    last_fertilized_on: date | None = Field(
        default=None,
        description="Дата последней подкормки; если не указана — берётся сегодняшняя",
    )


class PlantUpdate(BaseModel):
    """Частичное изменение растения: меняются только переданные поля.

    Даты последнего полива и подкормки напрямую не меняются — они
    обновляются только при отметке задач выполненными.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=100)
    species: str | None = Field(default=None, max_length=100)
    location: str | None = Field(default=None, max_length=100)
    watering_interval_days: int | None = Field(default=None, ge=1, le=365)
    fertilizing_interval_days: int | None = Field(
        default=None,
        ge=1,
        le=365,
        description="Новый интервал подкормки; null отключает подкормку",
    )
    notes: str | None = Field(default=None, max_length=1000)


class ErrorResponse(BaseModel):
    """Тело ответа при ошибке (404, 409, 422 от бизнес-логики)."""

    detail: str


class Plant(BaseModel):
    """Растение, как оно хранится в базе."""

    id: int
    name: str
    species: str | None
    location: str | None
    watering_interval_days: int
    fertilizing_interval_days: int | None
    last_watered_on: date
    last_fertilized_on: date | None
    notes: str
    created_at: datetime


class CustomTaskCreate(BaseModel):
    """Данные для разовой задачи ухода."""

    model_config = ConfigDict(str_strip_whitespace=True)

    plant_id: int | None = Field(
        default=None, description="Растение; null — общая задача без привязки"
    )
    title: str = Field(
        min_length=1, max_length=200, description="Что сделать, например «Пересадить»"
    )
    due_date: date = Field(description="Дата, к которой задачу нужно выполнить")


class Task(BaseModel):
    """Задача ухода."""

    id: int
    plant_id: int | None
    kind: TaskKind
    title: str
    due_date: date
    status: TaskStatus
    completed_on: date | None
    created_at: datetime


class CalendarEntry(Task):
    """Задача в календаре с признаком просроченности."""

    overdue: bool = Field(
        description="Задача не выполнена, а её срок уже раньше сегодняшнего дня"
    )


class Calendar(BaseModel):
    """Календарь задач за период."""

    from_date: date
    to_date: date
    items: list[CalendarEntry]
