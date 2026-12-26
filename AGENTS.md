# shakhbanov.org

## 1. О проекте

shakhbanov.org — персональный авторский блог. Площадка для публикации статей, заметок, наблюдений, технических материалов и личных выводов.

Официальный сайт: [https://shakhbanov.org](https://shakhbanov.org)

## 2. Основная миссия

Систематизировать знания, фиксировать опыт и делиться практическими выводами. Публиковать содержательные материалы, которые сохраняют ценность во времени и помогают читателям разобраться в теме.

## 3. Целевая аудитория

- Люди, интересующиеся технологиями, разработкой и цифровыми продуктами.
- Специалисты, ищущие практический опыт и прикладные знания.
- Читатели авторских материалов, аналитики и личных наблюдений.

## 4. Основные направления

1. **Technology & AI** — искусственный интеллект, машинное обучение, программирование, программное обеспечение и современные технологии.
2. **Business & Entrepreneurship** — предпринимательство, бизнес-модели, цифровой бизнес, управление и развитие компаний.
3. **Books & Reviews** — обзоры и рецензии на книги, разбор идей, концепций и практических выводов.
4. **Personal Development** — продуктивность, привычки, саморазвитие, обучение, концентрация и управление временем.
5. **Science & Knowledge** — научно-популярные материалы, психология, исследования, научные открытия и новые знания.

## 5. Архитектурные принципы

- **Feature-First + Vertical Slice + Clean Architecture** — единственная допустимая архитектура для бэкенда и фронтенда. Каждый функциональный модуль инкапсулирует всё необходимое: модели, схемы, бизнес-логику, сервисы, эндпоинты, UI-компоненты и тесты. Vertical Slice обеспечивает реализацию функциональности сквозным образом, Clean Architecture — разделение ответственности и контроль зависимостей.
- **Строгое линейное ветвление** — работаем исключительно в `main`. Параллельные ветки и деревья коммитов запрещены: они порождают путаницу и конфликты. После команды «Принято» — немедленный `git commit` и `git push origin/main`.
- **Фронтенд — Next.js** — единое Next.js-приложение в `frontend/`: публичный сайт, личный кабинет и админ-панель.
- Инструменты называются кодовыми именами из docs/guides/tools.md: Удав, Архив, Искра, Пульт, Тетрадь, Зачёт, Диктор и другие. Имена складываются: «Тетрадь на Удаве» — это Jupyter-блок с Python. Новый инструмент получает имя в том же изменении, в котором появляется.

## 6. Технологический стек

| Area | Technology | Version | Purpose |
|------|------------|---------|---------|
| Backend | Python | 3.14 | Backend language |
| Backend | FastAPI | latest stable | Async API |
| Backend | Pydantic | v2 | Schemas, validation, DTOs |
| Backend | pydantic-settings | latest stable | Configuration |
| Backend | SQLAlchemy (async) | 2.x | ORM and database access |
| Backend | Alembic | latest stable | Migrations |
| Backend | uv | latest stable | Package and project management |
| Backend | HTTPX | latest stable | Outbound HTTP calls |
| Backend | import-linter | latest stable | Architecture boundary checks |
| Frontend | React | 19.3 | UI |
| Frontend | TypeScript | latest stable | Typing |
| Frontend | Next.js | latest stable | Single app (`frontend/`): public site, account and admin panel; server rendering, static generation |
| Frontend | npm | — | Package management and scripts |
| Data | PostgreSQL | latest supported | Source of truth |
| Data | Qdrant | latest stable | The only vector database: semantic search and RAG |
| Data | Valkey | latest stable | Task streams, locks, rate limits, caching and ephemeral state; LRU cache in its own container |
| Data | S3-compatible storage | — | Files, recordings, documents |
| Async work | TaskIQ | latest stable | Background jobs and workers |
| AI | OpenRouter | — | LLM Gateway, unified access to language models |
| AI | LangGraph | latest stable | Agent orchestration, stateful workflows |
| AI | MCP | latest spec | Tool and external-agent integration |
| Observability | structlog | latest stable | Structured logging |
| Observability | OpenTelemetry | latest stable | Tracing and metrics |
| Observability | Prometheus | latest stable | Metrics storage and alerting |
| Observability | Loki | latest stable | Log storage and search |
| Observability | Tempo | latest stable | Trace storage |
| Observability | Grafana | latest stable | Dashboards for metrics, logs and traces |
| Testing | pytest, pytest-cov | latest stable | Tests and coverage |
| Testing | Hypothesis | latest stable | Property-based tests |
| Code quality | Ruff | latest stable | Lint and formatting |
| Code quality | mypy | latest stable | Static typing |
| Code quality | Radon, Vulture | latest stable | Complexity, dead code |
| Security | Bandit, Semgrep | latest stable | Security and code-pattern checks |
| Security | pip-audit | latest stable | Dependency vulnerabilities |
| Infrastructure | Ubuntu | LTS | Server operating system |
| Infrastructure | Docker, Docker Compose | latest stable | Containers; local and single-server orchestration |
| Infrastructure | NGINX | latest stable | Reverse proxy, TLS, static assets |
| Infrastructure | GitHub Actions | — | CI/CD |
| Contracts and docs | OpenAPI | 3.x | Contract between backend, frontend and clients |
| Contracts and docs | ADR | — | Record of architectural decisions |

**Целевой стек (Target):** NGINX (reverse proxy, TLS, статика), Valkey (очереди, блокировки, rate limits, кэш), Loki + Tempo + Grafana (логи, трейсы, дашборды), MCP (интеграция инструментов и внешних агентов). Текущая реализация использует Caddy, Redis и Prometheus/Alertmanager; приведение к целевому стеку — задача раздела 9.

## 7. Правила написания кода

### 7.1. Backend (Python - FastAPI)
- При каждой генерации Python-кода **обязательно подключать скилл FastAPI**.
- Код — высокопроизводительный и **строго асинхронный** (`async`/`await`).
- Валидация данных — **Pydantic v2**.
- ORM и работа с БД — **SQLAlchemy 2.0** (async-стиль).
- **Файл — не длиннее 300 строк кода** (пустые строки и комментарии не в счёт; ревизии миграций не считаются). См. §7.3.
- После написания кода **всегда** запускать пайплайн:
  ```bash
  python-doctor + mypy + pytest
  ```
  Критерий приёмки для каждого инструмента свой:
  - `python-doctor` — **строго 100/100**, без предупреждений;
  - `mypy` (strict) — **ноль ошибок типов**;
  - `pytest` — **все тесты зелёные**, ни одного падающего или пропущенного без явной причины.

### 7.2. Frontend (React)
- При каждой генерации React-кода **обязательно подключать скиллы Vercel**: `vercel-react-best-practices` (производительность React/Next.js), `vercel-composition-patterns` (композиция компонентов, API переиспользуемых компонентов), `vercel-react-view-transitions` (переходы между состояниями и страницами) и `web-design-guidelines` (доступность и интерфейс).
- **Файл — не длиннее 200 строк кода.** См. §7.3.
- После написания кода **всегда** запускать:
  ```bash
  react-doctor
  ```
  **Целевой результат — строго 100/100.**

### 7.3. Длина файла и хуки

- Предел: Backend — 300 строк кода, Frontend — 200.

### 7.4. Управление зависимостями

- Все устанавливаемые библиотеки — исключительно latest стабильные версии. Пиннинг версий запрещён, если это не критично для совместимости (и то — только после явного согласования).
- `uv` по умолчанию разрешает latest. При добавлении зависимости: `uv add <package>` — без указания версии.
- Lock-файл (`uv.lock`) фиксирует точные версии для воспроизводимости сборки, но при любом обновлении — `uv lock --upgrade` для подтягивания актуальных релизов.
- Перед каждым коммитом проверять отсутствие устаревших зависимостей: `uv pip list --outdated` должен возвращать пустой список.

### 7.5. Code health (Repowise) — цель 10/10

- **Оценка `repowise health` должна стремиться к 10/10.** Для новых и изменяемых файлов целевая оценка — **10/10**; общий repo/production score не должен снижаться относительно зафиксированного baseline и должен двигаться к 10/10.
- После написания или изменения кода запускать проверку: `repowise health --score <files>` (точечно), `repowise health --recompute` (если индекс устарел) или `repowise health` (repo-сводка).
- Устранять маркеры, снижающие оценку: высокая цикломатическая сложность (CCN), глубокая вложенность, brain methods, дублирование/клоны, god classes, низкая связность (LCOM4), untested hotspots, churn/ownership-риски. Оценка 1–10 считается детерминированно по коду и git-истории, калибрована по корпусу дефектов: низкий балл = повышенная вероятность багов, а не просто «большой файл».
- Инструменты: `repowise health` — KPI и худшие файлы; `repowise health --file <path>` — разбор файла; `repowise health --refactoring-targets` — очередь рефакторинга; `repowise health --trend` — динамика; `repowise health check` — гейт на новые находки; `repowise health --scope production` — оценка только production-кода (без тестов/тулзов/доков).
- Покрытие тестами: `repowise coverage add <report>` + `repowise health --recompute` включает untested-hotspot маркеры в оценку.
- Снижение оценки допустимо **только** как явно записанный технический долг (в задаче/ADR) с планом исправления; иначе изменение не принимается — по аналогии с требованиями `python-doctor`/`react-doctor` 100/100.

## 8. Установка скиллов и инструментов при старте разработки

Перед началом любой разработки агент обязан проверить наличие инструментов и скиллов и, если их нет, установить их.

### 8.1. Инструменты (глобально)

```bash
uv tool install python-doctor              # проверить: python-doctor --version
npm install -g react-doctor@latest         # проверить: react-doctor --version
uv tool install repowise                   # проверить: repowise --version
```

### 8.2. Скиллы и агенты (в проект)

Скиллы устанавливаются в `.claude/skills/<name>/` (папка целиком: `SKILL.md`, `references/`, `rules/`, `scripts/`), агенты — в `.claude/agents/<name>.md`.

| Источник | Что устанавливается | Куда |
|----------|---------------------|------|
| https://github.com/fastapi/fastapi (`fastapi/.agents/skills/fastapi/`) | скилл `fastapi` (+ `references/`) | `.claude/skills/fastapi/` |
| https://github.com/vercel-labs/agent-skills (`skills/`) | `react-best-practices`, `composition-patterns`, `react-view-transitions`, `web-design-guidelines` | `.claude/skills/` |
| https://github.com/repowise-dev/repowise (`plugins/claude-code/skills/*`) | скиллы Repowise (7 шт.) | `.claude/skills/` |
| https://github.com/docker/skills (`skills/*`) | все Docker-скиллы (11 шт.) | `.claude/skills/` |
| https://github.com/AgricIDaniel/claude-seo | 30 скиллов (`skills/*`, `extensions/*/skills/*`) и 21 агент (`agents/*.md`, `extensions/*/agents/*.md`) | `.claude/skills/`, `.claude/agents/` |
| npm-пакет `react-doctor` (`$(npm root -g)/react-doctor/dist/skills/react-doctor`) | скилл `react-doctor` | `.claude/skills/react-doctor/` |
| https://github.com/pinchen147/system-design-skill (`skills/system-design/`) | основной скилл `system-design` (+ HEURISTICS, ARCHETYPES, scripts, archetypes) | `.claude/skills/system-design/` |
| https://github.com/proyecto26/system-design-skills | скилл `system-design-methodology` (переименован из-за конфликта имён) + 21 building-block скилл; агент `system-design-orchestrator`; команда `/design` | `.claude/skills/`, `.claude/agents/`, `.claude/commands/design.md` |

Правила установки:

1. **Источники** клонировать во временную директорию (shallow clone) и копировать нужные папки целиком; `react-doctor install` не запускать (он меняет `package.json`, pre-commit и workflow GitHub Actions).
2. **claude-seo**:
   - скопировать `skills/*` в `.claude/skills/`, `agents/*.md` в `.claude/agents/`, а расширения из `extensions/*` — их скиллы в `.claude/skills/`, агентов в `.claude/agents/`, `references/` и `scripts/` в `.claude/skills/seo/extensions/<ext>/`;
   - в `.claude/skills/seo/` дополнительно положить `scripts/`, `hooks/`, `schema/`, `data/`, `requirements.txt` и `runtime-plugin.json` (из `.claude-plugin/plugin.json`);
   - во всех `.md` в `.claude/skills/seo*` и `.claude/agents/` заменить `${CLAUDE_PLUGIN_ROOT}/scripts/claude-seo` на `<абсолютный путь к проекту>/.claude/skills/seo/scripts/claude-seo`, а `${CLAUDE_PLUGIN_ROOT}/skills/` — на `<абсолютный путь к проекту>/.claude/skills/`;
   - выполнить `.claude/skills/seo/scripts/claude-seo setup` и проверить `.claude/skills/seo/scripts/claude-seo doctor` (Runtime: ready, Chromium: ready);
   - runtime хранить вне репозитория (`CLAUDE_SEO_DATA_DIR=~/.local/share/claude-seo`); на macOS с Homebrew Python 3.14 использовать `CLAUDE_SEO_PYTHON=/opt/homebrew/bin/python3.13` (иначе `ensurepip` падает из-за пустого `platform.mac_ver()`).
3. **Repowise**:
   - создать в корне `.mcp.json` с MCP-сервером `repowise`: `{"command": "repowise", "args": ["mcp", "<абсолютный путь к проекту>", "--transport", "stdio"]}`
   - проиндексировать репозиторий: `repowise init --yes --no-prose --no-claude-md --no-agents --no-editor-setup --no-hook`;
   - добавить `.repowise/` в `.gitignore`.

### 8.3. Проверка после установки

- Все скиллы имеют `SKILL.md` с YAML-frontmatter (`name`, `description`), число скиллов — 80, агентов — 22.
- `python-doctor --version`, `react-doctor --version`, `repowise --version` выполняются без ошибок.
- `.claude/skills/seo/scripts/claude-seo doctor` показывает `Runtime: ready` и `Chromium: ready`.

## 9. Целевая архитектура (Target Architecture)

Канонические артефакты: DESIGN.md, design.json, интерактивный отчёт хранится в docs/architecture

- Приведение стека к целевому: NGINX (вместо Caddy), Valkey (вместо Redis), Loki/Tempo/Grafana для наблюдаемости, MCP для инструментов и внешних агентов.

## 10. Агент Leo

- Код: `backend/src/app/features/leo/` (LangGraph-граф, состояние, инструменты, RAG, песочницы, квоты) и `frontend/src/features/leo/` (виджет).
- Оркестрация — LangGraph с чекпоинтером в PostgreSQL; LLM — через OpenRouter; RAG — Qdrant (эмбеддинги и переранжирование). Инструменты выполняют действия в интерфейсе и работают с материалами сайта.
- Код исполняется в изолированной песочнице (Python/SQL, `network_mode: none`, лимиты); квоты и rate limits обязательны; опасные действия требуют подтверждения (interrupt).
- Перед правкой кода агента подключать скиллы `ecosystem-primer` и `langgraph-fundamentals` (плюс `fastapi`); тесты — `backend/tests/test_leo_*`, контракт блоков — `backend/tests/leo_contract/`.

## 11. SEO / GEO / AIO и индексация

- Стратегия обязательна: `docs/seo/STRATEGY.md` (требования T-, M-, E-, S-, C-, AR-, L-, I-, R-, N-, AI-, Y-, EN-, B-, A-, G-; решения D-01…D-21), база — `docs/seo/AUDIT-2026-10.md`, реестр решений владельца — `docs/seo/OWNER-DECISIONS.md`, перенос старых адресов — `docs/seo/CUTOVER-RUNBOOK.md` и `docs/seo/inventory/`.
- Перед любой правкой публичных страниц, разметки, адресов, редиректов, карты сайта, RSS, robots или материалов — прочитать стратегию целиком; в задаче и коммите ссылаться на номер требования. Скилл — `seo`.
- Инварианты: статьи — `/blog/{slug}`, новости — `/news/{slug}`; постоянные редиректы только 301 одним переходом, удалённое — 410; `/en/...` существует только при английском тексте, иначе 404; один `Person` (`@id` автора) — автор и издатель, `Organization` в граф не возвращается; непродакшен закрыт `X-Robots-Tag: noindex`, а не `Disallow`; каждый адрес `seo-tests/legacy-urls.tsv` отвечает 200, одним 301 или 410 (гейт G-12).
- Проверки: `seo-tests/check_seo.py` в CI против собранного стека через прокси, контракты — `seo-tests/contracts.yaml`; IndexNow — `docs/guides/indexnow.md`. Требование с автоматической проверкой закрывается вместе с гейтом в `seo-tests/` или `publish_md --check`.

## 12. Написание статей

- Скиллы: `article-editor` (редакционный стандарт, жанры, фактчек, шаблоны), `publish-post` (контракт front matter и публикации), `seo`; обязательно читать `docs/seo/STRATEGY.md`. Программы тем — `docs/posts-to-write/`, исходные исследования — `docs/research/`.
- Тип статьи определяется задачей читателя (новостная, техническая, рецензия, научно-популярная, бытовая); объём задаёт интент (C-09), а не число слов; ответ — в первом абзаце (до 80 слов), заголовки `##` — как спрашивают, у гайда и новости — блок «Коротко».
- Факты: у чисел источник и дата, у гайдов — версии и дата проверки, раздел «Источники»; без выдуманных источников, статистики и рерайта; опыт — только подтверждённый автором. Ссылки — на столп и 2–5 соседних материалов с говорящим анкором (C-07, L-02, L-03).
- Английская версия — отдельный текст и собственный слаг (EN-03), не транслитерация. Запрещены набивка ключей, FAQ и разметка ради выдачи, сдвиг даты без правки текста (§23).
- Блог ведётся на русском и английском языках. Изначально каждая статья готовится на русском языке, а после утверждения проходит профессиональный перевод на английский язык.

## 13. Публикация материалов

- Источник истины — файлы: `content/posts/{имя}.md` (русская версия), `content/posts/{имя}.en.md` (английская), незаконченное — `content/drafts/`. Заводить и править материалы через админку или SQL запрещено.
- Единственный способ публикации — `deploy/scripts/publish.sh content/posts/имя.md` (или `--all`): проверяет front matter и текст тем же `PostEditor`, что и админка, сбрасывает кэш, переиндексирует и отправляет изменившееся в IndexNow. При ошибке ничего не записывается. Проверка без записи — `deploy/scripts/publish.sh --check --all`, быстрый гейт — `deploy/scripts/gates.sh content`.
- Названный файл тянет вторую языковую версию; контракт front matter, связь переводов и переезды слагов — в скилле `publish-post`. `lead` — не длиннее 200 знаков; `updated` двигается при каждой правке текста (из него берутся `lastmod` и `dateModified`). Публикация озвучку не запускает.

## 14. Озвучка

- Отдельная команда: `deploy/scripts/voice.sh content/posts/имя.md`; состояние дорожек — `deploy/scripts/voice.sh --check --all`; принудительная переозвучка — `--force`. Устройство — `docs/guides/audio.md`.
- Публикация озвучку не запускает. Изменённый текст гасит кнопку «Слушать» (дорожка устаревает); пересборка переозвучивает только изменившиеся предложения.
- Нарезка на предложения живёт в `body_html` (`data-s`) с момента публикации; второй реализации нарезки нет. Синтез и аудит идут через OpenRouter; без аудита (отчёт в `post_audio.audit_report`) дорожка не публикуется.

## 15. Выкат в прод

- Единственная команда выката — `deploy/scripts/release.sh`, отката — `deploy/scripts/rollback.sh`. Руками `docker compose up -d --build`, `restart`, `build` не запускаются. Процесс целиком — `docs/guides/runbook.md`.
- `release.sh`: приёмка `deploy/scripts/gates.sh` (если ревизия ещё без метки `.gates-passed`) → push в `origin/main` → `deploy/scripts/deploy.sh` (место на диске, копия БД, сборка образов по одному, миграции, дымовые проверки, откат при провале) → публикация изменившихся материалов (`publish.sh`).
- `gates.sh`: `python-doctor` 100/100, `mypy` strict — 0 ошибок, `pytest` зелёный, `react-doctor` 100/100, длина файлов (backend 300 / frontend 200), контент-гейты, сборка, бюджет размера и вес статьи. Грязное дерево останавливает выкатку; `SKIP_GATES=1`, `SKIP_PUSH=1`, `SKIP_BACKUP=1`, `SKIP_CONTENT=1` — только осознанные исключения.
- `rollback.sh` переключает `api`, `web`, `worker` на предыдущий образ без сборки; схема БД миграциями назад не откатывается — восстановление на точку до выкатки.

<!-- REPOWISE_DISTILL:START — Do not edit below this line. Auto-generated by Repowise. -->
For any question about this codebase, call a Repowise tool first (get_answer for how/where/why questions, search_codebase for an identifier, get_context for callers or a file).

### Output Distillation

- Prefer `repowise distill <cmd>` for noisy commands: test runs, builds, `git status`/`log`/`diff`, searches, file listings. It runs the command unchanged (exit code preserved) and prints a compact, errors-first rendering; every error line survives.
- Output may contain a marker like `[repowise#a1b2c3d4e5f6: 230 lines omitted (~6.1k tokens); restore: repowise expand a1b2c3d4e5f6]`. The omitted content is fully preserved: run `repowise expand <ref>` to retrieve it, or `repowise expand <ref> -q <regex>` for just the matching lines.
- Never re-run a command to see omitted output; expand the marker instead.
- For structure-level questions about a large indexed file ("what's in here", "which function handles X"), `get_context(["path"], include=["skeleton"])` returns the file with bodies elided (every signature plus the bodies of the most central symbols) at a fraction of the cost of a full Read.
<!-- REPOWISE_DISTILL:END -->
