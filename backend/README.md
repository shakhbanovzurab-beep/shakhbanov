# shakhbanov-api

AI-first бэкенд блога [shakhbanov.org](https://shakhbanov.org): FastAPI, SQLAlchemy 2.0 (async),
двухбашенная рекомендательная система и агент Leo.

Архитектура — Feature-First + Vertical Slice: каждый слайс в `src/app/features/<name>/`
содержит модели, схемы, репозиторий, сервис и роутер.

## Разработка

```bash
uv sync --all-groups
uv run alembic upgrade head
uv run fastapi dev
```

## Контроль качества

```bash
python-doctor          # строго 100/100
uv run mypy            # strict, ноль ошибок
uv run pytest          # все тесты зелёные
```
