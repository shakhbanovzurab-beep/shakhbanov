#!/usr/bin/env bash
# Развёртывание с проверками до, порядком во время и откатом после.
#
# До этого скрипта развёртывание было строкой `docker compose up -d --build`,
# набранной по SSH. Следствий три: миграции применял тот, кто про них помнил;
# порядок «схема, потом код» ничем не задавался; а каждая сборка оставляла
# около полутора гигабайт осиротевших слоёв на диске, где свободно было 1,3 ГБ.
set -euo pipefail

cd "$(dirname "$0")/../.."
source deploy/scripts/lib.sh

: "${MIN_FREE_MB:=5120}"
# Готовность проверяется по двум адресам, а не по одному.
#
# Раньше здесь стоял только `/health` — его отдаёт API. Он поднимается за
# секунды, а Next.js в контейнере `web` — за десятки, и дымовые проверки
# уходили бить по страницам, которых ещё нет: главная и лента отвечали 502 на
# исправном выпуске, скрипт объявлял провал и лез откатываться. Ждать надо и
# API, и страницу, которую отдаёт фронт.
: "${READY_URLS:=${SMOKE_URL:-${SITE_URL:-http://localhost}/health} ${SITE_URL:-http://localhost}/}"
# Сервисы, образы выпуска и проверка их наличия — в `lib.sh`: те же списки
# берёт `rollback.sh`.

# --- Метка выпуска: по ней и откатываться ---
#
# Считается до проверки свободного места: уборка старых выпусков должна знать,
# какие два образа беречь.
RELEASE="$(git rev-parse --short HEAD)"
PREVIOUS="$(cat .deploy-release 2>/dev/null || true)"

# Старые выпуски: `docker image prune` их не трогает — у них есть тег, и
# осиротевшими они не считаются. Обещание «оставляю два последних выпуска»
# стояло в сообщении, но не выполнялось ничем: за неделю на диске оседало
# полтора десятка образов воркера по 2,4 ГБ каждый, и очередная выкатка
# останавливалась на проверке свободного места — с рабочим кодом в репозитории
# и без единой подсказки, что чистить.
#
# `docker rmi repo:tag` снимает тег, а не удаляет образ: пока на тот же слой
# смотрит `latest` или тег бережённого выпуска, образ остаётся на месте.
drop_stale_releases() {
  local service tag
  for service in "${ROLLBACK_IMAGES[@]}"; do
    while read -r tag; do
      case "$tag" in
        latest | "$RELEASE" | "$PREVIOUS" | '<none>') continue ;;
      esac
      docker rmi "shakhbanov-${service}:${tag}" >/dev/null 2>&1 || true
    done < <(docker images "shakhbanov-${service}" --format '{{.Tag}}')
  done
}

# --- До: место на диске ---
# --- Выкатывается закоммиченное ---
#
# Контекст сборки — рабочее дерево, а не ревизия: `docker compose build`
# складывает в образ то, что лежит на диске сию секунду. Однажды это уже
# стоило семи часов простоя: выкатка прошла посреди недописанной правки, в
# образ попали новые узлы графа и ещё не переписанный сборщик, и LangGraph
# отказался собирать граф на каждый вопрос читателя.
#
# Метка выпуска при этом берётся из HEAD — то есть обещает то, чего в образе
# может не быть. Поэтому: грязное дерево останавливает выкатку. Осознанный
# случай — правка конфигурации, которую нельзя закоммитить прямо сейчас, —
# разрешается явно: ALLOW_DIRTY=1.
if [ -z "${ALLOW_DIRTY:-}" ] && [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  printf '\033[1;31m✗\033[0m Рабочее дерево грязное: в образ попадёт не то, что обещает метка выпуска.\n'
  git status --short --untracked-files=no | sed 's/^/    /'
  printf '  Закоммитьте правки или запустите с ALLOW_DIRTY=1, если знаете, что делаете.\n'
  exit 1
fi

HAVE_MB="$(free_megabytes /)"
say "Свободно на диске: ${HAVE_MB} МБ"
if [ "$HAVE_MB" -lt "$MIN_FREE_MB" ]; then
  warn "Меньше ${MIN_FREE_MB} МБ — чищу образы и кэш сборки"
  drop_stale_releases
  docker image prune -f >/dev/null
  docker builder prune -f >/dev/null || true
  HAVE_MB="$(free_megabytes /)"
  [ "$HAVE_MB" -ge "$MIN_FREE_MB" ] || die "После очистки всё ещё ${HAVE_MB} МБ. Сборка не начинается."
fi

# --- До: копия базы ---
if [ "${SKIP_BACKUP:-0}" != "1" ]; then
  say "Снимаю копию базы перед миграциями"
  deploy/scripts/backup.sh
fi

# --- До: файл общего секрета для Alertmanager ---
#
# Alertmanager не умеет подставлять переменные окружения в свой конфиг и читает
# токен из файла. Файл монтируется из репозитория, но в него не коммитится: без
# этого шага Docker создал бы на его месте каталог, и служба тревог молча не
# поднялась бы — то есть система осталась бы без единственного способа сообщить
# о собственной поломке.
ALERT_TOKEN_FILE="deploy/monitoring/alert-token"
# Значение берётся из `.env`, если его не передали окружением.
#
# Загрузить `.env` целиком нельзя: `SMTP_PASSWORD` содержит `)`, `{` и `<` без
# кавычек, и `source .env` обрывается синтаксической ошибкой. Контейнерам это
# безразлично — их файл разбирает Compose, а не bash, — а вот выкатка молча
# оставалась без токена, и служба тревог теряла единственный способ сообщить о
# поломке. Читаем одну строку и только её.
if [ -z "${ALERT_TOKEN:-}" ] && [ -f .env ]; then
  ALERT_TOKEN="$(sed -n 's/^ALERT_TOKEN=//p' .env | head -1)"
fi
if [ -n "${ALERT_TOKEN:-}" ]; then
  printf '%s' "$ALERT_TOKEN" > "$ALERT_TOKEN_FILE"
  chmod 600 "$ALERT_TOKEN_FILE"
else
  warn "ALERT_TOKEN не задан: тревоги не будут доходить до почты"
  : > "$ALERT_TOKEN_FILE"
  chmod 600 "$ALERT_TOKEN_FILE"
fi

# Собираем по одному образу, а не все разом.
#
# Параллельная сборка держит на диске промежуточные слои всех целей сразу.
# Образы бэкенда несут torch — распакованный он весит около двух гигабайт на
# каждую цель, — и на диске этого хоста три одновременные сборки просто не
# помещаются: BuildKit падал с «no space left on device» уже на выгрузке слоёв,
# то есть после двадцати минут работы. По одной цели с очисткой кэша между
# ними медленнее, но помещается.
say "Выпуск ${RELEASE} (предыдущий: ${PREVIOUS:-нет})"
say "Собираю образы по одному"
for service in web api worker; do
  say "  → ${service}"
  docker compose build "$service"
  docker tag "shakhbanov-${service}:latest" "shakhbanov-${service}:${RELEASE}"
  # Кэш нужен внутри одной сборки, между сборками разных целей он только
  # занимает место: следующая цель начинается с другого слоя.
  docker builder prune -f --keep-storage=2GB >/dev/null 2>&1 || true
  say "    свободно: $(free_megabytes /) МБ"
done

# --- Образы песочницы: собираются, только когда менялось их содержимое ---
#
# Compose их не поднимает: из них брокер создаёт контейнер на каждую сессию
# читателя. Выкатка их не трогала вовсе, и правка учебного ядра доезжала до
# прода только руками — на сайте она уже была, а в лаборатории ещё нет, и
# заметить это можно было лишь по поведению. Собираются они долго (образ со
# Spark весит около трёх гигабайт), поэтому не при каждом выпуске, а когда
# менялось то, из чего они собраны.
#
# `lab-installer` в список не входит намеренно: учебное ядро в нём не живёт,
# он только ставит пакеты, которые попросил читатель.
LAB_IMAGES=(lab-sandbox lab-spark)
# Из чего собран образ песочницы: своё ядро, рецепт сборки и набор пакетов.
LAB_SOURCES=(
  backend/src/app/features/lab/sandbox
  backend/Dockerfile
  backend/pyproject.toml
  backend/uv.lock
)

# Надо ли пересобирать. Сравнивается прошлый выпуск с рабочим деревом — с тем
# самым, из которого идёт сборка.
lab_images_stale() {
  local service
  for service in "${LAB_IMAGES[@]}"; do
    docker image inspect "shakhbanov-${service}" >/dev/null 2>&1 || return 0
  done
  # Прошлого выпуска нет или его коммита нет в этом клоне — судить не по чему.
  [ -n "$PREVIOUS" ] || return 0
  git rev-parse --verify --quiet "${PREVIOUS}^{commit}" >/dev/null || return 0
  ! git diff --quiet "$PREVIOUS" -- "${LAB_SOURCES[@]}"
}

if lab_images_stale; then
  say "Собираю образы песочницы"
  for service in "${LAB_IMAGES[@]}"; do
    say "  → ${service}"
    docker compose --profile images build "$service"
    docker builder prune -f --keep-storage=2GB >/dev/null 2>&1 || true
    say "    свободно: $(free_megabytes /) МБ"
  done
  # Уже работающие песочницы остаются на прежнем образе до конца своей сессии:
  # образ выбирается в момент создания контейнера, а простаивающие брокер
  # гасит сам.
  say "  новые сессии пойдут на новом образе, начатые доживут свой срок"
else
  say "Образы песочницы не менялись — пропускаю"
fi

# --- Порядок: схема, потом код ---
say "Поднимаю данные"
docker compose up -d redis nats qdrant

say "Применяю миграции"
docker compose run --rm --no-deps api alembic upgrade head

say "Обновляю сервисы"
docker compose up -d "${SERVICES[@]}"

# Конфиг Caddy примонтирован файлами, а такой монтаж держит inode, который был
# при создании контейнера. Правка, сохранённая заменой файла (так пишут
# редакторы и `git checkout`), до Caddy не доходит, а `up -d` его не
# пересоздаёт — образ прежний. 12.10.2026 так прокси две выкатки подряд жил со
# старым COOP, и вход через Яндекс ID не работал при исправленном коде.
# Поэтому конфиг сверяется с тем, что Caddy видит на самом деле, и при
# расхождении пересоздаётся только он — после проверки конфига в одноразовом
# контейнере: битый конфиг оставил бы без входа и этот сайт, и datrix.tech.
caddy_stale() {
  local pair host inside
  for pair in "deploy/Caddyfile:/etc/caddy/Caddyfile" "deploy/caddy-site.conf:/etc/caddy/site.conf"; do
    host="${pair%%:*}"
    inside="${pair#*:}"
    if [ "$(sha256sum < "$host")" != "$(docker compose exec -T caddy cat "$inside" | sha256sum)" ]; then
      return 0
    fi
  done
  return 1
}
if caddy_stale; then
  say "Конфиг Caddy изменился — проверяю и пересоздаю прокси"
  docker compose run --rm --no-deps --entrypoint caddy caddy \
    validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null \
    || die "Конфиг Caddy не проходит проверку — прокси оставлен прежним"
  docker compose up -d --no-deps --force-recreate caddy
fi

# --- После: дым ---
say "Жду готовности"
# curl следует переходу: прокси отвечает на http постоянным 308 на https, и
# без --location проверка ждала бы 200 две минуты и не дождалась никогда.
READY=0
for _ in $(seq 1 90); do
  ALL=1
  for url in $READY_URLS; do
    if [ "$(curl -s --location -o /dev/null -w '%{http_code}' "$url" || true)" != "200" ]; then
      ALL=0
      break
    fi
  done
  if [ "$ALL" = "1" ]; then
    READY=1
    say "Сервисы отвечают"
    break
  fi
  sleep 2
done
# Не молчим о том, что ожидание истекло: дальше идут дымовые проверки, и без
# этой строки их провал выглядел бы поломкой выпуска, а не недождавшимся
# скриптом.
[ "$READY" = "1" ] || warn "За три минуты ответили не все адреса: $READY_URLS"

if ! deploy/scripts/smoke.sh; then
  warn "Дымовые проверки не прошли"
  if release_images_present "$PREVIOUS"; then
    deploy/scripts/rollback.sh "$PREVIOUS"
    die "Выпуск ${RELEASE} не прошёл дымовые проверки и откачен на ${PREVIOUS}"
  fi
  # Откатиться нечем — значит, снаружи продолжает работать только что
  # развёрнутый выпуск. Сказать об этом прямо важнее, чем сообщить о провале:
  # иначе дежурный уходит чинить то, что, по его мнению, откатилось.
  if [ -z "$PREVIOUS" ]; then
    die "Откатываться некуда: предыдущий выпуск не записан. Снаружи работает ${RELEASE}"
  fi
  die "Откатываться нечем: образов выпуска ${PREVIOUS} на диске нет. Снаружи работает ${RELEASE}"
fi

# Прежний выпуск запоминается для ручного отката (`rollback.sh` без
# аргументов). Повторная выкатка того же кода прежним себя не делает.
if [ -n "$PREVIOUS" ] && [ "$PREVIOUS" != "$RELEASE" ]; then
  echo "$PREVIOUS" > .deploy-previous
fi
echo "$RELEASE" > .deploy-release

# --- Уборка: иначе диск кончится сам собой ---
say "Убираю осиротевшие образы, оставляя два последних выпуска"
drop_stale_releases
docker image prune -f >/dev/null
docker builder prune -f --filter 'until=168h' >/dev/null || true

say "Выпуск ${RELEASE} развёрнут. Свободно: $(free_megabytes /) МБ"
