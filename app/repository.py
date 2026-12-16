"""Слой доступа к данным: SQL-запросы к таблицам plants и tasks.

Репозитории не содержат бизнес-правил — только чтение и запись.
Даты передаются как ISO-строки (YYYY-MM-DD) и моменты времени — как ISO 8601.
"""

import sqlite3
from typing import Any

# Столбцы, которые разрешено менять в UPDATE (защита от подстановки имён полей).
PLANT_EDITABLE_COLUMNS = frozenset(
    {
        "name",
        "species",
        "location",
        "watering_interval_days",
        "fertilizing_interval_days",
        "last_watered_on",
        "last_fertilized_on",
        "notes",
    }
)
TASK_EDITABLE_COLUMNS = frozenset({"title", "due_date", "status", "completed_on"})


class PlantRepository:
    """Запросы к таблице растений."""

    def add(self, conn: sqlite3.Connection, **fields: Any) -> int:
        cur = conn.execute(
            """
            INSERT INTO plants (
                name, species, location, watering_interval_days,
                fertilizing_interval_days, last_watered_on, last_fertilized_on,
                notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                fields["name"],
                fields["species"],
                fields["location"],
                fields["watering_interval_days"],
                fields["fertilizing_interval_days"],
                fields["last_watered_on"],
                fields["last_fertilized_on"],
                fields["notes"],
                fields["created_at"],
            ),
        )
        return int(cur.lastrowid)

    def get(self, conn: sqlite3.Connection, plant_id: int) -> dict[str, Any] | None:
        row = conn.execute("SELECT * FROM plants WHERE id = ?", (plant_id,)).fetchone()
        return dict(row) if row is not None else None

    def list(self, conn: sqlite3.Connection) -> list[dict[str, Any]]:
        rows = conn.execute("SELECT * FROM plants ORDER BY id").fetchall()
        return [dict(row) for row in rows]

    def update(
        self, conn: sqlite3.Connection, plant_id: int, changes: dict[str, Any]
    ) -> None:
        if not changes:
            return
        unknown = set(changes) - PLANT_EDITABLE_COLUMNS
        if unknown:
            raise ValueError(f"Неизвестные поля растения: {sorted(unknown)}")
        assignments = ", ".join(f"{column} = ?" for column in changes)
        conn.execute(
            f"UPDATE plants SET {assignments} WHERE id = ?",
            (*changes.values(), plant_id),
        )

    def delete(self, conn: sqlite3.Connection, plant_id: int) -> None:
        conn.execute("DELETE FROM plants WHERE id = ?", (plant_id,))


class TaskRepository:
    """Запросы к таблице задач ухода."""

    def add(
        self,
        conn: sqlite3.Connection,
        *,
        plant_id: int | None,
        kind: str,
        title: str,
        due_date: str,
        created_at: str,
    ) -> int:
        cur = conn.execute(
            """
            INSERT INTO tasks (plant_id, kind, title, due_date, status, completed_on, created_at)
            VALUES (?, ?, ?, ?, 'pending', NULL, ?)
            """,
            (plant_id, kind, title, due_date, created_at),
        )
        return int(cur.lastrowid)

    def get(self, conn: sqlite3.Connection, task_id: int) -> dict[str, Any] | None:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return dict(row) if row is not None else None

    def list(
        self, conn: sqlite3.Connection, plant_id: int | None = None
    ) -> list[dict[str, Any]]:
        if plant_id is None:
            rows = conn.execute(
                "SELECT * FROM tasks ORDER BY due_date, id"
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM tasks WHERE plant_id = ? ORDER BY due_date, id",
                (plant_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def update(
        self, conn: sqlite3.Connection, task_id: int, changes: dict[str, Any]
    ) -> None:
        if not changes:
            return
        unknown = set(changes) - TASK_EDITABLE_COLUMNS
        if unknown:
            raise ValueError(f"Неизвестные поля задачи: {sorted(unknown)}")
        assignments = ", ".join(f"{column} = ?" for column in changes)
        conn.execute(
            f"UPDATE tasks SET {assignments} WHERE id = ?",
            (*changes.values(), task_id),
        )

    def delete(self, conn: sqlite3.Connection, task_id: int) -> None:
        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))

    def find_pending(
        self, conn: sqlite3.Connection, plant_id: int, kind: str
    ) -> dict[str, Any] | None:
        row = conn.execute(
            """
            SELECT * FROM tasks
            WHERE plant_id = ? AND kind = ? AND status = 'pending'
            ORDER BY id LIMIT 1
            """,
            (plant_id, kind),
        ).fetchone()
        return dict(row) if row is not None else None

    def mark_done(
        self, conn: sqlite3.Connection, task_id: int, completed_on: str
    ) -> None:
        conn.execute(
            "UPDATE tasks SET status = 'done', completed_on = ? WHERE id = ?",
            (completed_on, task_id),
        )

    def delete_pending(
        self, conn: sqlite3.Connection, plant_id: int, kind: str
    ) -> None:
        conn.execute(
            "DELETE FROM tasks WHERE plant_id = ? AND kind = ? AND status = 'pending'",
            (plant_id, kind),
        )

    def rename_pending(
        self, conn: sqlite3.Connection, plant_id: int, kind: str, title: str
    ) -> None:
        conn.execute(
            "UPDATE tasks SET title = ? WHERE plant_id = ? AND kind = ? AND status = 'pending'",
            (title, plant_id, kind),
        )

    def list_for_calendar(
        self,
        conn: sqlite3.Connection,
        start: str,
        end: str,
        plant_id: int | None = None,
    ) -> list[dict[str, Any]]:
        """Задачи на период [start, end] плюс все просроченные ожидающие задачи."""
        sql = """
            SELECT * FROM tasks
            WHERE (due_date BETWEEN ? AND ? OR (status = 'pending' AND due_date < ?))
        """
        params: list[Any] = [start, end, start]
        if plant_id is not None:
            sql += " AND plant_id = ?"
            params.append(plant_id)
        sql += " ORDER BY due_date, id"
        rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]
