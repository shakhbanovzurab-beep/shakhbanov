---
title: "Установка MLflow"
slug: deploy-mlflow
redirect_from:
  - /deploy-mlflow/
category: Deploy
category_en: Deploy
category_slug: deploy
lead: "MLflow 3.16 на своём сервере для прода: PostgreSQL для метаданных, S3 для артефактов, аутентификация, HTTPS — и защита, из-за которой интерфейс молча ломается за прокси."
seo_title: "Установка MLflow на сервер в Docker — руководство 2026"
seo_description: "Как развернуть MLflow 3.16 на своём сервере: Docker Compose, PostgreSQL, S3 для артефактов, аутентификация, HTTPS и резервные копии."
seo_keywords: "mlflow, установка mlflow, mlflow docker, mlflow tracking server, mlflow postgresql, mlflow s3, развертывание mlflow"
og_title: "MLflow на своём сервере: от пустой машины до записанных экспериментов"
og_description: "Полная инструкция по установке MLflow 3.16: хранилища, аутентификация, обратный прокси, диагностика и бэкапы."
updated: 2026-10-08
---

MLflow ведёт учёт экспериментов машинного обучения: какие параметры вы подобрали, что получилось по метрикам, какая модель откуда взялась. Без него это живёт в блокнотах и в голове, и через месяц никто не вспомнит, чем `model_final_v3_new.pkl` отличался от `model_final_v3.pkl`.

Работать с MLflow можно и локально, записывая всё в папку рядом с блокнотом. Но как только результаты нужны команде — нужен сервер: общее хранилище метаданных, общее хранилище артефактов и вход по паролю.

Инструкция проверена в сентябре 2026 года на MLflow 3.16.0.

## Что изменилось в третьей версии

Если вы читали инструкции эпохи MLflow 2, четыре вещи вас удивят.

**Интерфейс теперь ведёт в GenAI.** Открыв эксперимент, вы попадаете не в таблицу прогонов, а в раздел с трассировками, промптами и «песочницей». Классический учёт экспериментов никуда не делся, но живёт под переключателем **Model training** в левом верхнем углу. Это не поломка и не ошибка настройки — так теперь выглядит MLflow.

**Появилась защита от кросс-доменных запросов, и она ломает установку за обратным прокси.** По умолчанию сервер принимает запросы только с localhost. Поставьте его за Nginx на своём домене — и интерфейс отдаст `Request error / INTERNAL_ERROR`, тогда как REST API продолжит работать как ни в чём не бывало. Разбор и лечение — в шаге про HTTPS; это главная ловушка этой установки.

**Аутентификация есть, но её надо включать и доустанавливать.** Ключ `--app-name basic-auth` без дополнительного пакета просто не запустит сервер.

**Официальный образ неполный.** В `ghcr.io/mlflow/mlflow` нет ни драйвера PostgreSQL, ни клиента S3, ни пакета для аутентификации. Для рабочей установки образ придётся собрать свой — из трёх строк, но придётся.

## Что мы будем делать

Возьмём чистый сервер и доведём до состояния, когда по адресу вида `https://mlflow.example.com` открывается MLflow с паролем и действующим сертификатом, метаданные лежат в PostgreSQL, артефакты — в S3, а из ноутбука на своей машине вы пишете туда эксперименты одной строкой.

Установка занимает около полутора часов.

## Что понадобится

- **Сервер** с Ubuntu 24.04 LTS или 26.04 LTS, от 2 ядер и 4 ГБ оперативной памяти, диск от 40 ГБ. MLflow нетребователен: тяжёлое у него — не сервер, а хранилище артефактов, и оно снаружи.
- **Доменное имя** и доступ к DNS.
- **S3-совместимое хранилище** — облачное или своё. Понадобятся адрес, ключ, секрет и имя бакета.
- **Компьютер** с терминалом и около полутора часов.

## Как всё устроено

```text
   Ваш ноутбук                        Браузер
   mlflow.log_metric(...)                │
        │                                │
        └────────────┬───────────────────┘
                     │  https://mlflow.example.com
     ┌───────────────┴──────────────────────────────┐
     │  Сервер (Ubuntu)                             │
     │                                              │
     │   Nginx  :80 → :443   HTTPS-сертификат       │
     │      │                                       │
     │      ▼  127.0.0.1:5000                       │
     │   MLflow tracking server ──► PostgreSQL      │
     │      │                       (метаданные)    │
     │      │  внутренняя сеть Docker               │
     └──────┼───────────────────────────────────────┘
            │
            ▼  артефакты проксируются сервером
        S3-хранилище (модели, графики, файлы)
```

Что здесь что:

- **Tracking server** — само приложение MLflow: интерфейс, API и приём записей от ваших ноутбуков.
- **PostgreSQL** — метаданные: эксперименты, прогоны, параметры, метрики. Именно база, а не файлы: на файловом хранилище MLflow не умеет ни фильтровать, ни сортировать по метрикам.
- **S3** — артефакты: сохранённые модели, графики, отчёты. Всё, что не помещается в строку таблицы.
- **Проксирование артефактов** — сервер скачивает и отдаёт артефакты сам, поэтому ключи от S3 нужны только ему, а не каждому, кто пишет эксперименты. Это важная деталь: без неё ключи от хранилища расходятся по ноутбукам всей команды.
- **Nginx** — единственная часть, доступная из интернета.
## Шаг 1. Подготовьте сервер

Если сервер уже настроен по правилам — пользователь без root, вход по ключу, файрвол — переходите к шагу 2.

**На вашем компьютере** подключитесь к серверу:

```bash
ssh root@SERVER_IP
```

**На сервере** обновите систему и заведите рабочего пользователя:

```bash
apt update && apt upgrade -y
adduser deploy
usermod -aG sudo deploy
```

Скопируйте свой ключ. **На вашем компьютере:**

```bash
ssh-copy-id deploy@SERVER_IP
ssh deploy@SERVER_IP
```

Убедившись, что вход по ключу работает, **на сервере** запретите вход паролем:

```bash
sudo tee /etc/ssh/sshd_config.d/01-hardening.conf > /dev/null <<'EOF'
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
EOF
sudo sshd -t && sudo systemctl restart ssh
sudo sshd -T | grep -E '^(permitrootlogin|passwordauthentication)'
```

Ожидаемый результат — две строки со словом `no`.

> **Почему имя файла начинается с `01-`.** Файлы в `/etc/ssh/sshd_config.d/` читаются по алфавиту, и побеждает **первое** встреченное значение, а не последнее. У большинства провайдеров уже лежит `50-cloud-init.conf` со строкой `PasswordAuthentication yes`. Файл с именем `99-...` был бы прочитан после него и не подействовал бы — вход по паролю остался бы открытым, хотя выглядело бы всё правильно.

Закройте периметр и защитите SSH от перебора:

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable

sudo apt install -y fail2ban unattended-upgrades
sudo systemctl enable --now fail2ban
sudo dpkg-reconfigure -plow unattended-upgrades
```

Наконец, заведите **A-запись** домена, указывающую на IP сервера, и дождитесь, пока она разойдётся:

```bash
nslookup mlflow.example.com
```

Без работающей записи сертификат не выпустится: Let's Encrypt проверяет владение доменом обращением по нему.

## Шаг 2. Соберите образ

Официальный образ MLflow неполон для рабочей установки: в нём нет драйвера PostgreSQL, клиента S3 и пакета аутентификации. Проверить это можно прямо сейчас:

```bash
docker run --rm ghcr.io/mlflow/mlflow:v3.16.0 python -c \
  "import importlib.util as u; print([m for m in ('psycopg2','boto3') if not u.find_spec(m)])"
```

Ожидаемый результат — `['psycopg2', 'boto3']`, то есть отсутствуют оба.

Поэтому первым делом соберём свой образ. **На сервере:**

```bash
mkdir -p ~/mlflow && cd ~/mlflow

cat > Dockerfile <<'EOF'
FROM ghcr.io/mlflow/mlflow:v3.16.0

# mlflow[auth] — иначе `--app-name basic-auth` не стартует: серверу нужен
# Flask-WTF для защиты от подделки межсайтовых запросов.
# psycopg2 — драйвер PostgreSQL, boto3 — клиент S3. Ни того, ни другого,
# ни третьего в официальном образе нет.
RUN pip install --no-cache-dir "mlflow[auth]==3.16.0" psycopg2-binary boto3
EOF
```

Версия зафиксирована и в образе, и в пакете: если они разъедутся, поведение станет непредсказуемым.

## Шаг 3. Создайте файл с секретами

**На сервере, в каталоге `~/mlflow`**, подставив свой домен и данные хранилища:

```bash
DOMAIN=mlflow.example.com

cat > .env <<EOF
MLFLOW_DOMAIN=${DOMAIN}

POSTGRES_PASSWORD=$(openssl rand -hex 24)

# Ключ подписи форм. Обязателен для basic-auth и должен быть одинаковым,
# если серверов когда-нибудь станет больше одного.
MLFLOW_FLASK_SERVER_SECRET_KEY=$(openssl rand -hex 32)

# Доступ к хранилищу артефактов. Эти ключи знает только сервер.
AWS_ACCESS_KEY_ID=СЮДА_КЛЮЧ_ОТ_ХРАНИЛИЩА
AWS_SECRET_ACCESS_KEY=СЮДА_СЕКРЕТ_ОТ_ХРАНИЛИЩА
MLFLOW_S3_ENDPOINT_URL=https://s3.example.com
MLFLOW_ARTIFACTS_BUCKET=s3://mlflow-artifacts
EOF

chmod 600 .env
```

Замените четыре последних значения на данные своего хранилища. Если оно у облачного провайдера, адрес и ключи выдаются в его панели; для Amazon S3 строку `MLFLOW_S3_ENDPOINT_URL` нужно убрать вовсе — она нужна только совместимым хранилищам.

| Переменная | Что делает |
|---|---|
| `POSTGRES_PASSWORD` | Пароль базы метаданных. |
| `MLFLOW_FLASK_SERVER_SECRET_KEY` | Подпись форм; без неё аутентификация не запустится. |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | Доступ к хранилищу артефактов. Имена именно такие: MLflow ходит в S3 через boto3, а тот читает стандартные переменные. |
| `MLFLOW_S3_ENDPOINT_URL` | Адрес хранилища, если оно не Amazon. |
| `MLFLOW_ARTIFACTS_BUCKET` | Куда складывать артефакты. |

**Сохраните файл в менеджер паролей.** Без ключей от хранилища восстановленная база будет знать про артефакты, но не сможет их отдать.

## Шаг 4. Опишите контейнеры

```bash
nano compose.yaml
```

```yaml
name: mlflow

services:
  postgres:
    image: postgres:17-alpine
    restart: unless-stopped
    environment:
      POSTGRES_USER: mlflow
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
      POSTGRES_DB: mlflow
    volumes:
      - postgres-data:/var/lib/postgresql/data
    deploy:
      resources:
        limits:
          memory: 1g
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U mlflow"]
      interval: 10s
      timeout: 5s
      retries: 10

  mlflow:
    build: .
    image: mlflow-local:3.16.0
    restart: unless-stopped
    depends_on:
      postgres:
        condition: service_healthy
    environment:
      MLFLOW_FLASK_SERVER_SECRET_KEY: ${MLFLOW_FLASK_SERVER_SECRET_KEY}
      AWS_ACCESS_KEY_ID: ${AWS_ACCESS_KEY_ID}
      AWS_SECRET_ACCESS_KEY: ${AWS_SECRET_ACCESS_KEY}
      MLFLOW_S3_ENDPOINT_URL: ${MLFLOW_S3_ENDPOINT_URL}
      # Без этих двух строк интерфейс за обратным прокси не работает.
      # Подробности — в следующем шаге.
      MLFLOW_SERVER_ALLOWED_HOSTS: ${MLFLOW_DOMAIN}
      MLFLOW_SERVER_CORS_ALLOWED_ORIGINS: https://${MLFLOW_DOMAIN}
    command: >
      mlflow server
      --host 0.0.0.0 --port 5000
      --app-name basic-auth
      --backend-store-uri postgresql+psycopg2://mlflow:${POSTGRES_PASSWORD}@postgres/mlflow
      --serve-artifacts
      --artifacts-destination ${MLFLOW_ARTIFACTS_BUCKET}
    ports:
      - "127.0.0.1:5000:5000"
    deploy:
      resources:
        limits:
          memory: 2g

volumes:
  postgres-data:
```

Разберём ключи запуска — каждый из них решает свою задачу.

**`--backend-store-uri`** отправляет метаданные в PostgreSQL. Без базы MLflow пишет в файлы, и тогда не работают ни поиск по метрикам, ни сортировка, ни сравнение прогонов — то есть ровно то, ради чего его ставят.

**`--serve-artifacts` вместе с `--artifacts-destination`** включает проксирование: клиент отправляет артефакт на сервер, а тот кладёт его в S3 сам. Альтернатива — раздать ключи от хранилища всем, кто пишет эксперименты; проксирование избавляет от этого.

**`--app-name basic-auth`** включает вход по паролю. Без него MLflow открыт всем, кто дотянется до порта.

**Порт на `127.0.0.1`** — наружу отдаст Nginx.

Проверьте файл:

```bash
docker compose config -q
```

## Шаг 5. Поставьте Nginx, включите HTTPS и обойдите главную ловушку

Сначала запустим сервер:

```bash
docker compose up -d --build
docker compose logs --tail=20 mlflow
```

Затем поставим Nginx:

```bash
sudo apt install -y nginx
sudo nano /etc/nginx/sites-available/mlflow
```

Вставьте, заменив домен:

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name mlflow.example.com;

    location / {
        proxy_pass http://127.0.0.1:5000;

        proxy_set_header Host              $host;
        proxy_set_header X-Real-IP         $remote_addr;
        proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # Модель может весить гигабайты: и загрузка, и отдача идут через
        # сервер, поэтому потолок размера тела снимаем, а таймаут поднимаем.
        client_max_body_size 0;
        proxy_read_timeout 600s;
    }
}
```

Включите сайт и выпустите сертификат:

```bash
sudo ln -s /etc/nginx/sites-available/mlflow /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx

sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d mlflow.example.com --agree-tos -m YOUR_EMAIL --redirect --no-eff-email
```

Продление настраивать не нужно, пакет приносит системный таймер:

```bash
systemctl list-timers certbot.timer
sudo certbot renew --dry-run
```

### Ловушка, из-за которой интерфейс «сломан», а API работает

Это место стоит прочитать до того, как вы столкнётесь с симптомом.

MLflow 3 проверяет заголовки `Host` и `Origin` и по умолчанию принимает запросы **только с localhost**. Сервер за обратным прокси отвечает на домене — и защита начинает резать запросы, которые интерфейс шлёт сам себе.

Выглядит это обманчиво: страница открывается, разделы на месте, а вместо таблицы прогонов — надпись **Request error / INTERNAL_ERROR**. При этом `curl` к API отвечает нормально, и складывается ощущение, что сломан браузер или сборка интерфейса.

В журнале сервера видно настоящую причину:

```text
WARNING mlflow.server.fastapi_security: Blocked cross-origin request from https://mlflow.example.com
INFO: "POST /ajax-api/2.0/mlflow/runs/search HTTP/1.1" 403 Forbidden
```

Лечится двумя переменными, которые мы уже прописали в `compose.yaml`:

```yaml
MLFLOW_SERVER_ALLOWED_HOSTS: ${MLFLOW_DOMAIN}
MLFLOW_SERVER_CORS_ALLOWED_ORIGINS: https://${MLFLOW_DOMAIN}
```

Первая разрешает домен в заголовке `Host`, вторая — тот же домен как источник запроса. Обе принимают список через запятую, если доменов несколько.

> **Отключать защиту целиком не нужно.** У MLflow есть переменная `MLFLOW_SERVER_DISABLE_SECURITY_MIDDLEWARE`, и в интернете уже советуют «просто выключить». Она снимает и проверку `Host`, то есть открывает подмену адреса, и защиту от кросс-доменных запросов разом. Перечислить свой домен — работа на одну строку, и она не отменяет защиту, а настраивает её.

Проверьте результат:

```bash
docker compose up -d
curl -I https://mlflow.example.com
```

## Шаг 6. Первый вход и смена пароля

Откройте `https://mlflow.example.com`. Браузер спросит логин и пароль — MLflow использует обычную HTTP-аутентификацию, поэтому окно будет системным, а не страницей сайта.

Учётные данные по умолчанию: **`admin` / `password1234`**. Они одинаковы у всех установок MLflow в мире, поэтому смените пароль немедленно:

```bash
curl -X PATCH https://mlflow.example.com/api/2.0/mlflow/users/update-password \
  -u admin:password1234 \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "СЮДА_НОВЫЙ_ДЛИННЫЙ_ПАРОЛЬ"}'
```

Ожидаемый результат — пустой ответ с кодом 200. После этого старый пароль перестаёт работать.

Завести коллегу можно тем же способом:

```bash
curl -X POST https://mlflow.example.com/api/2.0/mlflow/users/create \
  -u admin:ВАШ_НОВЫЙ_ПАРОЛЬ \
  -H "Content-Type: application/json" \
  -d '{"username": "analyst", "password": "ПАРОЛЬ_КОЛЛЕГИ"}'
```

## Шаг 7. Проверьте живым экспериментом

Открывшийся интерфейс ещё ничего не доказывает: записи в нём нет. Запишем настоящий прогон.

**На вашем компьютере:**

```bash
python3 -m venv ~/mlflow-env
source ~/mlflow-env/bin/activate
pip install mlflow
```

Создайте файл `proverka.py`:

```python
import mlflow

mlflow.set_tracking_uri("https://mlflow.example.com")
mlflow.set_experiment("proverka")

with mlflow.start_run(run_name="pervyy-progon"):
    mlflow.log_param("model", "gradient_boosting")
    mlflow.log_param("max_depth", 5)
    mlflow.log_metric("roc_auc", 0.8206)
    with open("report.txt", "w") as f:
        f.write("Это артефакт\n")
    mlflow.log_artifact("report.txt")

print("записано")
```

Запустите, передав учётные данные через окружение:

```bash
export MLFLOW_TRACKING_USERNAME=admin
export MLFLOW_TRACKING_PASSWORD=ВАШ_НОВЫЙ_ПАРОЛЬ
python proverka.py
```

Ожидаемый результат — строка `записано` и ссылка на прогон.

Откройте интерфейс и переключитесь в режим **Model training** — тот самый переключатель в левом верхнем углу. В эксперименте `proverka` появится прогон:

![Таблица прогонов в MLflow](https://s3.twcstorage.ru/44a93b74-shakhbanov/uploads/2026/09/af4nLaeJkRDzEKTJuexI2A.webp)

*Таблица прогонов. Обратите внимание на переключатель GenAI / Model training слева вверху: в третьей версии MLflow интерфейс открывается в GenAI-режиме, и классический учёт экспериментов живёт под второй вкладкой.*

Клик по прогону открывает его параметры, метрики и артефакты:

![Страница прогона в MLflow](https://s3.twcstorage.ru/44a93b74-shakhbanov/uploads/2026/09/8Af5UNF6bR7n3B0emaYRLg.webp)

*Страница прогона: параметры, метрики и вложенные файлы. Если артефакт открывается — значит проксирование в S3 работает и ключи от хранилища вашему ноутбуку не нужны.*

Успех означает, что работает вся цепочка: клиент прошёл аутентификацию, метаданные легли в PostgreSQL, артефакт уехал в S3 через сервер.
## Что делать, если не работает

### Интерфейс открылся, но вместо прогонов «Request error / INTERNAL_ERROR»

Это та самая защита от кросс-доменных запросов. Убедитесь прямо:

```bash
docker compose logs --tail=50 mlflow | grep -i "blocked cross-origin"
```

Если такие строки есть — проверьте, что в `compose.yaml` заданы `MLFLOW_SERVER_ALLOWED_HOSTS` и `MLFLOW_SERVER_CORS_ALLOWED_ORIGINS`, и что домен в них совпадает с тем, по которому вы открываете сайт, включая схему `https://` во второй переменной. После правки:

```bash
docker compose up -d
```

### Сервер не стартует, в журнале ошибка про Flask-WTF

```text
ImportError: The MLflow basic auth app requires the Flask-WTF package
```

Собран официальный образ вместо своего. Проверьте, что в `compose.yaml` у сервиса `mlflow` стоит `build: .`, а рядом лежит `Dockerfile` с `mlflow[auth]`, и пересоберите:

```bash
docker compose build --no-cache mlflow && docker compose up -d
```

### Сервер не стартует, ошибка про psycopg2

Та же причина: используется официальный образ, в котором нет драйвера PostgreSQL. Лечение то же — пересборка своего образа.

### Прогон записывается, а артефакт не загружается

Проверьте доступ к хранилищу изнутри контейнера:

```bash
docker compose exec mlflow python -c "
import boto3, os
s3 = boto3.client('s3', endpoint_url=os.getenv('MLFLOW_S3_ENDPOINT_URL'))
print([b['Name'] for b in s3.list_buckets()['Buckets']])
"
```

Пустой список или ошибка доступа означают неверные ключи либо адрес хранилища. Список бакетов без вашего — значит бакет не создан: MLflow сам его не создаёт.

### Клиент не может подключиться: 401

Учётные данные не переданы. Они берутся из окружения:

```bash
export MLFLOW_TRACKING_USERNAME=admin
export MLFLOW_TRACKING_PASSWORD=ваш_пароль
```

Если пароль верный, а 401 остаётся — проверьте, что обращаетесь по `https://`, а не по `http://`: после редиректа заголовок аутентификации теряется.

### Загрузка большой модели обрывается

Артефакты идут через Nginx, и по умолчанию он ограничивает размер тела запроса. В конфигурации должно быть `client_max_body_size 0;` и увеличенный `proxy_read_timeout`. После правки:

```bash
sudo nginx -t && sudo systemctl reload nginx
```

### Закончилось место на диске

```bash
df -h
docker system df
```

У MLflow база растёт медленно, а вот образы после пересборок копятся:

```bash
docker image prune -a
```

Артефакты лежат в S3 и место на сервере не занимают — это одна из причин выносить их наружу.

## Обновление

**Сначала резервная копия** — обновление меняет схему базы.

Посмотрите в [списке релизов](https://github.com/mlflow/mlflow/releases), что изменилось. **На сервере, в каталоге `~/mlflow`** поднимите версию в двух местах сразу — в `Dockerfile` и в теге образа:

```bash
nano Dockerfile      # FROM ghcr.io/mlflow/mlflow:v3.17.0 и mlflow[auth]==3.17.0
nano compose.yaml    # image: mlflow-local:3.17.0
```

Версия в образе и в пакете обязана совпадать: иначе внутри окажутся две разные установки MLflow.

Пересоберите и запустите:

```bash
docker compose build mlflow
docker compose up -d
```

Схему базы MLflow приводит в порядок сам при старте. Проверьте, что сервер поднялся и данные на месте:

```bash
docker compose logs --tail=30 mlflow
curl -I https://mlflow.example.com
```

**Откат** — вернуть прежние версии в обоих файлах и пересобрать. Но если новая версия успела изменить схему, надёжен только откат из копии.

## Резервное копирование

Копия состоит из трёх частей, и все три обязательны.

1. **База метаданных** — эксперименты, прогоны, метрики, пользователи и их пароли.
2. **Файл `.env`** — без ключей от хранилища восстановленный сервер не отдаст ни одного артефакта.
3. **Само хранилище артефактов** — оно снаружи, и за его копированием следит ваш провайдер S3, а не вы. Проверьте, включено ли у бакета версионирование.

### Как снять копию

**На сервере, в каталоге `~/mlflow`:**

```bash
docker compose exec -T postgres pg_dump -U mlflow -Fc mlflow > mlflow-$(date +%F).dump
```

Проверьте, что файл не пустой:

```bash
ls -lh mlflow-*.dump
```

**Заберите копию с сервера. На вашем компьютере:**

```bash
scp deploy@SERVER_IP:~/mlflow/mlflow-*.dump ~/backups/
scp deploy@SERVER_IP:~/mlflow/.env ~/backups/
```

### Ежедневная копия

```bash
nano ~/mlflow/backup.sh
```

```bash
#!/bin/bash
set -euo pipefail

BACKUP_DIR="$HOME/mlflow-backups"
mkdir -p "$BACKUP_DIR"

cd "$HOME/mlflow"
docker compose exec -T postgres pg_dump -U mlflow -Fc mlflow \
  > "$BACKUP_DIR/mlflow-$(date +%F).dump"

find "$BACKUP_DIR" -name 'mlflow-*.dump' -mtime +14 -delete
```

```bash
chmod +x ~/mlflow/backup.sh
~/mlflow/backup.sh && ls -lh ~/mlflow-backups/
crontab -e
```

Допишите строку:

```text
30 3 * * * /home/deploy/mlflow/backup.sh >> /home/deploy/mlflow-backups/backup.log 2>&1
```

### Как восстановиться

```bash
docker compose stop mlflow
docker compose exec -T postgres pg_restore -U mlflow -d mlflow --clean --if-exists < mlflow-2026-09-07.dump
docker compose up -d
```

Если восстанавливаетесь на новом сервере, положите рядом сохранённый `.env` с теми же ключами от хранилища — иначе база будет знать про артефакты, которые сервер не сможет достать.

## Промышленная эксплуатация

**За чем следить.** У MLflow узкое место не в нагрузке, а в связности: сервер должен видеть и базу, и хранилище.

```bash
docker compose ps
df -h /
sudo certbot certificates
curl -sk -o /dev/null -w "%{http_code}\n" -u admin:пароль https://mlflow.example.com/health
```

Адрес `/health` отвечает без авторизации и годится для внешней проверки доступности — заведите её.

**Отдельно проверяйте хранилище.** Отказ S3 не роняет сервер: интерфейс продолжает работать, метаданные пишутся, и только артефакты молча перестают сохраняться. Периодическая проверка через `boto3` из раздела диагностики стоит того, чтобы поставить её в расписание.

**Ключи от хранилища не должны расходиться по команде.** Ради этого включено проксирование артефактов: ключи знает только сервер. Если кто-то попросит их «чтобы напрямую» — это откат к схеме, где отзыв доступа у одного человека означает смену ключей у всех.

**Что схема даёт и чего не даёт.** Даёт: общий учёт экспериментов с поиском по метрикам, вход по паролю, HTTPS, артефакты во внешнем хранилище, ограничения памяти и проверяемые копии. Не даёт отказоустойчивости: сервер один, и его отказ останавливает запись экспериментов. Для команды это обычно приемлемо — расчёты продолжаются, теряется только учёт, — но если MLflow встроен в конвейер обучения, стоит вынести базу на отдельный узел с репликой.

## Проверочный чек-лист

- [ ] Сервер: пользователь без root, вход по ключу, вход паролем запрещён
- [ ] Файрвол включён, открыты только 22, 80 и 443
- [ ] fail2ban и автообновления безопасности включены
- [ ] A-запись домена ведёт на IP сервера
- [ ] Свой образ собран: mlflow[auth], psycopg2, boto3
- [ ] Файл .env создан, права 600, пароли случайные
- [ ] Ключи от хранилища сохранены в менеджере паролей
- [ ] Бакет для артефактов создан
- [ ] compose.yaml: порт на 127.0.0.1, лимиты памяти заданы
- [ ] MLFLOW_SERVER_ALLOWED_HOSTS и CORS_ALLOWED_ORIGINS содержат ваш домен
- [ ] Nginx: client_max_body_size 0 и увеличенный proxy_read_timeout
- [ ] Сертификат выпущен, certbot renew --dry-run успешен
- [ ] Пароль admin сменён с password1234
- [ ] Тестовый прогон записался, метрика и артефакт видны в интерфейсе
- [ ] Артефакт открывается из интерфейса (проксирование работает)
- [ ] Резервная копия базы снимается, .env сохранён отдельно
- [ ] Версионирование бакета проверено
- [ ] Восстановление из копии проверено
- [ ] Внешняя проверка доступности настроена

## Что мы получили

На сервере работает MLflow 3.16 с входом по паролю и сертификатом, который продлевается сам. Метаданные лежат в PostgreSQL, поэтому поиск и сортировка по метрикам работают. Артефакты уходят в S3 через сервер — ключи от хранилища знает только он, а не каждый ноутбук в команде.

Периметр закрыт: наружу смотрит один Nginx, MLflow слушает локальный адрес, база не публикуется вовсе. Защита от подмены адреса и кросс-доменных запросов не отключена, а настроена на ваш домен — та самая настройка, отсутствие которой выглядит как сломанный интерфейс при исправном API.

Дальше остаётся то, ради чего всё затевалось: писать в него эксперименты и перестать гадать, чем `model_final_v3` отличался от `model_final_v3_new`.

---

*Инструкция проверена в сентябре 2026 года на MLflow 3.16.0, Ubuntu 24.04 LTS, Docker Compose v2, PostgreSQL 17, Nginx и Certbot.*
