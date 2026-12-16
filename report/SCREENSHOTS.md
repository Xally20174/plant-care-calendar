# Скриншоты для отчёта по ЛР6

Все скриншоты складываются в `report/screenshots/` под именами из таблицы,
затем вставляются в итоговый отчёт (`report/REPORT.md`).

Как снять: `Win + Shift + S` → выделить окно/область → сохранить файл
в `D:\Workspace\plant-care-calendar\report\screenshots\` с нужным именем.
Терминальные окна для скриншотов открываются пользователем (или ассистентом
в видимом окне PowerShell), чтобы на снимке были реальные команды и их вывод.

| № | Шаг | Файл | Что должно быть на скриншоте | Как получить |
| --- | --- | --- | --- | --- |
| 1 | Шаг 4 | `04_pytest.png` | вывод `pytest -v`: список тестов и `53 passed` | окно PowerShell с командой `.\.venv\Scripts\python.exe -m pytest -v` |
| 2 | Шаг 1–3 | `git_log.png` | история коммитов по шагам | окно PowerShell с `git log --oneline` |
| 3 | Шаг 5 | `05_docker_build.png` | успешная сборка образа | окно PowerShell с `docker build -t plant-care-calendar .` |
| 4 | Шаг 5 | `05_docker_run.png` | запущенный контейнер и ответ `/health` | окно PowerShell с `docker run`, `docker ps` и `curl http://127.0.0.1:8000/health` |
| 5 | Шаг 5 | `05_docker_desktop.png` | контейнер `plant-care-calendar` в статусе Running | Docker Desktop → Containers |
| 6 | Шаг 6 | `06_swagger_local.png` | страница Swagger UI с документацией API | браузер: локальный файл/сервер Swagger UI |
| 7 | Шаг 7 | `07_github_repo.png` | главная страница публичного репозитория на GitHub | браузер: страница репозитория |
| 8 | Шаг 7 | `07_github_pages_settings.png` | Settings → Pages, Source = GitHub Actions | браузер: настройки репозитория |
| 9 | Шаг 8 | `08_actions_runs.png` | список успешных запусков workflow (PR и main) | браузер: вкладка Actions |
| 10 | Шаг 8 | `08_actions_pr_checks.png` | пройденные проверки в Pull Request | браузер: страница PR |
| 11 | Шаг 8 | `08_github_pages.png` | опубликованная на GitHub Pages документация Swagger UI | браузер: адрес Pages |
| 12 | Шаг 8 | `08_ghcr_package.png` | пакет образа в ghcr.io (публичный) | браузер: Packages репозитория / профиля |
