#!/usr/bin/env bash
# Дополнительная копия базы блога — в российский S3, мимо диска этого хоста.
#
# База управляемая и стоит в России (Timeweb Cloud, docs/legal/README.md):
# основные копии делает её хостинг и хранит там же. Этот скрипт — второй
# рубеж на случай потери самой учётной записи у хостинга, и только при
# заданном российском S3 (`BACKUP_S3_*`, регион ru-1).
#
# Копию на этом хосте держать нельзя: он за рубежом, и зашифрованный дамп —
# всё равно хранение базы с данными граждан РФ за пределами РФ (ч. 5 ст. 18
# 152-ФЗ). Поэтому копия лишь проходит через диск по дороге в S3 и удаляется.
# Шифруется до отправки: в ней адреса, хеши паролей, переписка с агентом и
# записи о согласиях.
set -euo pipefail

cd "$(dirname "$0")/../.."
source deploy/scripts/lib.sh

if [ -z "${BACKUP_S3_BUCKET:-}" ]; then
  say "Копии базы делает её хостинг. Перед рискованной миграцией — ручной снимок"
  say "в панели Timeweb. Здесь копию не снимаю: хост за рубежом, а S3 не задан."
  exit 0
fi

require BACKUP_PASSPHRASE POSTGRESQL_HOST POSTGRESQL_PORT POSTGRESQL_DBNAME \
  POSTGRESQL_READONLY_PASSWORD
: "${BACKUP_DIR:=/var/backups/shakhbanov}"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
NAME="shakhbanov-${STAMP}.dump"
TARGET="${BACKUP_DIR}/${NAME}.gpg"

# Клиент той же старшей версии, что и сервер: pg_dump младше сервера не
# работает, а управляемая база — 18. Сеть хоста — у неё есть IPv6.
PG_CLIENT_IMAGE="postgres:18.6-alpine"

dump_database() {
  docker run --rm -i --network host \
    -e PGHOST="$POSTGRESQL_HOST" -e PGPORT="$POSTGRESQL_PORT" \
    -e PGUSER=shk_readonly -e PGPASSWORD="$POSTGRESQL_READONLY_PASSWORD" \
    -e PGDATABASE="$POSTGRESQL_DBNAME" -e PGSSLMODE=require \
    "$PG_CLIENT_IMAGE" pg_dump --format=custom --compress=9 --no-owner --no-privileges
}

list_archive() {
  docker run --rm -i "$PG_CLIENT_IMAGE" pg_restore --list
}

mkdir -p "$BACKUP_DIR"

# Место проверяется заранее. Копия, начатая на переполненном диске, не просто
# не удастся — она добьёт то место, которого не хватает базе.
# Вдвое против размера копии: на время проверки рядом с зашифрованным файлом
# лежит расшифрованный.
NEED_MB=2048
HAVE_MB="$(free_megabytes "$BACKUP_DIR")"
if [ "$HAVE_MB" -lt "$NEED_MB" ]; then
  die "Свободно ${HAVE_MB} МБ, нужно минимум ${NEED_MB} МБ"
fi

say "Снимаю копию базы"
# Формат custom: он сжат, допускает частичное восстановление и не зависит от порядка
# объектов. `--no-owner` — чтобы копия восстанавливалась под любой ролью.
dump_database \
  | gpg --batch --yes --symmetric --cipher-algo AES256 \
        --passphrase "$BACKUP_PASSPHRASE" --output "$TARGET"

SIZE="$(stat -c %s "$TARGET")"
if [ "$SIZE" -lt 1024 ]; then
  rm -f "$TARGET"
  die "Копия подозрительно мала (${SIZE} байт) — считаю её неудачной"
fi

# Целостность проверяется сразу: копия, которую нельзя расшифровать, ничем не
# отличается от отсутствующей — а узнать об этом в день аварии поздно.
#
# Проверка разбирает оглавление архива — то есть читает и расшифровку, и
# структуру дампа, а не только первые байты.
#
# Прежняя редакция брала `head -c 5` и сверяла подпись PGDMP. Не работала она
# ни разу: `head` закрывал канал после пятого байта, gpg получал EPIPE, а
# `pipefail` превращал это в отказ — скрипт объявлял повреждённой каждую
# успешную копию и не доходил до конца никогда. По той же причине сюда не
# годится и конвейер в `pg_restore --list`: он тоже дочитывает лишь оглавление
# и закрывает канал. Поэтому копия сначала расшифровывается в файл целиком.
say "Проверяю расшифровку и целостность архива"
PLAIN="$(mktemp "${BACKUP_DIR}/verify-XXXXXX.dump")"
# Снимаем расшифрованную копию при любом выходе: держать дамп без шифрования
# рядом с зашифрованным — значит свести шифрование на нет.
trap 'rm -f "$PLAIN"' EXIT
gpg --batch --yes --quiet --decrypt --passphrase "$BACKUP_PASSPHRASE" \
    --output "$PLAIN" "$TARGET" \
  || die "Копия не расшифровывается"
list_archive < "$PLAIN" >/dev/null 2>&1 \
  || die "Архив повреждён: оглавление не читается"
rm -f "$PLAIN"
trap - EXIT

sha256sum "$TARGET" > "${TARGET}.sha256"
say "Копия готова ($((SIZE / 1024 / 1024)) МБ)"

say "Выгружаю в российский S3"
# Удаление — при любом исходе: копия, оставшаяся на этом диске после сбоя
# выгрузки, и есть то хранение за рубежом, ради которого скрипт так устроен.
trap 'rm -f "$TARGET" "${TARGET}.sha256"' EXIT
deploy/scripts/backup_upload.py "$TARGET" "${TARGET}.sha256"
say "Копия выгружена; на этом хосте её нет"

# Отметка для мониторинга: по её возрасту тревога понимает, что копии
# перестали сниматься.
if command -v redis-cli >/dev/null 2>&1 || docker compose ps redis >/dev/null 2>&1; then
  docker compose exec -T redis redis-cli SET "job:last-success:backup" "$(date +%s)" EX 2592000 >/dev/null || true
fi
