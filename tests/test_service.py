"""Тесты бизнес-логики CareService (без HTTP и без запуска сервера).

Все даты фиксированные: «сегодня» = 2026-12-16, его подставляет фикстура today.
"""

from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from app.errors import ConflictError, InvalidDataError, NotFoundError
from app.models import (
    CustomTaskCreate,
    PlantCreate,
    PlantUpdate,
    TaskKind,
    TaskStatus,
)


# --------------------------------------------------------------------- помощники


def make_plant(service, today: date, **overrides):
    """Создать растение с разумными значениями по умолчанию."""
    data = {
        "name": "Монстера",
        "watering_interval_days": 3,
        "fertilizing_interval_days": 14,
    }
    data.update(overrides)
    return service.create_plant(PlantCreate(**data), today=today)


def task_of(service, plant_id: int, kind: TaskKind):
    """Единственная ожидающая задача растения указанного вида."""
    found = [
        task
        for task in service.list_tasks(plant_id)
        if task.status is TaskStatus.PENDING and task.kind is kind
    ]
    assert len(found) == 1, f"Ожидалась одна задача {kind}, найдено: {found}"
    return found[0]


# --------------------------------------------------------------------- создание


class TestCreatePlant:
    def test_schedules_watering_and_fertilizing(self, service, today):
        plant = make_plant(service, today)

        assert plant.last_watered_on == today
        assert plant.last_fertilized_on == today
        assert [
            (t.kind, t.title, t.due_date, t.status) for t in service.list_tasks(plant.id)
        ] == [
            (
                TaskKind.WATERING,
                "Полить «Монстера»",
                today + timedelta(days=3),
                TaskStatus.PENDING,
            ),
            (
                TaskKind.FERTILIZING,
                "Подкормить «Монстера»",
                today + timedelta(days=14),
                TaskStatus.PENDING,
            ),
        ]

    def test_without_fertilizing_schedules_only_watering(self, service, today):
        plant = make_plant(service, today, fertilizing_interval_days=None)

        assert plant.last_fertilized_on is None
        assert [t.kind for t in service.list_tasks(plant.id)] == [TaskKind.WATERING]

    def test_uses_given_last_watered_date(self, service, today):
        last_watered = today - timedelta(days=2)
        plant = make_plant(service, today, last_watered_on=last_watered)

        assert task_of(service, plant.id, TaskKind.WATERING).due_date == last_watered + timedelta(days=3)

    def test_empty_name_or_zero_interval_rejected(self):
        with pytest.raises(ValidationError):
            PlantCreate(name="   ", watering_interval_days=3)
        with pytest.raises(ValidationError):
            PlantCreate(name="Монстера", watering_interval_days=0)


# --------------------------------------------------------------------- выполнение


class TestCompleteTask:
    def test_watering_completion_updates_plant_and_creates_next_task(self, service, today):
        plant = make_plant(service, today)
        task = task_of(service, plant.id, TaskKind.WATERING)
        done_on = task.due_date  # выполнили ровно в срок

        done = service.complete_task(task.id, today=done_on)

        assert done.status is TaskStatus.DONE
        assert done.completed_on == done_on
        assert service.get_plant(plant.id).last_watered_on == done_on

        next_task = task_of(service, plant.id, TaskKind.WATERING)
        assert next_task.id != task.id
        assert next_task.due_date == done_on + timedelta(days=3)
        assert next_task.title == "Полить «Монстера»"

    def test_fertilizing_completion_updates_plant_and_creates_next_task(self, service, today):
        plant = make_plant(service, today)
        task = task_of(service, plant.id, TaskKind.FERTILIZING)
        done_on = today + timedelta(days=14)

        service.complete_task(task.id, today=done_on)

        assert service.get_plant(plant.id).last_fertilized_on == done_on
        assert task_of(service, plant.id, TaskKind.FERTILIZING).due_date == done_on + timedelta(days=14)

    def test_overdue_watering_resets_countdown_from_completion_date(self, service, today):
        plant = make_plant(service, today)
        task = task_of(service, plant.id, TaskKind.WATERING)
        done_on = today + timedelta(days=10)  # опоздали на неделю

        service.complete_task(task.id, today=done_on)

        assert task_of(service, plant.id, TaskKind.WATERING).due_date == done_on + timedelta(days=3)

    def test_custom_task_completion_does_not_create_next_task(self, service, today):
        plant = make_plant(service, today, last_watered_on=today - timedelta(days=1))
        custom = service.create_custom_task(
            CustomTaskCreate(plant_id=plant.id, title="Пересадить", due_date=today)
        )
        tasks_before = len(service.list_tasks(plant.id))

        service.complete_task(custom.id, today=today)

        assert len(service.list_tasks(plant.id)) == tasks_before
        assert service.get_plant(plant.id).last_watered_on == today - timedelta(days=1)

    def test_completing_done_task_raises_conflict(self, service, today):
        plant = make_plant(service, today)
        task = task_of(service, plant.id, TaskKind.WATERING)
        service.complete_task(task.id, today=today)

        with pytest.raises(ConflictError):
            service.complete_task(task.id, today=today)

    def test_completing_missing_task_raises_not_found(self, service, today):
        with pytest.raises(NotFoundError):
            service.complete_task(999, today=today)


# --------------------------------------------------------------------- календарь


class TestCalendar:
    def test_default_period_is_seven_days(self, service, today):
        calendar = service.get_calendar(today=today)

        assert calendar.from_date == today
        assert calendar.to_date == today + timedelta(days=6)

    def test_includes_tasks_due_inside_period(self, service, today):
        make_plant(service, today)

        calendar = service.get_calendar(today=today)

        # полив (today+3) попадает в неделю, подкормка (today+14) — нет
        assert [(e.kind, e.due_date, e.overdue) for e in calendar.items] == [
            (TaskKind.WATERING, today + timedelta(days=3), False)
        ]

    def test_overdue_pending_task_is_shown_outside_period(self, service, today):
        make_plant(service, today)
        later = today + timedelta(days=8)

        calendar = service.get_calendar(today=later)

        # полив (today+3) просрочен и виден несмотря на то, что вне периода,
        # а подкормка (today+14) попадает в конец периода и ещё не просрочена
        assert [(e.kind, e.due_date, e.overdue) for e in calendar.items] == [
            (TaskKind.WATERING, today + timedelta(days=3), True),
            (TaskKind.FERTILIZING, today + timedelta(days=14), False),
        ]

    def test_completed_task_is_not_shown_as_overdue(self, service, today):
        plant = make_plant(service, today)
        task = task_of(service, plant.id, TaskKind.WATERING)
        service.complete_task(task.id, today=task.due_date)

        calendar = service.get_calendar(today=task.due_date + timedelta(days=1))

        assert [(e.due_date, e.status, e.overdue) for e in calendar.items] == [
            (task.due_date + timedelta(days=3), TaskStatus.PENDING, False)
        ]

    def test_explicit_period_and_filter_by_plant(self, service, today):
        make_plant(service, today, name="Монстера")
        second = make_plant(service, today, name="Фикус", fertilizing_interval_days=None)
        custom = service.create_custom_task(
            CustomTaskCreate(title="Купить грунт", due_date=today + timedelta(days=2))
        )

        calendar = service.get_calendar(
            start=today,
            end=today + timedelta(days=5),
            plant_id=second.id,
            today=today,
        )
        assert [(e.kind, e.plant_id) for e in calendar.items] == [
            (TaskKind.WATERING, second.id)
        ]

        # без фильтра по растению видна и общая разовая задача (без растения)
        all_items = service.get_calendar(
            start=today, end=today + timedelta(days=5), today=today
        ).items
        assert (TaskKind.CUSTOM, None, custom.id) in [
            (e.kind, e.plant_id, e.id) for e in all_items
        ]

    def test_rejects_end_before_start(self, service, today):
        with pytest.raises(InvalidDataError):
            service.get_calendar(start=today, end=today - timedelta(days=1), today=today)

    def test_rejects_too_long_period(self, service, today):
        with pytest.raises(InvalidDataError):
            service.get_calendar(start=today, end=today + timedelta(days=366), today=today)

    def test_unknown_plant_filter_raises_not_found(self, service, today):
        with pytest.raises(NotFoundError):
            service.get_calendar(plant_id=999, today=today)


# --------------------------------------------------------------------- изменение


class TestUpdatePlant:
    def test_changing_watering_interval_reschedules_pending_task(self, service, today):
        plant = make_plant(service, today)

        service.update_plant(plant.id, PlantUpdate(watering_interval_days=5), today=today)

        assert task_of(service, plant.id, TaskKind.WATERING).due_date == today + timedelta(days=5)

    def test_changing_fertilizing_interval_reschedules_pending_task(self, service, today):
        plant = make_plant(service, today)

        service.update_plant(plant.id, PlantUpdate(fertilizing_interval_days=30), today=today)

        assert task_of(service, plant.id, TaskKind.FERTILIZING).due_date == today + timedelta(days=30)

    def test_disabling_fertilizing_removes_pending_task(self, service, today):
        plant = make_plant(service, today)

        updated = service.update_plant(
            plant.id, PlantUpdate(fertilizing_interval_days=None), today=today
        )

        assert updated.fertilizing_interval_days is None
        assert updated.last_fertilized_on is None
        assert all(t.kind is not TaskKind.FERTILIZING for t in service.list_tasks(plant.id))

    def test_enabling_fertilizing_starts_countdown_from_today(self, service, today):
        plant = make_plant(service, today, fertilizing_interval_days=None)

        updated = service.update_plant(
            plant.id, PlantUpdate(fertilizing_interval_days=10), today=today
        )

        assert updated.last_fertilized_on == today
        assert task_of(service, plant.id, TaskKind.FERTILIZING).due_date == today + timedelta(days=10)

    def test_rename_updates_pending_task_titles(self, service, today):
        plant = make_plant(service, today)
        service.complete_task(task_of(service, plant.id, TaskKind.WATERING).id, today=today)

        service.update_plant(plant.id, PlantUpdate(name="Монстера большая"), today=today)

        assert task_of(service, plant.id, TaskKind.WATERING).title == "Полить «Монстера большая»"
        assert task_of(service, plant.id, TaskKind.FERTILIZING).title == "Подкормить «Монстера большая»"

    def test_update_without_fields_changes_nothing(self, service, today):
        plant = make_plant(service, today)

        assert service.update_plant(plant.id, PlantUpdate(), today=today) == plant

    def test_null_required_field_raises_invalid_data(self, service, today):
        plant = make_plant(service, today)

        with pytest.raises(InvalidDataError):
            service.update_plant(plant.id, PlantUpdate(name=None), today=today)

    def test_update_missing_plant_raises_not_found(self, service, today):
        with pytest.raises(NotFoundError):
            service.update_plant(999, PlantUpdate(name="Фикус"), today=today)


# --------------------------------------------------------------------- удаление


class TestDelete:
    def test_delete_custom_task(self, service, today):
        custom = service.create_custom_task(CustomTaskCreate(title="Купить грунт", due_date=today))

        service.delete_custom_task(custom.id)

        assert service.list_tasks() == []

    def test_delete_recurring_task_is_forbidden(self, service, today):
        plant = make_plant(service, today)
        task = task_of(service, plant.id, TaskKind.WATERING)

        with pytest.raises(ConflictError):
            service.delete_custom_task(task.id)

    def test_delete_missing_task_raises_not_found(self, service):
        with pytest.raises(NotFoundError):
            service.delete_custom_task(999)

    def test_delete_plant_removes_its_tasks_only(self, service, today):
        first = make_plant(service, today, name="Монстера")
        second = make_plant(service, today, name="Фикус")

        service.delete_plant(first.id)

        assert [p.id for p in service.list_plants()] == [second.id]
        assert {t.plant_id for t in service.list_tasks()} == {second.id}

    def test_delete_missing_plant_raises_not_found(self, service):
        with pytest.raises(NotFoundError):
            service.delete_plant(999)


# --------------------------------------------------------------------- разовые задачи


class TestCustomTasks:
    def test_created_as_pending_custom(self, service, today):
        task = service.create_custom_task(CustomTaskCreate(title="Пересадить", due_date=today))

        assert task.kind is TaskKind.CUSTOM
        assert task.plant_id is None
        assert task.status is TaskStatus.PENDING
        assert task.completed_on is None

    def test_with_unknown_plant_raises_not_found(self, service, today):
        with pytest.raises(NotFoundError):
            service.create_custom_task(
                CustomTaskCreate(plant_id=999, title="Пересадить", due_date=today)
            )

    def test_list_tasks_filtered_by_plant(self, service, today):
        first = make_plant(service, today, name="Монстера")
        second = make_plant(service, today, name="Фикус")
        service.create_custom_task(CustomTaskCreate(title="Купить грунт", due_date=today))

        assert {t.plant_id for t in service.list_tasks(first.id)} == {first.id}
        assert len(service.list_tasks()) == 5
        assert len(service.list_tasks(second.id)) == 2
