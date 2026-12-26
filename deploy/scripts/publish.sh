#!/usr/bin/env bash
# Публикация материалов блога в работающий стек.
#
# Единственный способ довести статью до сайта. Раньше файл существовал в
# репозитории, а на сайт попадал руками через админку: форма заполнялась по
# десять полей на языковую версию, каждая сессия заполняла их чуть иначе, и
# расхождение файла с сайтом обнаруживалось через неделю.
#
# Работа делается внутри контейнера `api` — тем же кодом, что обслуживает
# админку, с теми же проверками прав, тем же выводом HTML и той же рассылкой
# факта публикации в IndexNow, кэш фронтенда и поисковый индекс. Снаружи
# запустить это нечем: ни базы, ни очереди с хоста не видно.
#
#   deploy/scripts/publish.sh content/posts/rfm-analiz.md
#   deploy/scripts/publish.sh --all
#   deploy/scripts/publish.sh --check --all     # ничего не записывая
#
# Английская версия приезжает вместе с русской: названный файл тянет за собой
# соседний, и указывать оба не нужно.
set -euo pipefail

cd "$(dirname "$0")/../.."
source deploy/scripts/lib.sh

# Каталог материалов. Он же монтируется в контейнер: образ собран из кода, а
# статьи живут в репозитории и в образ не попадают.
CONTENT_DIR="${CONTENT_DIR:-content/posts}"
MODULE="app.features.posts.publish_md"

[ -d "$CONTENT_DIR" ] || die "Каталога материалов нет: ${CONTENT_DIR}"

flags=()
targets=()
for arg in "$@"; do
  case "$arg" in
    --check | --all)
      flags+=("$arg")
      ;;
    -*)
      die "Неизвестный флаг: ${arg}"
      ;;
    *)
      # Путь переводится в тот, по которому файл виден контейнеру. Снаружи
      # это `content/posts/имя.md`, внутри — `/content/имя.md`; передать
      # хостовый путь значило бы получить «файла нет» после запуска образа.
      [ -f "$arg" ] || die "Файла нет: ${arg}"
      inside="$(realpath --relative-base="$(realpath "$CONTENT_DIR")" "$(realpath "$arg")")"
      case "$inside" in
        /*) die "Материал лежит вне ${CONTENT_DIR}: ${arg}" ;;
      esac
      targets+=("/content/${inside}")
      ;;
  esac
done

if [ ${#flags[@]} -eq 0 ] && [ ${#targets[@]} -eq 0 ]; then
  die "Укажите файлы материалов или --all"
fi

# `--all` без файлов — это весь каталог, и каталог называется явно: внутри
# контейнера рабочий каталог свой, и путь по умолчанию там не существует.
for flag in "${flags[@]}"; do
  if [ "$flag" = "--all" ] && [ ${#targets[@]} -eq 0 ]; then
    targets+=("/content")
  fi
done

say "Публикую материалы (${#targets[@]})"
docker compose run --rm --no-deps \
  --volume "$(realpath "$CONTENT_DIR"):/content:ro" \
  api python -m "$MODULE" "${flags[@]}" "${targets[@]}"
