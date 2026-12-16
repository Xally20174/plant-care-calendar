r"""Выгрузка OpenAPI-схемы приложения в файл docs/openapi.json.

Схема строится самим FastAPI из моделей и эндпоинтов, поэтому всегда
соответствует коду. Запуск из корня репозитория:

    .\.venv\Scripts\python.exe scripts\export_openapi.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.main import create_app  # noqa: E402


def main() -> None:
    schema = create_app().openapi()
    target = ROOT / "docs" / "openapi.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"OpenAPI-схема сохранена: {target}")
    print(f"  версия OpenAPI: {schema['openapi']}")
    print(f"  путей: {len(schema['paths'])}")
    print(f"  моделей: {len(schema.get('components', {}).get('schemas', {}))}")


if __name__ == "__main__":
    main()
