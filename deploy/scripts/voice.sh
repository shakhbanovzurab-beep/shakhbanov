#!/usr/bin/env bash
# Озвучка материалов блога.
#
# Отдельная команда, а не часть публикации, и это не забывчивость. Публикация
# случается на каждую правку опечатки и обязана быть быстрой и бесплатной;
# синтез стоит минут и денег. Поэтому публикация только гасит кнопку «Слушать»
# у материала, текст которого изменился, а пересобрать запись решает человек.
#
# Пересборка при этом дешевле, чем кажется: отпечаток считается по каждой
# фразе, и переозвучивается ровно то, что автор переписал. Остальное
# вырезается из прошлого файла байтовыми срезами.
#
#   deploy/scripts/voice.sh content/posts/lebon-psihologiya-narodov-i-mass.md
#   deploy/scripts/voice.sh --all
#   deploy/scripts/voice.sh --check --all          # только состояние дорожек
#   deploy/scripts/voice.sh --force --locale ru content/posts/rfm-analiz.md
#
# Работа идёт внутри контейнера `api` — тем же кодом, что обслуживает сайт, с
# той же разметкой предложений, тем же хранилищем и тем же сбросом кэша
# страницы. Снаружи запустить это нечем: ни базы, ни хранилища с хоста не
# видно.
set -euo pipefail

cd "$(dirname "$0")/../.."
source deploy/scripts/lib.sh

CONTENT_DIR="${CONTENT_DIR:-content/posts}"
MODULE="app.features.audio.voice"

[ -d "$CONTENT_DIR" ] || die "Каталога материалов нет: ${CONTENT_DIR}"

flags=()
targets=()
expect_value=0
for arg in "$@"; do
  if [ "$expect_value" = "1" ]; then
    flags+=("$arg")
    expect_value=0
    continue
  fi
  case "$arg" in
    --check | --all | --force)
      flags+=("$arg")
      ;;
    --locale)
      flags+=("$arg")
      expect_value=1
      ;;
    --locale=*)
      flags+=("$arg")
      ;;
    -*)
      die "Неизвестный флаг: ${arg}"
      ;;
    *)
      # Путь переводится в тот, по которому файл виден контейнеру: снаружи это
      # `content/posts/имя.md`, внутри — `/content/имя.md`.
      [ -f "$arg" ] || die "Файла нет: ${arg}"
      inside="$(realpath --relative-base="$(realpath "$CONTENT_DIR")" "$(realpath "$arg")")"
      case "$inside" in
        /*) die "Материал лежит вне ${CONTENT_DIR}: ${arg}" ;;
      esac
      targets+=("/content/${inside}")
      ;;
  esac
done

[ "$expect_value" = "0" ] || die "После --locale нужен язык: ru или en"

if [ ${#flags[@]} -eq 0 ] && [ ${#targets[@]} -eq 0 ]; then
  die "Укажите файлы материалов или --all"
fi

# `--all` без файлов — весь каталог, названный явно: внутри контейнера рабочий
# каталог свой, и путь по умолчанию там не существует.
for flag in "${flags[@]}"; do
  if [ "$flag" = "--all" ] && [ ${#targets[@]} -eq 0 ]; then
    targets+=("/content")
  fi
done

say "Озвучиваю материалы (${#targets[@]})"
docker compose run --rm --no-deps \
  --volume "$(realpath "$CONTENT_DIR"):/content:ro" \
  api python -m "$MODULE" "${flags[@]}" "${targets[@]}"
