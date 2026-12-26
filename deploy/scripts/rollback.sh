#!/usr/bin/env bash
# Откат кода на прежний выпуск.
#
#   deploy/scripts/rollback.sh            # на выпуск, работавший до текущего
#   deploy/scripts/rollback.sh 5581af8    # на названный, если его образы целы
#
# Переключает образы `api`, `web`, `worker` на тег выпуска и поднимает
# сервисы заново — без сборки, за секунды. Выкатка хранит образы двух
# последних выпусков, поэтому откатиться можно на предыдущий; более старый —
# только если его образы ещё на диске.
#
# Схему базы откат не трогает: миграции вперёд не откатываются кодом. Если
# новый выпуск успел записать данные, которых старый код не понимает, база
# восстанавливается в панели управляемой базы на точку до выкатки
# (docs/guides/runbook.md, раздел 4).
#
# Тот же скрипт вызывает `deploy.sh`, когда не прошли дымовые проверки: откат
# описан один раз.
set -euo pipefail

cd "$(dirname "$0")/../.."
source deploy/scripts/lib.sh

CURRENT="$(cat .deploy-release 2>/dev/null || true)"
TARGET="${1:-$(cat .deploy-previous 2>/dev/null || true)}"

[ -n "$TARGET" ] || die "Не на что откатываться: прежний выпуск не записан. Укажите его: rollback.sh <ревизия>"
release_images_present "$TARGET" \
  || die "Образов выпуска ${TARGET} на диске нет — откатиться на него нельзя. Снаружи работает ${CURRENT:-?}"

say "Откатываюсь на ${TARGET}"
for service in "${ROLLBACK_IMAGES[@]}"; do
  docker tag "shakhbanov-${service}:${TARGET}" "shakhbanov-${service}:latest"
done
docker compose up -d "${SERVICES[@]}"

# Откат отката — это выкатка вперёд: работавший выпуск становится прежним.
if [ -n "$CURRENT" ] && [ "$CURRENT" != "$TARGET" ]; then
  echo "$CURRENT" > .deploy-previous
fi
echo "$TARGET" > .deploy-release

say "Снаружи работает ${TARGET}. Схема базы не откатывалась — при необходимости: восстановление в панели базы"
