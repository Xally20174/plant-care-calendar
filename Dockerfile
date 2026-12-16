# syntax=docker/dockerfile:1
# Образ серверного приложения «Календарь ухода за растениями».
# Требует только Python — сторонние системные пакеты не нужны.

FROM python:3.14-slim

# Не создавать .pyc и не буферизовать вывод (логи сразу видны в docker logs).
# База SQLite хранится в /data — эту папку можно подключить томом.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PLANT_CARE_DB=/data/plant_care.db

WORKDIR /app

# Сначала только зависимости: слой пересобирается лишь при смене requirements.txt.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Затем исходный код приложения.
COPY app ./app

# Непривилегированный пользователь и каталог для данных.
RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /data \
    && chown -R appuser:appuser /data
USER appuser

VOLUME ["/data"]
EXPOSE 8000

# Проверка живости контейнера без установки curl (средствами Python).
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status == 200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
