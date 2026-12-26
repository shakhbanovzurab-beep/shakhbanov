# syntax=docker/dockerfile:1.7
FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Непривилегированный пользователь заводится здесь, пока /app пуст.
#
# Раньше он создавался в конце вместе с `chown -R appuser:appuser /app`, и это
# стоило образу воркера 1,59 ГБ: chown меняет метаданные каждого файла, а
# overlayfs на изменённый файл кладёт в слой его полную копию — то есть всё
# виртуальное окружение с torch попадало в образ дважды. Права здесь и не
# нужны: процесс только читает свой код, ничего в /app не пишет (запись байткода
# отключена, компиляция идёт на сборке), а файлы, принадлежащие root, читаются
# кем угодно. Неизменяемый /app вдобавок означает, что скомпрометированный
# процесс не перепишет собственный код.
RUN useradd --create-home --uid 10001 appuser

WORKDIR /app

# --- Слой зависимостей: пересобирается только при правке манифестов ---
FROM base AS deps
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --no-dev

# --- Образ API: без torch, инференс идёт через onnxruntime ---
FROM deps AS api
COPY src ./src
COPY alembic.ini ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev

# git нужен одной команде — выпуску новостей (`deploy/scripts/news.sh publish`).
# Она запускается одноразовым контейнером с примонтированным репозиторием и
# записывает материал в историю, как это делает человек. Веб-процессу git не
# нужен и недоступен: репозитория в контейнере API нет, монтируется он только
# на время выпуска.
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update && apt-get install -y --no-install-recommends git

USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status==200 else 1)"

# За обратным прокси без этих флагов uvicorn не верит X-Forwarded-Proto и строит
# редиректы на http://: браузер блокирует такой переход со страницы по https
# как mixed content, и запрос молча теряется. Порт наружу не опубликован —
# до API достаёт только внутренняя сеть Compose, поэтому доверяем всей ей.
CMD ["fastapi", "run", "src/app/main.py", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips", "*"]

# --- Образ исполнителя учебной среды: numpy, pandas, matplotlib ---
#
# Единственный контейнер системы, куда попадает присланный читателем код.
# Поэтому у него нет ни сети (network_mode: none в compose), ни записи в
# корень, ни capabilities, а разговаривает он с API через unix-сокет —
# файл на общем томе, а не порт.
FROM deps AS lab-runner
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --extra lab

# Каталог сокета заводится с правами appuser здесь, а не в compose: Docker
# наследует владельца именованного тома у каталога образа при первом
# монтировании, и без этого шага непривилегированный процесс не смог бы
# создать в нём сокет.
RUN mkdir -p /run/lab && chown appuser:appuser /run/lab

USER appuser

# Проба через сам сокет: если uvicorn слушает, соединение устанавливается.
# curl в образе нет, а тянуть его ради проверки в контейнер, исполняющий
# чужой код, не стоит.
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=3     CMD python -c "import socket,sys; s=socket.socket(socket.AF_UNIX); s.settimeout(2); s.connect('/run/lab/python.sock')"

CMD ["uvicorn", "app.features.lab.kernel.server:app", "--uds", "/run/lab/python.sock"]

# --- Образ песочницы: сюда и только сюда попадает код читателя ---
#
# Контейнер поднимается на каждую сессию отдельно и живёт до истечения срока.
# У него нет сети, корень открыт только на чтение, пользователь свой, все
# capabilities сняты, пространства имён собственные. Ничего из этого не
# задаётся здесь — всё выставляет брокер при запуске; образ лишь несёт агента,
# ядро и объявленный набор учебных библиотек.
FROM deps AS lab-sandbox
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --extra lab

# Каталог сокета заводится в образе: он приезжает точкой монтирования, и
# владельца ему брокер выставляет снаружи под пользователя сессии.
RUN mkdir -p /run/sandbox /opt/session-packages && chmod 0777 /run/sandbox

# Пользователя не фиксируем: его назначает брокер, свой на каждую сессию.
CMD ["uvicorn", "app.features.lab.sandbox.agent:app", "--uds", "/run/sandbox/agent.sock"]

# --- Образ песочницы PySpark: тот же агент, но с JVM ---
#
# Отдельный образ, а не общий с Python. Причина в цене: JVM и колесо pyspark
# добавляют около семисот мегабайт и требуют вдвое больше памяти на
# контейнер. Общий образ означал бы, что читатель, печатающий `2 + 2`,
# оплачивает Spark, которого не звал, — и вдвое меньше песочниц на машине.
#
# Изоляция ровно та же: её задаёт брокер, а не образ. Разница только в
# содержимом и в пределах, с которыми брокер такой контейнер поднимает.
FROM deps AS lab-spark
# JRE без графики: Spark нужен только счёт, а headless-сборка вдвое меньше.
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update && apt-get install -y --no-install-recommends openjdk-21-jre-headless \
    && rm -rf /var/lib/apt/lists/*
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --extra lab --extra spark

RUN mkdir -p /run/sandbox /opt/session-packages && chmod 0777 /run/sandbox

# Записи в /etc/passwd на весь диапазон пользователей песочниц.
#
# Брокер запускает контейнер под своим uid на каждую сессию (20000+), и такого
# пользователя в образе нет. Python это переживает, а Hadoop внутри Spark —
# нет: он спрашивает у системы имя текущего пользователя и падает с «Invalid
# UID, could not determine effective user» ещё до первой ячейки.
#
# Диапазон обязан совпадать с UID_BASE и UID_COUNT из limits.py.
RUN for uid in $(seq 20000 20255); do \
        echo "lab$uid:x:$uid:$uid:лаборатория:/tmp/session:/usr/sbin/nologin" >> /etc/passwd; \
        echo "lab$uid:x:$uid:" >> /etc/group; \
    done

# Драйвер привязывается к петле: сети у контейнера нет вовсе, и без этого
# Spark ищет внешний адрес и падает ещё до первой ячейки.
ENV SPARK_LOCAL_IP=127.0.0.1 \
    LAB_FLAVOR=pyspark

CMD ["uvicorn", "app.features.lab.sandbox.agent:app", "--uds", "/run/sandbox/agent.sock"]

# --- Образ брокера: единственный, у кого есть сокет Docker ---
FROM deps AS lab-broker
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --extra broker

# Каталог сокета заводится с правами appuser здесь, а не в compose: Docker
# наследует владельца именованного тома у каталога образа при первом
# монтировании, и без этого шага непривилегированный брокер не создал бы в нём
# сокет.
RUN mkdir -p /run/broker && chown appuser:appuser /run/broker

# Брокер не исполняет пользовательского кода и не нуждается в numpy: чем
# меньше в этом образе, тем меньше достаётся тому, кто до него доберётся.
USER appuser

HEALTHCHECK --interval=30s --timeout=3s --start-period=15s --retries=3 \
    CMD python -c "import socket,sys; s=socket.socket(socket.AF_UNIX); s.settimeout(2); s.connect('/run/broker/broker.sock')"

CMD ["uvicorn", "app.features.lab.broker.server:app", "--uds", "/run/broker/broker.sock"]

# --- Образ установщика: pip и ничего больше ---
#
# Живёт минуты, кода читателя не исполняет: ставятся только готовые колёса,
# то есть `setup.py` произвольного автора не запускается никогда.
FROM python:3.12-slim AS lab-installer
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_ROOT_USER_ACTION=ignore
RUN useradd --uid 10001 --create-home appuser
WORKDIR /tmp
CMD ["pip", "--version"]

# --- Образ воркера: с torch, здесь обучается двухбашенная модель ---
FROM deps AS worker
COPY src ./src
COPY alembic.ini ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --extra ml

USER appuser

CMD ["taskiq", "worker", "app.worker:broker", "--workers", "2"]
