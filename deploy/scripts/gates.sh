#!/usr/bin/env bash
# Приёмка проекта: то, что обязано пройти до коммита и до выкатки.
#
# Критерии заданы в CLAUDE.md и здесь не смягчаются: python-doctor — строго
# 100/100, mypy в strict — ноль ошибок, pytest — все тесты зелёные,
# react-doctor — строго 100/100. Скрипт существует, чтобы у слов «прогнать
# приёмку» был один смысл во всех сессиях: прежде каждый агент собирал набор
# команд по памяти, и «у меня всё прошло» означало разные наборы проверок.
#
#   deploy/scripts/gates.sh            # всё
#   deploy/scripts/gates.sh backend    # только бэкенд
#   deploy/scripts/gates.sh frontend   # только фронтенд
#   deploy/scripts/gates.sh content    # только заголовки материалов
#
# Гейт материалов идёт без базы: он читает файлы и проверяет заголовки, тексты
# и адреса языковых версий. Поэтому его можно и нужно гонять до выкатки — в
# отличие от самой публикации, которой нужен работающий стек.
set -euo pipefail

cd "$(dirname "$0")/../.."

# Только печать, без `deploy/scripts/lib.sh`, и это принципиально: `lib.sh`
# при подключении экспортирует весь `.env`. Приёмке настройки прода не нужны,
# а тестам они прямо вредны — проверки «SMTP не настроен», «капча выключена»
# и «токен бота не задан» видели настроенное окружение и падали пятнадцатью
# ошибками на исправном коде.
source deploy/scripts/output.sh

CONTENT_DIR="${CONTENT_DIR:-content/posts}"
REQUIRED_SCORE=100

# Одно значение из `.env`, а не файл целиком: грузить его сюда нельзя (см.
# выше), а сборке фронтенда адрес сайта нужен.
from_env() { sed -n "s/^${1}=//p" .env 2>/dev/null | head -1; }

SITE="${SITE_URL:-$(from_env SITE_URL)}"
SITE="${SITE:-https://shakhbanov.org}"

# Куда сборка ходит за данными для пререндера. Внутри сети Compose это
# `http://api:8000`, но приёмка идёт с хоста, где такого имени нет, а порт
# API наружу не опубликован: без явного адреса сборка падает на первой же
# статической странице с ECONNREFUSED на 127.0.0.1:8000.
API_URL="${API_INTERNAL_URL:-$SITE}"

# Предел длины файла: бэкенд — 300 строк кода, фронтенд — 200. Файлы,
# длинные с момента введения правила, перечислены в базе и могут только
# укорачиваться (см. `line_limits.py`).
line_limits() {
  python3 deploy/scripts/line_limits.py check "$1"
}

backend_gates() {
  say "Бэкенд: зависимости"
  # Оба набора сразу. Учебное ядро (`lab`) нужно тестам песочницы, torch из
  # `ml` — проверке типов: без него mypy не находит ни одного модуля
  # рекомендательной модели и падает двенадцатью ошибками на нетронутом коде.
  # Синхронизация одним набором вдобавок удаляет пакеты второго, поэтому
  # чередовать их нельзя — каждый прогон переустанавливал бы полтора гигабайта.
  (cd backend && uv sync --frozen --extra lab --extra ml >/dev/null)
  say "Бэкенд: длина файлов (до 300 строк кода)"
  line_limits backend
  say "Бэкенд: python-doctor (требуется ${REQUIRED_SCORE}/100)"
  (cd backend && uv run python-doctor --min-score "$REQUIRED_SCORE")
  say "Бэкенд: mypy (strict)"
  (cd backend && uv run mypy src)
  say "Бэкенд: pytest"
  # Тесты поднимают настоящие PostgreSQL и Redis через testcontainers: схема,
  # миграции и запросы проверяются на той же базе, что стоит в проде.
  (cd backend && uv run pytest -q)
}

content_gates() {
  say "Материалы: заголовки, тексты и адреса"
  # Проверка идёт кодом публикации, а не отдельным линтером: иначе завелись бы
  # две разные правды о том, каким должен быть заголовок статьи.
  (cd backend && uv run python -m app.features.posts.publish_md --check --all "../${CONTENT_DIR}")
}

frontend_gates() {
  say "Фронтенд: зависимости"
  (cd frontend && npm ci --no-audit --no-fund >/dev/null)
  say "Фронтенд: длина файлов (до 200 строк кода)"
  line_limits frontend
  say "Фронтенд: типы"
  (cd frontend && npm run typecheck)
  say "Фронтенд: линт"
  (cd frontend && npm run lint)
  say "Фронтенд: тесты"
  (cd frontend && npm test)
  say "Фронтенд: react-doctor (требуется ${REQUIRED_SCORE}/100)"
  local score
  score="$(cd frontend && npx react-doctor --yes --score)"
  if [ "$score" != "$REQUIRED_SCORE" ]; then
    (cd frontend && npx react-doctor --yes --verbose) || true
    die "react-doctor: ${score}/100"
  fi
  say "  react-doctor: ${score}/100"
  # Сборка настоящая, с пререндером: главная и лента объявлены статическими
  # (`export const revalidate = 300`), и собрать их, не сходив за данными,
  # нельзя. Образ делает ровно это же, только через внутреннюю сеть.
  say "Фронтенд: сборка (данные из ${API_URL})"
  (cd frontend && NEXT_PUBLIC_SITE_URL="$SITE" API_INTERNAL_URL="$API_URL" npm run build)
  # Размер бандла не ломает ни один тест: страница просто становится
  # медленнее. Меряется он по собранному выходу, поэтому стоит сразу за сборкой.
  say "Фронтенд: бюджет размера"
  (cd frontend && npm run budget)
  # Виджеты статьи подключены через dynamic import и в манифест маршрута не
  # попадают: их вес зависит от статьи, а не от страницы. Его меряет браузер
  # на самой тяжёлой статье блога — на той же собранной сборке.
  say "Фронтенд: вес страницы в браузере"
  (cd frontend && NEXT_PUBLIC_SITE_URL="$SITE" API_INTERNAL_URL="$API_URL" npm run weight)
}

# Метка «эта ревизия прошла приёмку целиком». По ней `release.sh` не гоняет
# приёмку второй раз: двадцать минут тех же тестов на том же коде ничего не
# проверяют. Метка ставится только на чистом дереве — иначе проверено было
# не то, что лежит в HEAD, и метка обещала бы чужое.
GATES_STAMP=".gates-passed"
stamp_revision() {
  if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    warn "Дерево грязное — метку приёмки не ставлю: проверено не то, что в HEAD"
    return 0
  fi
  git rev-parse HEAD > "$GATES_STAMP"
}

case "${1:-all}" in
  backend) backend_gates ;;
  frontend) frontend_gates ;;
  content) content_gates ;;
  all)
    backend_gates
    content_gates
    frontend_gates
    stamp_revision
    ;;
  *) die "Неизвестный набор: ${1}. Есть backend, frontend, content, all" ;;
esac

say "Приёмка пройдена"
