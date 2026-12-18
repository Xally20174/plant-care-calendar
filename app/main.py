"""Точка входа серверного приложения «Календарь ухода за растениями»."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .db import Database, default_db_path
from .errors import ConflictError, InvalidDataError, NotFoundError
from .routers import calendar, plants, tasks
from .service import CareService

DESCRIPTION = """
Серверное приложение для ведения коллекции комнатных растений
и планирования ухода за ними (полив, подкормка, разовые задачи).

**Основные правила:**
- у растения всегда есть ожидающая задача на полив и (если задан интервал) на подкормку;
- срок задачи = дата последнего выполнения + интервал;
- отметка задачи выполненной создаёт следующую задачу по интервалу;
- просроченные задачи всегда видны в календаре с флагом `overdue`.
"""

# Группы эндпоинтов для документации Swagger UI.
OPENAPI_TAGS = [
    {"name": "Сервис", "description": "Служебные эндпоинты для проверки работоспособности."},
    {
        "name": "Растения",
        "description": "Коллекция растений: добавление, просмотр, изменение, удаление и задачи растения.",
    },
    {
        "name": "Задачи",
        "description": "Задачи ухода: создание разовых задач, список и отметка выполнения.",
    },
    {
        "name": "Календарь",
        "description": "Задачи на выбранный период и просроченные задачи.",
    },
]

# Соответствие доменных исключений кодам HTTP.
ERROR_HTTP_STATUS: dict[type[Exception], int] = {
    NotFoundError: status.HTTP_404_NOT_FOUND,
    ConflictError: status.HTTP_409_CONFLICT,
    InvalidDataError: status.HTTP_422_UNPROCESSABLE_CONTENT,
}


def create_app(db_path: str | Path | None = None) -> FastAPI:
    """Собрать приложение.

    db_path позволяет подставить отдельную базу (например, временную в тестах);
    по умолчанию используется путь из переменной окружения PLANT_CARE_DB
    или файл data/plant_care.db.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # При старте приложения открываем БД и создаём сервис.
        database = Database(db_path or default_db_path())
        app.state.service = CareService(database)
        yield

    app = FastAPI(
        title="Plant Care Calendar API",
        version="0.3.0",
        description=DESCRIPTION,
        openapi_tags=OPENAPI_TAGS,
        lifespan=lifespan,
    )

    # CORS: веб-интерфейс (GitHub Pages и локальная разработка) обращается
    # к серверу с другого origin. Авторизации и cookie в API нет, поэтому
    # разрешаем запросы с любого origin (без credentials).
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    # Доменные ошибки -> HTTP-ответы с полем detail.
    for error_cls, http_status in ERROR_HTTP_STATUS.items():

        def handler(request: Request, exc: Exception, _status: int = http_status):
            return JSONResponse(
                status_code=_status, content={"detail": str(exc)}
            )

        app.add_exception_handler(error_cls, handler)

    @app.get("/health", tags=["Сервис"], summary="Проверка работоспособности")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(plants.router)
    app.include_router(tasks.router)
    app.include_router(calendar.router)

    return app


app = create_app()
