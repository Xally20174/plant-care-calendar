"""Работа с базой данных SQLite: подключение и схема.

База хранится в одном файле, поэтому не требует отдельного сервера
и легко упаковывается в Docker-контейнер вместе с приложением.
"""

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS plants (
    id                       INTEGER PRIMARY KEY AUTOINCREMENT,
    name                     TEXT    NOT NULL,
    species                  TEXT,
    location                 TEXT,
    watering_interval_days   INTEGER NOT NULL CHECK (watering_interval_days >= 1),
    fertilizing_interval_days INTEGER CHECK (fertilizing_interval_days IS NULL
                                             OR fertilizing_interval_days >= 1),
    last_watered_on          TEXT    NOT NULL,   -- дата в формате ISO: YYYY-MM-DD
    last_fertilized_on       TEXT,
    notes                    TEXT    NOT NULL DEFAULT '',
    created_at               TEXT    NOT NULL    -- момент создания, ISO 8601
);

CREATE TABLE IF NOT EXISTS tasks (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    plant_id     INTEGER REFERENCES plants(id) ON DELETE CASCADE,
    kind         TEXT    NOT NULL CHECK (kind IN ('watering', 'fertilizing', 'custom')),
    title        TEXT    NOT NULL,
    due_date     TEXT    NOT NULL,               -- срок выполнения, YYYY-MM-DD
    status       TEXT    NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'done')),
    completed_on TEXT,                           -- дата фактического выполнения
    created_at   TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tasks_status_due ON tasks (status, due_date);
CREATE INDEX IF NOT EXISTS idx_tasks_plant_kind ON tasks (plant_id, kind, status);
"""


class Database:
    """Файл базы данных SQLite.

    На каждую операцию открывается отдельное соединение; внутри
    ``with db.connect() as conn`` изменения фиксируются при успешном
    завершении блока и откатываются при исключении.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        # SQLite не проверяет внешние ключи по умолчанию — включаем вручную,
        # чтобы работало каскадное удаление задач вместе с растением.
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def default_db_path() -> Path:
    """Путь к файлу БД по умолчанию; можно переопределить переменной окружения."""
    return Path(os.environ.get("PLANT_CARE_DB", "data/plant_care.db"))
