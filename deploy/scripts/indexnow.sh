#!/usr/bin/env bash
# Гонец: уведомления IndexNow — посмотреть, спланировать, отправить.
#
#   deploy/scripts/indexnow.sh status                   # ограничения, очередь, журнал
#   deploy/scripts/indexnow.sh plan [--legacy]          # что ушло бы сейчас; ничего не шлёт
#   deploy/scripts/indexnow.sh sync                     # обычная сверка, порог в силе
#   deploy/scripts/indexnow.sh sync --bulk [--legacy]   # массовая отправка — только руками
#   deploy/scripts/indexnow.sh seed                     # завести журнал без отправки
#   deploy/scripts/indexnow.sh forget URL --reason "…"  # снять адрес с очереди без отправки
#
# Обычно Гонец работает сам: публикация ставит сверку, расписание повторяет
# её раз в пятнадцать минут. Отсюда — то, что автоматике запрещено: первый
# прогон на пустом журнале, пакетная отправка дня переезда (T-52) и снятие
# застрявшего адреса с объяснением. Порядок дня переезда — docs/guides/indexnow.md.
#
# Команда не обходит ни одного ограничения T-50: без ALLOW_INDEXING=true,
# без ключа и не на боевом хосте она откажется так же, как задача расписания.
set -euo pipefail

cd "$(dirname "$0")/../.."
source deploy/scripts/lib.sh

MODULE="app.features.seo.indexnow.cli"

[ $# -gt 0 ] || die "Укажите команду: status | plan | sync | seed | forget"

case "$1" in
  status | plan | sync | seed | forget)
    # Файлы и история не нужны: всё, с чем работает Гонец, — база, Redis,
    # свой сайт и узел IndexNow.
    docker compose run --rm --no-deps api python -m "$MODULE" "$@"
    ;;
  *)
    die "Неизвестная команда: $1"
    ;;
esac
