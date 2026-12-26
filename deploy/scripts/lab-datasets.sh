#!/bin/sh
# Перенос учебных баз между серверами: снять здесь, поднять там, сверить.
#
# Нужен потому, что штатный путь разворачивает не всё. initdb-lab.sh работает
# только на пустом кластере и создаёт лишь dvdrental и pagila из SQL в
# репозитории; аналитические наборы приехали снаружи и в этот путь не входят.
# Пересобирать их на новом сервере из первоисточников значило бы снова качать
# сотню мегабайт, разбирать xlsx и надеяться, что источник на месте.
#
# Поэтому переносится то, что лежит в базе сейчас, — вместе с индексами,
# комментариями и правами. Каталог выгрузки самодостаточен: рядом с дампами
# кладутся SQL роли и грантов из репозитория, и на новом сервере репозиторий
# уже не нужен.
#
#   ./lab-datasets.sh dump    [каталог]   — снять всё в каталог
#   ./lab-datasets.sh restore [каталог]   — поднять всё из каталога
#   ./lab-datasets.sh verify  [каталог]   — сверить объёмы с описью
#
# Куда ходить, задаётся окружением:
#   LAB_PG_CONTAINER   имя контейнера с PostgreSQL (по умолчанию — рабочее)
#   LAB_PG_USER        суперпользователь базы (по умолчанию postgres)
#   LAB_READONLY_PASSWORD  пароль роли чтения; обязателен для restore
#
# Если LAB_PG_CONTAINER пуст, psql и pg_dump берутся из PATH, а адрес — из
# обычных PGHOST/PGPORT/PGUSER. Так скрипт работает и с базой в контейнере, и
# с базой, поставленной пакетом.
set -eu

DIR=${2:-./lab-dump}
PG_CONTAINER=${LAB_PG_CONTAINER:-shakhbanov-lab-postgres-1}
PG_USER=${LAB_PG_USER:-postgres}

# Наборы и их таблицы. Список здесь, а не вычисляется из базы: перенести надо
# ровно учебные наборы, а не всё, что кто-то завёл на этом же сервере.
DATABASES="dvdrental pagila online_retail online_retail_ii clickstream online_shoppers"

# Каталог с SQL роли и грантов относительно этого скрипта.
SQL_DIR="$(CDPATH= cd -- "$(dirname -- "$0")/../sql/lab" 2>/dev/null && pwd || true)"

# --- Обращение к базе -----------------------------------------------------
#
# Одна обёртка на оба режима. Без неё каждый вызов пришлось бы писать дважды,
# и первая же правка развела бы ветки.

# Без -i и с закрытым stdin намеренно. Цикл по описи держит её на своём
# stdin, и `docker exec -i` внутри цикла вычитал бы опись до конца: за одну
# итерацию восстанавливалась одна база, а остальные молча терялись.
pg_run() {
  cmd=$1
  shift
  if [ -n "$PG_CONTAINER" ]; then
    docker exec "$PG_CONTAINER" "$cmd" --username "$PG_USER" "$@" < /dev/null
  else
    "$cmd" --username "$PG_USER" "$@" < /dev/null
  fi
}

# Тот же вызов, но со скармливанием файла: для psql -f через конвейер и для
# pg_restore. Здесь stdin нужен, и он задаётся вызывающим явно.
pg_feed() {
  cmd=$1
  shift
  if [ -n "$PG_CONTAINER" ]; then
    docker exec -i "$PG_CONTAINER" "$cmd" --username "$PG_USER" "$@"
  else
    "$cmd" --username "$PG_USER" "$@"
  fi
}

psql_q() {
  # -tA: голое значение без рамки и заголовка — его сразу можно сравнивать.
  pg_run psql --dbname "$1" --tuples-only --no-align --command "$2"
}

db_exists() {
  pg_run psql --dbname postgres --tuples-only --no-align \
    --command "SELECT 1 FROM pg_database WHERE datname = '$1'" | grep -q 1
}

# Число строк во всех таблицах базы. Считается запросом, а не из статистики:
# pg_stat_user_tables врёт до ANALYZE, и опись оказалась бы бессмысленной.
row_count() {
  psql_q "$1" "
    SELECT coalesce(sum(cnt), 0) FROM (
      SELECT (xpath('/row/c/text()',
              query_to_xml(format('SELECT count(*) AS c FROM %I.%I', schemaname, relname),
                           false, true, '')))[1]::text::bigint AS cnt
      FROM pg_stat_user_tables
    ) t"
}

# --- Снятие ---------------------------------------------------------------

do_dump() {
  mkdir -p "$DIR"
  : > "$DIR/manifest.tsv"

  for db in $DATABASES; do
    if ! db_exists "$db"; then
      echo "пропуск: базы «$db» на этом сервере нет" >&2
      continue
    fi
    # -Fc: свой формат вместо текста. Он сжат, восстанавливается параллельно и
    # переживает смену версии PostgreSQL вверх, чего простой SQL-дамп с
    # COPY-данными на миллион строк не обещает.
    if [ -n "$PG_CONTAINER" ]; then
      docker exec "$PG_CONTAINER" pg_dump --username "$PG_USER" --format=custom \
        --no-owner --no-privileges "$db" > "$DIR/$db.dump"
    else
      pg_dump --username "$PG_USER" --format=custom \
        --no-owner --no-privileges "$db" > "$DIR/$db.dump"
    fi

    rows=$(row_count "$db")
    size=$(wc -c < "$DIR/$db.dump" | tr -d ' ')
    printf '%s\t%s\t%s\n' "$db" "$rows" "$size" >> "$DIR/manifest.tsv"
    echo "снято: $db — $rows строк, $((size / 1024 / 1024)) МБ"
  done

  # Права едут вместе с данными. Дамп снят без владельцев и привилегий
  # намеренно: на новом сервере роль заводится заново, и переносить ссылку на
  # старую было бы переносом чужого состояния.
  if [ -n "$SQL_DIR" ] && [ -f "$SQL_DIR/00-role.sql" ]; then
    cp "$SQL_DIR/00-role.sql" "$SQL_DIR/20-grants.sql" "$DIR/"
    echo "снято: SQL роли и грантов"
  else
    echo "внимание: SQL роли не найден рядом со скриптом — restore потребует репозиторий" >&2
  fi

  echo
  echo "готово: $DIR ($(du -sh "$DIR" | cut -f1))"
  echo "перенесите каталог целиком и запустите там: $0 restore $DIR"
}

# --- Восстановление -------------------------------------------------------

do_restore() {
  [ -f "$DIR/manifest.tsv" ] || { echo "нет описи $DIR/manifest.tsv" >&2; exit 1; }
  [ -n "${LAB_READONLY_PASSWORD:-}" ] || {
    echo "не задан LAB_READONLY_PASSWORD — роль чтения не завести" >&2
    exit 1
  }

  role_sql="$DIR/00-role.sql"
  grants_sql="$DIR/20-grants.sql"
  [ -f "$role_sql" ] || role_sql="$SQL_DIR/00-role.sql"
  [ -f "$grants_sql" ] || grants_sql="$SQL_DIR/20-grants.sql"
  [ -f "$role_sql" ] && [ -f "$grants_sql" ] || {
    echo "не найдены 00-role.sql и 20-grants.sql" >&2
    exit 1
  }

  # Роль заводится один раз до баз: гранты внутри базы ссылаются на неё.
  pg_feed psql --dbname postgres --set ON_ERROR_STOP=1 \
    --set password="$LAB_READONLY_PASSWORD" < "$role_sql"
  echo "роль lab_reader готова"

  manifest=$(cat "$DIR/manifest.tsv")
  echo "$manifest" | while IFS="$(printf '\t')" read -r db rows _size; do
    [ -n "$db" ] || continue
    if db_exists "$db"; then
      # Существующая база не трогается. Молча заменить чужие данные — худшее,
      # что может сделать скрипт переноса на обжитом сервере.
      echo "пропуск: база «$db» уже есть; удалите её вручную, если нужна замена" >&2
      continue
    fi

    pg_run createdb "$db"
    if [ -n "$PG_CONTAINER" ]; then
      docker exec -i "$PG_CONTAINER" pg_restore --username "$PG_USER" \
        --dbname "$db" --no-owner --no-privileges --exit-on-error < "$DIR/$db.dump"
    else
      pg_restore --username "$PG_USER" --dbname "$db" \
        --no-owner --no-privileges --exit-on-error < "$DIR/$db.dump"
    fi
    pg_feed psql --dbname "$db" --set ON_ERROR_STOP=1 --set db="$db" < "$grants_sql" > /dev/null

    got=$(row_count "$db")
    if [ "$got" = "$rows" ]; then
      echo "поднято: $db — $got строк"
    else
      echo "РАСХОЖДЕНИЕ: $db — ожидалось $rows строк, получено $got" >&2
      exit 1
    fi
  done || exit 1

  echo
  echo "готово. Проверьте доступ роли: $0 verify $DIR"
}

# --- Сверка ---------------------------------------------------------------

do_verify() {
  [ -f "$DIR/manifest.tsv" ] || { echo "нет описи $DIR/manifest.tsv" >&2; exit 1; }
  bad=0

  manifest=$(cat "$DIR/manifest.tsv")
  echo "$manifest" | while IFS="$(printf '\t')" read -r db rows _size; do
    [ -n "$db" ] || continue
    if ! db_exists "$db"; then
      echo "НЕТ БАЗЫ: $db" >&2
      bad=1
      continue
    fi
    got=$(row_count "$db")
    [ "$got" = "$rows" ] || { echo "СТРОКИ: $db — ждали $rows, есть $got" >&2; bad=1; continue; }

    # Права проверяются не по грантам в каталоге, а поведением: читать можно,
    # писать нельзя даже при выключенном вручную read-only. Именно это
    # свойство и защищает учебные базы, всё остальное — первая линия.
    write=$(pg_run psql --dbname "$db" --username lab_reader --tuples-only --no-align \
      --command "SET default_transaction_read_only = off" \
      --command "CREATE TABLE lab_probe(x int)" 2>&1 || true)
    case "$write" in
      *"permission denied"*) echo "проверено: $db — $got строк, запись закрыта" ;;
      *) echo "ОПАСНО: $db — запись ролью чтения не отвергнута: $write" >&2; exit 1 ;;
    esac
  done || bad=1

  [ "$bad" = 0 ] || exit 1
  echo
  echo "все наборы на месте"
}

case "${1:-}" in
  dump)    do_dump ;;
  restore) do_restore ;;
  verify)  do_verify ;;
  *)
    echo "использование: $0 {dump|restore|verify} [каталог]" >&2
    exit 1
    ;;
esac
