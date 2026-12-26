"""Час читателя: когда по его часам наступает время дайджеста.

Время отправки — местное для читателя, а не серверное: «утро вторника» у
московского и калифорнийского читателя — разные моменты. У настройки есть
день, час и часовой пояс, а планировщик спрашивает не «совпал ли час
сейчас», а «когда был последний назначенный момент и не прошёл ли он
слишком давно». Разница в трёх случаях, где совпадение часа молча теряло
неделю:

- переход на летнее время: часа 02:00 в ночь перевода не существует, и
  совпасть с ним нельзя — а назначенный момент существует всегда, `zoneinfo`
  переносит его на первый настоящий час после скачка;
- пояса со сдвигом в полчаса и три четверти (Индия, Непал): их «девять
  утра» никогда не совпадает с запуском в начале часа UTC;
- пропущенный запуск: перезапуск воркера в назначенный час больше не стоит
  читателю письма — догоняющее окно подбирает его следующим проходом.
"""

from datetime import UTC, datetime, time, timedelta
from typing import Final
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Насколько поздно письмо ещё уместно догнать. Утреннее письмо, пришедшее
# днём, лучше пропущенного; пришедшее ночью — хуже. Шесть часов покрывают
# перезапуск воркера и выкатку и не уводят утро в ночь.
CATCH_UP: Final = timedelta(hours=6)
# Насколько раньше прошлого письма новое не уходит. Неделя по ISO делит
# выпуски, но смена дня в настройках с воскресенья на понедельник дала бы два
# письма за два дня: шесть суток, а не семь, — чтобы ровно неделя не отсекала
# письмо, чей час сдвинулся на час переводом часов.
MIN_INTERVAL: Final = timedelta(days=6)

_UTC_ZONE: Final = ZoneInfo("UTC")


def zone_of(name: str) -> ZoneInfo:
    """Пояс читателя; исчезнувший из базы IANA — UTC.

    Пояс проверяется при сохранении, но база поясов обновляется вместе с
    системой, и имя может пропасть между сохранением и отправкой. Письмо по
    UTC лучше рассылки, падающей на одном читателе.
    """
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return _UTC_ZONE


def last_slot(weekday: int, hour: int, zone: ZoneInfo, now: datetime) -> datetime:
    """Последний назначенный момент не позже `now`, в UTC.

    Понедельник — 0, как в `date.weekday()`. Момент строится как местное
    время на этой неделе читателя; ещё не наступивший — переносится на
    прошлую.
    """
    local = now.astimezone(zone)
    monday = local.date() - timedelta(days=local.weekday())
    this_week = datetime.combine(monday + timedelta(days=weekday), time(hour), tzinfo=zone)
    slot = this_week.astimezone(UTC)
    if slot <= now:
        return slot
    return (this_week - timedelta(days=7)).astimezone(UTC)


def issue_of(slot: datetime, zone: ZoneInfo) -> str:
    """Неделя выпуска по ISO в поясе читателя: «2026-W42»."""
    year, week, _ = slot.astimezone(zone).isocalendar()
    return f"{year}-W{week:02d}"


def due_slot(
    *,
    weekday: int,
    hour: int,
    timezone: str,
    last_sent: datetime | None,
    now: datetime,
) -> tuple[datetime, str] | None:
    """Назначенный момент и неделя выпуска — или `None`, если писать рано.

    Выключенный дайджест и отсутствие согласия здесь не проверяются: это
    вопрос «кому», а не «когда», и задаёт его запрос планировщика.
    """
    zone = zone_of(timezone)
    slot = last_slot(weekday, hour, zone, now)
    if now - slot >= CATCH_UP:
        return None
    if last_sent is not None and slot - last_sent < MIN_INTERVAL:
        return None
    return slot, issue_of(slot, zone)
