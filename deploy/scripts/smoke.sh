#!/usr/bin/env bash
# Дымовые проверки после развёртывания.
#
# Не заменяют тесты: они отвечают на один вопрос — работает ли то, что
# развернули, прямо сейчас и по сети. Ровно этого класса проверки не хватало,
# когда сломанный выпуск обнаруживал читатель.
set -uo pipefail

# Адрес берётся из настроек сайта: развёрнутый стек стоит за TLS, и прокси
# отвечает на http постоянным переходом на https. Прежний жёсткий
# `http://localhost` давал 308 на каждую проверку — скрипт сообщал о полном
# провале работоспособного стека.
BASE="${SMOKE_BASE:-${SITE_URL:-http://localhost}}"
FAILED=0

# Переход http→https — это не отказ, поэтому curl ему следует. Проверяется код
# в конце пути, а не на первом шаге. Цепочки переходов ловит отдельный набор
# сквозных сценариев, здесь вопрос один: работает ли развёрнутое.
CURL=(curl --silent --location --max-time 15)

check() {
  local name="$1" expected="$2" url="$3"
  local code
  code="$("${CURL[@]}" -o /dev/null -w '%{http_code}' "$url" || echo 000)"
  if [ "$code" = "$expected" ]; then
    printf '  \033[1;32m✓\033[0m %-42s %s\n' "$name" "$code"
  else
    printf '  \033[1;31m✗\033[0m %-42s ожидали %s, получили %s\n' "$name" "$expected" "$code"
    FAILED=1
  fi
}

header_present() {
  local name="$1" needle="$2" url="$3"
  # -D пишет заголовки всех шагов; при переходе нас интересует последний, но
  # искомого заголовка в промежуточном 308 всё равно нет.
  if "${CURL[@]}" -D - -o /dev/null "$url" | grep -qi -- "$needle"; then
    printf '  \033[1;32m✓\033[0m %-42s есть «%s»\n' "$name" "$needle"
  else
    printf '  \033[1;31m✗\033[0m %-42s нет «%s»\n' "$name" "$needle"
    FAILED=1
  fi
}

echo "Дымовые проверки: $BASE"
check "живость"                200 "$BASE/health"
check "главная"                200 "$BASE/"
check "лента"                  200 "$BASE/blog"
check "карта сайта"            200 "$BASE/sitemap.xml"
check "фид"                    200 "$BASE/rss.xml"
check "robots"                 200 "$BASE/robots.txt"
check "список материалов"      200 "$BASE/api/v1/posts/?limit=1"
check "разделы"                200 "$BASE/api/v1/taxonomy/categories"
check "документация закрыта"   404 "$BASE/docs"
check "схема закрыта"          404 "$BASE/openapi.json"
check "метрики не наружу"      404 "$BASE/metrics"
check "прямой /admin закрыт"   404 "$BASE/admin"
check "несуществующий адрес"   404 "$BASE/nothing-here-at-all"

# Диалоги агента: главная находка аудита. Запрос без единой cookie обязан
# получить пустой список, а не чужие переписки.
if [ "$("${CURL[@]}" "$BASE/api/v1/leo/threads")" = "[]" ]; then
  printf '  \033[1;32m✓\033[0m %-42s пусто\n' "диалоги без личности"
else
  printf '  \033[1;31m✗\033[0m %-42s ОТДАЛ ЧУЖИЕ ДИАЛОГИ\n' "диалоги без личности"
  FAILED=1
fi

# Ответ агента. Список диалогов выше его не проверяет: он жив и при сломанном
# графе — ровно так семь часов и простоял выпуск, в котором LangGraph
# отказывался собирать граф. Дымовые проверки тогда отчитались об успехе, а Leo
# на каждый вопрос отвечал пятисоткой. Единственное доказательство того, что
# агент работает, — его собственный ответ.
#
# **Личность на каждую выкатку своя, и это исправление, а не небрежность.**
# Постоянная cookie упиралась в дневной предел вопросов: пятнадцать на
# посетителя. В день, когда выкатывались чаще пятнадцати раз, агент отвечал
# «дневной лимит вопросов исчерпан» — то есть работал безупречно, — а проверка
# читала это как «не ответил» и откатывала исправный выпуск. Предел писан для
# читателя; заводить ему исключение по волшебной cookie значило бы проделать в
# нём дыру, а мерить им выкатку — останавливать её тем чаще, чем чаще чинишь.
#
# Ценой остаётся короткий диалог на каждую выкатку. Выкаток немного, диалог из
# одной реплики, и это дешевле ложного отката.
#
# Пустой `message_id` — не ответ, а отказ: так поток сообщает, что модель
# недоступна, и `done` в нём есть точно так же. Поэтому сверяется именно
# идентификатор сохранённой реплики.
leo_replied() {
  curl --silent --location --max-time 90 \
    -X POST "$BASE/api/v1/leo/stream" \
    -H 'Content-Type: application/json' \
    -H "Cookie: shk_aid=deploy-smoke-$(date +%Y%m%d-%H%M%S)-$$" \
    -d '{"question":"Ответь одним словом: работаешь?"}' 2>/dev/null |
    grep -qE '"message_id": "[0-9a-f-]{36}"'
}

if leo_replied; then
  printf '  \033[1;32m✓\033[0m %-42s ответил\n' "агент отвечает"
else
  printf '  \033[1;31m✗\033[0m %-42s НЕ ОТВЕТИЛ\n' "агент отвечает"
  FAILED=1
fi

# Кабинет под настоящей сессией.
#
# Проверки выше открывают его гостем — и гостя редиректит на форму входа
# раньше, чем страница успевает что-либо отрисовать. Ровно поэтому выпуск, в
# котором кабинет отвечал пятисоткой каждому вошедшему, прошёл дымовые
# проверки целиком: снаружи он выглядел исправным.
#
# Токен выпускается тем же кодом, что и при входе, живёт четверть часа и
# никаких строк в базе не создаёт: access-токен на сервере не хранится.
# Передаётся файлом, а не аргументом, чтобы не светить его в списке процессов.
cabinet_renders() {
  local token jar page code
  token="$(docker compose exec -T api python - <<'PYCODE' 2>/dev/null | tail -1
import asyncio
import app.models  # реестр моделей: без него связи ORM не разрешаются
from sqlalchemy import select
from app.core.db import session_factory
from app.core.security import TOKEN_VERSION_CLAIM, TokenType, create_token
from app.models import User


async def main() -> None:
    async with session_factory() as session:
        user = await session.scalar(select(User).order_by(User.created_at).limit(1))
        if user is None:
            return
        print(
            create_token(
                user.id,
                TokenType.ACCESS,
                extra_claims={"role": user.role.value, TOKEN_VERSION_CLAIM: user.token_version},
            ),
        )


asyncio.run(main())
PYCODE
)"
  # Ни одного аккаунта — проверять нечего, и это не повод объявлять провал.
  if [ -z "$token" ]; then
    printf '  \033[1;33m•\033[0m %-42s аккаунтов нет, пропускаю\n' "кабинет вошедшего"
    return 0
  fi

  jar="$(mktemp)"; page="$(mktemp)"
  chmod 600 "$jar"
  printf 'Cookie: shk_access=%s\n' "$token" > "$jar"
  code="$("${CURL[@]}" -H "@$jar" -o "$page" -w '%{http_code}' "$BASE/account" || echo 000)"
  # Двухсотка сама по себе мало что значит: важно, что каркас отрисовался, а не
  # что сервер успел отдать страницу ошибки.
  if [ "$code" = "200" ] && grep -q 'href="/legal/privacy"' "$page"; then
    printf '  \033[1;32m✓\033[0m %-42s отрисован\n' "кабинет вошедшего"
  else
    printf '  \033[1;31m✗\033[0m %-42s код %s, каркас не найден\n' "кабинет вошедшего" "$code"
    FAILED=1
  fi
  rm -f "$jar" "$page"
}

cabinet_renders

header_present "HSTS"                    "strict-transport-security" "$BASE/"
header_present "nosniff"                 "x-content-type-options"    "$BASE/"
header_present "политика содержимого"    "content-security-policy:"  "$BASE/"
header_present "изоляция окна"           "cross-origin-opener-policy" "$BASE/"
header_present "идентификатор запроса"   "x-request-id"              "$BASE/api/v1/posts/?limit=1"

if [ "$FAILED" -eq 0 ]; then
  printf '\033[1;32m✓ Дымовые проверки пройдены\033[0m\n'
else
  printf '\033[1;31m✗ Дымовые проверки провалены\033[0m\n'
fi
exit "$FAILED"
