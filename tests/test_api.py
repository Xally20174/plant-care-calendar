"""HTTP-тесты REST API через TestClient (на отдельной временной БД).

В отличие от test_service.py, здесь приложение поднимается целиком: проверяются
маршруты, коды ответов, сериализация JSON и преобразование доменных ошибок.
"""

from datetime import date, timedelta

import pytest  # noqa: F401  (фикстуры pytest подключаются через conftest.py)


def create_plant(client, **overrides) -> dict:
    """Создать растение через API и вернуть его JSON."""
    payload = {
        "name": "Монстера",
        "watering_interval_days": 3,
        "fertilizing_interval_days": 14,
    }
    payload.update(overrides)
    response = client.post("/plants", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def plant_tasks(client, plant_id: int) -> list[dict]:
    response = client.get(f"/plants/{plant_id}/tasks")
    assert response.status_code == 200
    return response.json()


def pending_task(client, plant_id: int, kind: str) -> dict:
    """Единственная ожидающая задача растения указанного вида."""
    found = [
        t
        for t in plant_tasks(client, plant_id)
        if t["kind"] == kind and t["status"] == "pending"
    ]
    assert len(found) == 1, found
    return found[0]


# --------------------------------------------------------------------- сервис


class TestServiceEndpoints:
    def test_health(self, client):
        assert client.get("/health").json() == {"status": "ok"}

    def test_openapi_lists_main_paths(self, client):
        paths = client.get("/openapi.json").json()["paths"]
        expected = {
            "/health",
            "/plants",
            "/plants/{plant_id}",
            "/plants/{plant_id}/tasks",
            "/tasks",
            "/tasks/{task_id}",
            "/tasks/{task_id}/complete",
            "/calendar",
        }
        assert expected <= set(paths)


# --------------------------------------------------------------------- растения


class TestPlantsApi:
    def test_create_returns_plant_and_creates_tasks(self, client):
        plant = create_plant(client, name="Монстера", location="Гостиная")

        assert plant["id"] == 1
        assert plant["name"] == "Монстера"
        assert plant["location"] == "Гостиная"
        assert plant["last_watered_on"] == date.today().isoformat()

        tasks = plant_tasks(client, plant["id"])
        assert [(t["kind"], t["title"], t["status"]) for t in tasks] == [
            ("watering", "Полить «Монстера»", "pending"),
            ("fertilizing", "Подкормить «Монстера»", "pending"),
        ]

    def test_list_and_get(self, client):
        create_plant(client, name="Монстера")
        second = create_plant(client, name="Фикус", fertilizing_interval_days=None)

        assert [p["name"] for p in client.get("/plants").json()] == ["Монстера", "Фикус"]
        assert client.get(f"/plants/{second['id']}").json()["name"] == "Фикус"

    def test_create_validation_errors(self, client):
        response = client.post(
            "/plants", json={"name": "  ", "watering_interval_days": 0}
        )

        assert response.status_code == 422
        invalid_fields = {error["loc"][-1] for error in response.json()["detail"]}
        assert invalid_fields == {"name", "watering_interval_days"}

    def test_get_missing_returns_404(self, client):
        response = client.get("/plants/999")

        assert response.status_code == 404
        assert "999" in response.json()["detail"]

    def test_patch_reschedules_pending_task(self, client):
        plant = create_plant(client)

        response = client.patch(
            f"/plants/{plant['id']}",
            json={"watering_interval_days": 5, "location": "Кухня"},
        )

        assert response.status_code == 200
        body = response.json()
        assert body["watering_interval_days"] == 5
        assert body["location"] == "Кухня"
        watering = pending_task(client, plant["id"], "watering")
        expected_due = date.fromisoformat(plant["last_watered_on"]) + timedelta(days=5)
        assert watering["due_date"] == expected_due.isoformat()

    def test_patch_missing_returns_404(self, client):
        assert client.patch("/plants/999", json={"name": "Фикус"}).status_code == 404

    def test_delete_removes_plant_and_its_tasks(self, client):
        plant = create_plant(client)

        response = client.delete(f"/plants/{plant['id']}")

        assert response.status_code == 204
        assert client.get(f"/plants/{plant['id']}").status_code == 404
        assert client.get("/tasks").json() == []


# --------------------------------------------------------------------- задачи


class TestTasksApi:
    def test_complete_watering_creates_next_task(self, client):
        plant = create_plant(client)
        task = pending_task(client, plant["id"], "watering")

        response = client.post(f"/tasks/{task['id']}/complete")

        assert response.status_code == 200
        done = response.json()
        assert done["status"] == "done"
        assert done["completed_on"] == date.today().isoformat()
        assert client.get(f"/plants/{plant['id']}").json()["last_watered_on"] == date.today().isoformat()

        next_task = pending_task(client, plant["id"], "watering")
        assert next_task["id"] != task["id"]
        assert next_task["due_date"] == (date.today() + timedelta(days=3)).isoformat()

    def test_complete_twice_returns_409(self, client):
        plant = create_plant(client)
        task_id = pending_task(client, plant["id"], "watering")["id"]
        assert client.post(f"/tasks/{task_id}/complete").status_code == 200

        response = client.post(f"/tasks/{task_id}/complete")

        assert response.status_code == 409
        assert "detail" in response.json()

    def test_complete_missing_returns_404(self, client):
        assert client.post("/tasks/999/complete").status_code == 404

    def test_custom_task_lifecycle(self, client):
        plant = create_plant(client)
        due = (date.today() + timedelta(days=2)).isoformat()

        created = client.post(
            "/tasks", json={"plant_id": plant["id"], "title": "Пересадить", "due_date": due}
        )
        assert created.status_code == 201
        task = created.json()
        assert task["kind"] == "custom"
        assert task["status"] == "pending"
        assert task["plant_id"] == plant["id"]

        listed = client.get("/tasks", params={"plant_id": plant["id"]}).json()
        assert any(t["id"] == task["id"] for t in listed)

        assert client.delete(f"/tasks/{task['id']}").status_code == 204
        assert all(t["id"] != task["id"] for t in client.get("/tasks").json())

    def test_custom_task_with_unknown_plant_returns_404(self, client):
        response = client.post(
            "/tasks",
            json={
                "plant_id": 999,
                "title": "Пересадить",
                "due_date": date.today().isoformat(),
            },
        )

        assert response.status_code == 404

    def test_delete_recurring_task_returns_409(self, client):
        plant = create_plant(client)
        task_id = pending_task(client, plant["id"], "watering")["id"]

        assert client.delete(f"/tasks/{task_id}").status_code == 409


# --------------------------------------------------------------------- календарь


class TestCalendarApi:
    def test_default_calendar_is_seven_days_from_today(self, client):
        create_plant(client)

        response = client.get("/calendar")

        assert response.status_code == 200
        body = response.json()
        today = date.today()
        assert body["from_date"] == today.isoformat()
        assert body["to_date"] == (today + timedelta(days=6)).isoformat()
        # полив (today+3) в периоде, подкормка (today+14) — нет
        assert [(e["kind"], e["overdue"]) for e in body["items"]] == [("watering", False)]

    def test_explicit_period_and_plant_filter(self, client):
        create_plant(client, name="Монстера")
        second = create_plant(client, name="Фикус", fertilizing_interval_days=None)
        today = date.today()

        response = client.get(
            "/calendar",
            params={
                "start": today.isoformat(),
                "end": (today + timedelta(days=6)).isoformat(),
                "plant_id": second["id"],
            },
        )

        assert response.status_code == 200
        items = response.json()["items"]
        assert [(e["plant_id"], e["kind"]) for e in items] == [(second["id"], "watering")]

    def test_bad_period_returns_422(self, client):
        today = date.today()

        response = client.get(
            "/calendar",
            params={
                "start": today.isoformat(),
                "end": (today - timedelta(days=1)).isoformat(),
            },
        )

        assert response.status_code == 422
        assert "detail" in response.json()

    def test_calendar_for_unknown_plant_returns_404(self, client):
        assert client.get("/calendar", params={"plant_id": 999}).status_code == 404


# --------------------------------------------------------------------- CORS


class TestCors:
    """Доступ к API из браузера с другого origin (GitHub Pages, локальный dev)."""

    def test_preflight_from_github_pages_is_allowed(self, client):
        response = client.options(
            "/plants",
            headers={
                "Origin": "https://xally20174.github.io",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )

        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == "*"
        assert "POST" in response.headers["access-control-allow-methods"]
        assert "content-type" in response.headers["access-control-allow-headers"].lower()

    def test_simple_request_gets_cors_header(self, client):
        response = client.get("/health", headers={"Origin": "http://localhost:5173"})

        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == "*"

    def test_patch_and_delete_preflight_are_allowed(self, client):
        for method in ("PATCH", "DELETE"):
            response = client.options(
                "/plants/1",
                headers={
                    "Origin": "http://localhost:5173",
                    "Access-Control-Request-Method": method,
                    "Access-Control-Request-Headers": "content-type",
                },
            )

            assert response.status_code == 200
            assert method in response.headers["access-control-allow-methods"]
