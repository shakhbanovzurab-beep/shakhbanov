"""Фоновые задачи новостной машины.

Семь задач, и каждая — шаг конвейера: опрос лент, поисковый радар, чтение
страниц, сборка событий, оценка, письмо, слежение за выпущенным. Плюс
ежедневный отчёт человеку.

Выпуска среди них нет намеренно: ему нужны файлы и история git, которых у
воркера нет и быть не должно. Он вызывается с хоста отдельной командой —
подробности ниже, рядом с местом, где он стоял бы.

**Все они молчат, пока машина выключена.** Расписание попадает в прод вместе
с кодом, и без выключателя первый же выкат запустил бы автономную публикацию —
без того, чтобы человек когда-либо сказал «пуск». Проверка стоит в каждой
задаче, а не в одной: задача, забывшая спросить, работала бы в одиночку и
обнаружилась бы по счёту.
"""

from collections.abc import Callable, Coroutine
from functools import wraps
from typing import Any, Final

from app.core.config import settings
from app.core.db import session_factory
from app.core.jobs import tracked
from app.core.logging import get_logger
from app.core.tasks import broker
from app.features.news import alarm
from app.features.news.cluster import Clusterer
from app.features.news.ingest import Ingestor
from app.features.news.judge import Judge
from app.features.news.locking import only_one
from app.features.news.monitor import Monitor
from app.features.news.newsroom import Newsroom
from app.features.news.radar import Radar
from app.features.news.report import send as send_report
from app.features.news.service import Discovery

log = get_logger(__name__)

#: Что возвращает задача конвейера: разбор своего прогона.
type Step = Callable[[], Coroutine[Any, Any, dict[str, object]]]

#: Цепочка конвейера: каждые пять минут, со сдвигом в минуту на шаг.
#:
#: Решение владельца 12 октября — получать новости первыми. Прежде шаги шли
#: раз в полчаса вразбивку, и от находки до черновика проходило больше часа:
#: событие ждало чтения, потом сборки, потом оценки. Теперь находка проходит
#: опрос, чтение, сборку, оценку и письмо за пять минут, а выпуск с хоста
#: (`deploy/scripts/news-cron.sh`) подхватывает готовое следующим ходом.
#:
#: Денег это почти не добавляет: модель зовётся только для нового — векторы
#: для новых находок, триаж для событий, которым пора (`judge.RECHECK`),
#: письмо для решённых, — а замок не даёт шагу встретиться со своей копией.
CHAIN: Final[dict[str, str]] = {
    "discover": "*/5 * * * *",
    "ingest": "1-59/5 * * * *",
    "cluster": "2-59/5 * * * *",
    "judge": "3-59/5 * * * *",
    "write": "4-59/5 * * * *",
}


def only_when_enabled(call: Step) -> Step:
    """Не даёт задаче работать, пока машина выключена, и не даёт ей двоиться.

    Две обязанности в одной обёртке намеренно: обе — про то, работать ли
    вообще, и обе нужны каждой задаче без исключения. Условие, написанное семь
    раз, однажды окажется написанным шесть — и одна задача будет ходить по
    чужим сайтам и тратить деньги в одиночку.

    Замок нужен потому, что длительность прогона ничем не гарантирована:
    чтение сотни страниц с паузами занимает минуты, письмо тоже, а при
    медленном провайдере и дольше. Прогон, не успевший закончиться к
    следующему сроку, встретился бы с собственной второй копией — и для
    выпуска это второй коммит об одном событии.
    """

    @wraps(call)
    async def guarded() -> dict[str, object]:
        if not settings.news_enabled:
            return {"skipped": "машина выключена"}
        async with only_one(call.__name__) as mine:
            if not mine:
                return {"skipped": "прогон уже идёт"}
            # Сторож серии падений (`alarm.py`): автономная машина не вправе
            # стоять молча, как в ночь на 13 октября.
            try:
                result = await call()
            except Exception as exc:
                await alarm.failed(call.__name__, exc)
                raise
            await alarm.recovered(call.__name__)
            return result

    return guarded


@broker.task(task_name="news.discover", schedule=[{"cron": CHAIN["discover"]}])
@tracked("news.discover")
@only_when_enabled
async def discover() -> dict[str, object]:
    """Опрашивает ленты, которым пора.

    Раз в пять минут, а не по интервалу каждой ленты: расписание задаёт темп
    проверки, а кого именно опрашивать, решает сама лента своим интервалом.
    Задача при этом остаётся одна, и это важнее точности до минуты — двести
    расписаний в планировщике пришлось бы синхронизировать с реестром.
    """
    async with session_factory() as session:
        report = await Discovery(session).run()
    return report.as_dict()


@broker.task(task_name="news.radar", schedule=[{"cron": "52 */2 * * *"}])
@tracked("news.radar")
@only_when_enabled
async def radar() -> dict[str, object]:
    """Спрашивает поисковую модель о событиях, которых нет в лентах.

    Раз в два часа: прогон стоит около пяти центов, и двенадцать прогонов в
    сутки укладываются в доллар с запасом, который держит сам радар. Находки
    радара приходят без текста, и чтение подхватывает их ближайшим своим
    прогоном — через четыре минуты.
    """
    async with session_factory() as session:
        report = await Radar(session).run()
    return report.as_dict()


@broker.task(task_name="news.ingest", schedule=[{"cron": CHAIN["ingest"]}])
@tracked("news.ingest")
@only_when_enabled
async def ingest() -> dict[str, object]:
    """Дочитывает кандидатов, у которых нет текста.

    Читаются только те, кому чтение что-то добавит: у ленты лид уже есть, а
    тревожить чужой сервер ради присланного незачем. Отдельной задачей — по
    той же причине, что и сборка: чтение чужих страниц самая медленная часть
    этапа, и её сбой не должен останавливать сбор.
    """
    async with session_factory() as session:
        report = await Ingestor(session).run()
    return report.as_dict()


@broker.task(task_name="news.cluster", schedule=[{"cron": CHAIN["cluster"]}])
@tracked("news.cluster")
@only_when_enabled
async def cluster() -> dict[str, object]:
    """Складывает найденное в события.

    Отдельной задачей от обнаружения, а не следом за ним: опрос лент обязан
    быть быстрым и бесплатным, а здесь считаются векторы — это единственная
    трата этапа наблюдения. Разделение заодно означает, что сбой провайдера
    эмбеддингов не останавливает сбор: кандидаты копятся и разберутся, когда
    провайдер вернётся.
    """
    async with session_factory() as session:
        report = await Clusterer(session).run()
    return report.as_dict()


@broker.task(task_name="news.judge", schedule=[{"cron": CHAIN["judge"]}])
@tracked("news.judge")
@only_when_enabled
async def judge() -> dict[str, object]:
    """Оценивает события и записывает решения.

    Единственная задача конвейера, которая тратит деньги, — и тратит их
    немного: до модели доходит то, что прошло отбор по числам, а сам разбор
    стоит три сотых цента. Публикации по-прежнему нет: решение «опубликовали
    бы» записывается в журнал, и смысл этапа в том, чтобы человек неделю
    смотрел на эти записи.

    Через минуту после сборки. Ждать, пока событие «сложится», здесь незачем:
    ожидание подтверждений — это окно в самой оценке (`scoring.window`), и
    событие, которому не хватило голосов, остаётся в наблюдении и
    пересматривается, когда они появятся.
    """
    async with session_factory() as session:
        report = await Judge(session).run()
    return report.as_dict()


@broker.task(task_name="news.write", schedule=[{"cron": CHAIN["write"]}])
@tracked("news.write")
@only_when_enabled
async def write() -> dict[str, object]:
    """Пишет статьи по событиям, которые решено писать.

    Единственное место, где вызывается дорогая модель, — и вызывается она
    считанные разы в сутки. До этой задачи доходят события, прошедшие отбор
    по числам, окно подтверждения и редакционные правила; из тысячи найденных
    ссылок сюда добирается пара.

    Публикации по-прежнему нет: файлы ложатся в каталог черновиков, откуда
    публикация их не берёт.
    """
    async with session_factory() as session:
        report = await Newsroom(session).run()
    return report.as_dict()


# Выпуска среди задач нет, и это не пропуск.
#
# Машина публикует тем же путём, что и человек: файл в `content/posts/`,
# коммит в историю, та же команда публикации. Путь человека —
# `deploy/scripts/publish.sh`: одноразовый контейнер с примонтированным
# каталогом материалов, запущенный с хоста. У воркера ничего этого нет: образ
# собран из одного `backend/`, `/app` намеренно неизменяем, git в него не
# входит, а истории репозитория процесс не владелец.
#
# Дать воркеру репозиторий на запись было бы не исправлением, а расширением
# прав: долгоживущий процесс, ход которого задают ответы моделей, получил бы
# возможность переписать любой файл дерева и любую запись истории. Выпуск
# поэтому остаётся отдельной командой — `deploy/scripts/news.sh publish`, —
# с теми же правами и тем же способом, что и выпуск статьи человеком.
#
# Расписание этой команды живёт на хосте, рядом с остальными хостовыми
# операциями, а не здесь: планировщику внутри сети до репозитория не достать.


@broker.task(task_name="news.monitor", schedule=[{"cron": "50 * * * *"}])
@tracked("news.monitor")
@only_when_enabled
async def monitor() -> dict[str, object]:
    """Следит за выпущенным трое суток.

    История не кончается публикацией: событие уточняется и опровергается.
    Опровергнутая статья не удаляется — она получает блок опровержения, а
    человек получает сообщение. Тихое удаление хуже самой ошибки: оно лишает
    читателя возможности узнать, что его ввели в заблуждение.
    """
    async with session_factory() as session:
        report = await Monitor(session).run()
    return report.as_dict()


@broker.task(task_name="news.report", schedule=[{"cron": "0 7 * * *"}])
@tracked("news.report")
@only_when_enabled
async def daily() -> dict[str, object]:
    """Ежедневный отчёт человеку.

    Отправляется всегда, включая пустые сутки: автономная система, о которой
    ничего не слышно, выглядит работающей ровно до того дня, когда выяснится,
    что она стоит неделю. Молчание должно быть объяснённым.
    """
    async with session_factory() as session:
        daily_report = await send_report(session)
    return {
        "published": daily_report.published,
        "candidates": daily_report.candidates,
        "spent_usd": daily_report.spent.spent_usd,
        "stalled": daily_report.stalled,
    }
