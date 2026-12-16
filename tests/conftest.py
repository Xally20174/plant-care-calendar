"""Общие фикстуры тестов."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.db import Database
from app.main import create_app
from app.service import CareService


@pytest.fixture
def today() -> date:
    """Фиксированная «сегодняшняя» дата, чтобы тесты логики были детерминированными."""
    return date(2026, 12, 16)


@pytest.fixture
def service(tmp_path):
    """CareService на отдельной временной базе данных (не трогает рабочую БД)."""
    return CareService(Database(tmp_path / "test.db"))


@pytest.fixture
def client(tmp_path):
    """HTTP-клиент к приложению на отдельной временной базе данных."""
    app = create_app(tmp_path / "api_test.db")
    with TestClient(app) as test_client:
        yield test_client
