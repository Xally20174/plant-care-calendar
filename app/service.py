"""Бизнес-логика «Календаря ухода за растениями».

Правила работы с данными
------------------------
1. У растения всегда есть одна ожидающая задача на полив и (если задан
   интервал подкормки) одна ожидающая задача на подкормку.
2. Срок ожидающей задачи = дата последнего выполнения + интервал в днях.
   Поэтому при создании растения задачи появляются сразу, а при изменении
   интервала — пересчитываются.
3. Отметка задачи выполненной фиксирует дату выполнения и создаёт следующую
   задачу того же вида со сроком «дата выполнения + текущий интервал».
   Последняя дата полива/подкормки хранится в самом растении.
4. Просроченной считается ожидающая задача, срок которой раньше сегодняшнего.
   Просроченные задачи всегда попадают в календарь, даже если их срок
   вне выбранного периода.
5. Разовые задачи (kind = custom) создаются вручную, привязаны к растению
   или ко всей коллекции; после выполнения следующие за ними не создаются.
6. Удалить вручную можно только разовую задачу. Регулярные задачи удаляются
   автоматически вместе с растением.
"""

from datetime import date, datetime, timedelta, timezone
from typing import Any

import sqlite3

from .db import Database
from .errors import ConflictError, InvalidDataError, NotFoundError
from .models import (
    Calendar,
    CalendarEntry,
    CustomTaskCreate,
    Plant,
    PlantCreate,
    PlantUpdate,
    Task,
    TaskKind,
    TaskStatus,
)
from .repository import PlantRepository, TaskRepository

DEFAULT_CALENDAR_DAYS = 7
MAX_CALENDAR_DAYS = 366


def _now_iso() -> str:
    """Текущий момент в UTC в формате ISO 8601 (секундная точность)."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _recurring_title(kind: TaskKind, plant_name: str) -> str:
    """Заголовок регулярной задачи по виду ухода и имени растения."""
    if kind is TaskKind.FERTILIZING:
        return f"Подкормить «{plant_name}»"
    return f"Полить «{plant_name}»"


class CareService:
    """Сервис — единственное место, где живут правила предметной области."""

    def __init__(self, db: Database):
        self.db = db
        self.plants = PlantRepository()
        self.tasks = TaskRepository()

    # ------------------------------------------------------------------ растения

    def create_plant(self, data: PlantCreate, today: date | None = None) -> Plant:
        """Добавить растение и сразу запланировать первые задачи ухода."""
        today = today or date.today()
        now = _now_iso()

        last_watered = data.last_watered_on or today
        last_fertilized: date | None = None
        if data.fertilizing_interval_days is not None:
            last_fertilized = data.last_fertilized_on or today

        with self.db.connect() as conn:
            plant_id = self.plants.add(
                conn,
                name=data.name,
                species=data.species,
                location=data.location,
                watering_interval_days=data.watering_interval_days,
                fertilizing_interval_days=data.fertilizing_interval_days,
                last_watered_on=last_watered.isoformat(),
                last_fertilized_on=(
                    last_fertilized.isoformat() if last_fertilized else None
                ),
                notes=data.notes,
                created_at=now,
            )

            # Первая задача на полив: дата последнего полива + интервал.
            self._schedule_pending(
                conn,
                plant_id,
                TaskKind.WATERING,
                last_watered + timedelta(days=data.watering_interval_days),
                data.name,
                now,
            )

            # Первая задача на подкормку — если подкормка вообще нужна.
            if last_fertilized is not None:
                self._schedule_pending(
                    conn,
                    plant_id,
                    TaskKind.FERTILIZING,
                    last_fertilized + timedelta(days=data.fertilizing_interval_days),
                    data.name,
                    now,
                )

            row = self.plants.get(conn, plant_id)

        return Plant.model_validate(row)

    def get_plant(self, plant_id: int) -> Plant:
        with self.db.connect() as conn:
            return Plant.model_validate(self._require_plant(conn, plant_id))

    def list_plants(self) -> list[Plant]:
        with self.db.connect() as conn:
            return [Plant.model_validate(row) for row in self.plants.list(conn)]

    def update_plant(
        self, plant_id: int, data: PlantUpdate, today: date | None = None
    ) -> Plant:
        """Изменить переданные поля растения и пересчитать ожидающие задачи."""
        today = today or date.today()
        now = _now_iso()
        changes = data.model_dump(exclude_unset=True)

        with self.db.connect() as conn:
            plant = self._require_plant(conn, plant_id)

            for field in ("name", "watering_interval_days", "notes"):
                if field in changes and changes[field] is None:
                    raise InvalidDataError(f"Поле «{field}» не может быть пустым")

            if not changes:
                return Plant.model_validate(plant)

            # Пустые строки в необязательных полях считаем как «не указано».
            for field in ("species", "location"):
                if changes.get(field) == "":
                    changes[field] = None

            self.plants.update(conn, plant_id, changes)
            updated = self.plants.get(conn, plant_id)

            # Переименовали растение — обновляем заголовки его ожидающих задач.
            if "name" in changes and changes["name"] != plant["name"]:
                for kind in (TaskKind.WATERING, TaskKind.FERTILIZING):
                    self.tasks.rename_pending(
                        conn,
                        plant_id,
                        kind.value,
                        _recurring_title(kind, updated["name"]),
                    )

            # Сменили интервал полива — переносим ожидающую задачу на полив.
            if "watering_interval_days" in changes:
                due = date.fromisoformat(updated["last_watered_on"]) + timedelta(
                    days=updated["watering_interval_days"]
                )
                self._schedule_pending(
                    conn,
                    plant_id,
                    TaskKind.WATERING,
                    due,
                    updated["name"],
                    now,
                )

            # Сменили интервал подкормки.
            if "fertilizing_interval_days" in changes:
                interval = updated["fertilizing_interval_days"]
                if interval is None:
                    # Подкормка отключена — убираем ожидающую задачу.
                    self.tasks.delete_pending(
                        conn, plant_id, TaskKind.FERTILIZING.value
                    )
                    self.plants.update(
                        conn, plant_id, {"last_fertilized_on": None}
                    )
                else:
                    last = updated["last_fertilized_on"]
                    if last is None:
                        # Подкормка включена впервые — отсчёт от сегодня.
                        last = today.isoformat()
                        self.plants.update(
                            conn, plant_id, {"last_fertilized_on": last}
                        )
                    due = date.fromisoformat(last) + timedelta(days=interval)
                    self._schedule_pending(
                        conn,
                        plant_id,
                        TaskKind.FERTILIZING,
                        due,
                        updated["name"],
                        now,
                    )

            row = self.plants.get(conn, plant_id)

        return Plant.model_validate(row)

    def delete_plant(self, plant_id: int) -> None:
        """Удалить растение; его задачи удаляются каскадно (ON DELETE CASCADE)."""
        with self.db.connect() as conn:
            self._require_plant(conn, plant_id)
            self.plants.delete(conn, plant_id)

    # ------------------------------------------------------------------ задачи

    def create_custom_task(
        self, data: CustomTaskCreate, today: date | None = None
    ) -> Task:
        """Создать разовую задачу (например, «Пересадить»)."""
        now = _now_iso()
        with self.db.connect() as conn:
            if data.plant_id is not None:
                self._require_plant(conn, data.plant_id)
            task_id = self.tasks.add(
                conn,
                plant_id=data.plant_id,
                kind=TaskKind.CUSTOM.value,
                title=data.title,
                due_date=data.due_date.isoformat(),
                created_at=now,
            )
            row = self.tasks.get(conn, task_id)
        return Task.model_validate(row)

    def complete_task(self, task_id: int, today: date | None = None) -> Task:
        """Отметить задачу выполненной.

        Для полива и подкормки дополнительно обновляется дата последнего
        выполнения у растения и создаётся следующая задача по интервалу.
        """
        today = today or date.today()
        now = _now_iso()

        with self.db.connect() as conn:
            task = self.tasks.get(conn, task_id)
            if task is None:
                raise NotFoundError(f"Задача с id={task_id} не найдена")
            if task["status"] == TaskStatus.DONE.value:
                raise ConflictError(f"Задача с id={task_id} уже выполнена")

            self.tasks.mark_done(conn, task_id, today.isoformat())

            kind = TaskKind(task["kind"])
            if kind is not TaskKind.CUSTOM and task["plant_id"] is not None:
                plant = self.plants.get(conn, task["plant_id"])
                if plant is not None:
                    self._complete_recurring(conn, plant, kind, today, now)

            row = self.tasks.get(conn, task_id)

        return Task.model_validate(row)

    def delete_custom_task(self, task_id: int) -> None:
        """Удалить разовую задачу (регулярные задачи вручную не удаляются)."""
        with self.db.connect() as conn:
            task = self.tasks.get(conn, task_id)
            if task is None:
                raise NotFoundError(f"Задача с id={task_id} не найдена")
            if task["kind"] != TaskKind.CUSTOM.value:
                raise ConflictError(
                    "Удалить вручную можно только разовую задачу; "
                    "регулярные задачи удаляются вместе с растением"
                )
            self.tasks.delete(conn, task_id)

    def list_tasks(self, plant_id: int | None = None) -> list[Task]:
        """Все задачи (или задачи одного растения), включая выполненные."""
        with self.db.connect() as conn:
            if plant_id is not None:
                self._require_plant(conn, plant_id)
            return [Task.model_validate(row) for row in self.tasks.list(conn, plant_id)]

    # ------------------------------------------------------------------ календарь

    def get_calendar(
        self,
        start: date | None = None,
        end: date | None = None,
        plant_id: int | None = None,
        today: date | None = None,
    ) -> Calendar:
        """Задачи на период [start, end] и все просроченные ожидающие задачи.

        По умолчанию период — 7 дней, начиная с сегодняшнего.
        """
        today = today or date.today()
        start = start or today
        end = end or start + timedelta(days=DEFAULT_CALENDAR_DAYS - 1)

        if end < start:
            raise InvalidDataError("Дата окончания периода раньше даты начала")
        if (end - start).days + 1 > MAX_CALENDAR_DAYS:
            raise InvalidDataError(
                f"Период календаря не может превышать {MAX_CALENDAR_DAYS} дней"
            )

        with self.db.connect() as conn:
            if plant_id is not None:
                self._require_plant(conn, plant_id)
            rows = self.tasks.list_for_calendar(
                conn, start.isoformat(), end.isoformat(), plant_id
            )

        items = [
            CalendarEntry(
                **row,
                overdue=(
                    row["status"] == TaskStatus.PENDING.value
                    and date.fromisoformat(row["due_date"]) < today
                ),
            )
            for row in rows
        ]
        return Calendar(from_date=start, to_date=end, items=items)

    # ------------------------------------------------------------------ внутреннее

    def _require_plant(
        self, conn: sqlite3.Connection, plant_id: int
    ) -> dict[str, Any]:
        plant = self.plants.get(conn, plant_id)
        if plant is None:
            raise NotFoundError(f"Растение с id={plant_id} не найдено")
        return plant

    def _schedule_pending(
        self,
        conn: sqlite3.Connection,
        plant_id: int,
        kind: TaskKind,
        due_date: date,
        plant_name: str,
        now: str,
    ) -> None:
        """Поставить/перенести ожидающую регулярную задачу растения.

        Если ожидающая задача этого вида уже есть — меняем ей срок,
        иначе создаём новую.
        """
        pending = self.tasks.find_pending(conn, plant_id, kind.value)
        if pending is None:
            self.tasks.add(
                conn,
                plant_id=plant_id,
                kind=kind.value,
                title=_recurring_title(kind, plant_name),
                due_date=due_date.isoformat(),
                created_at=now,
            )
        else:
            self.tasks.update(
                conn, pending["id"], {"due_date": due_date.isoformat()}
            )

    def _complete_recurring(
        self,
        conn: sqlite3.Connection,
        plant: dict[str, Any],
        kind: TaskKind,
        completed_on: date,
        now: str,
    ) -> None:
        """Обновить дату последнего ухода и запланировать следующую задачу."""
        if kind is TaskKind.WATERING:
            interval = plant["watering_interval_days"]
            self.plants.update(
                conn,
                plant["id"],
                {"last_watered_on": completed_on.isoformat()},
            )
        else:
            interval = plant["fertilizing_interval_days"]
            self.plants.update(
                conn,
                plant["id"],
                {"last_fertilized_on": completed_on.isoformat()},
            )

        if interval is None:
            return

        self._schedule_pending(
            conn,
            plant["id"],
            kind,
            completed_on + timedelta(days=interval),
            plant["name"],
            now,
        )
