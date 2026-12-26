"""Машинные форматы для поисковых и AI-краулеров."""

import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.core.deps import SessionDep
from app.core.logging import get_logger
from app.core.ratelimit import WriteRateLimit
from app.features.seo.indexnow.guard import indexnow_key
from app.features.seo.indexnow.keyfile import key_file_router
from app.features.seo.redirects import all_rules
from app.features.seo.service import SeoService
from app.features.seo.sitemap_entries import SITEMAP_SECTIONS, parse_shard
from app.shared.enums import Locale

# Потолок на тело отчёта: приёмник открыт наружу без аутентификации, и
# отправить в него мегабайт «отчёта» может кто угодно.
_CSP_REPORT_LIMIT = 16_384

log = get_logger(__name__)

router = APIRouter(tags=["seo"], include_in_schema=True)

# Машинные форматы обязаны отвечать и на HEAD. Краулеры и мониторинги
# спрашивают им «изменился ли файл», не скачивая тело; FastAPI по умолчанию
# регистрирует только GET и отвечает на HEAD 405 — для robots.txt это ещё и
# регресс: пока файл отдавал прокси, HEAD работал.
_READ = ["GET", "HEAD"]

_XML_CACHE = "public, max-age=3600, stale-while-revalidate=86400"

# Раздел плюс необязательный номер шарда: `posts` и `posts-2`. Шаблон в
# маршруте стоит вместо перечисления, потому что число шардов зависит от
# объёма блога и на старте приложения неизвестно; разбор и проверку берёт на
# себя `parse_shard`, иначе адрес вида /sitemap-чтоугодно.xml отвечал бы 200.
ShardPath = Annotated[
    str,
    Path(
        pattern=r"^[a-z]+(-[1-9][0-9]{0,4})?$",
        description=f"Раздел карты сайта ({', '.join(SITEMAP_SECTIONS)}) с номером шарда: posts-2",
    ),
]


def get_service(session: SessionDep) -> SeoService:
    """Зависимость: SEO-сервис на сессии запроса."""
    return SeoService(session)


ServiceDep = Annotated[SeoService, Depends(get_service)]


def _xml(body: bytes, media_type: str = "application/xml") -> Response:
    """Ответ с XML и общим для машинных форматов кэшем."""
    return Response(content=body, media_type=media_type, headers={"Cache-Control": _XML_CACHE})


@router.api_route("/sitemap.xml", methods=_READ, summary="Индекс карт сайта")
async def sitemap_index(service: ServiceDep) -> Response:
    """Перечень карт по типам страниц — точка входа для краулера."""
    return _xml(await service.sitemap_index())


@router.api_route("/sitemap-{shard}.xml", methods=_READ, summary="Карта раздела")
async def sitemap_section(shard: ShardPath, service: ServiceDep) -> Response:
    """XML-карта одного шарда раздела с приоритетами, частотами и hreflang."""
    parsed = parse_shard(shard)
    if parsed is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Неизвестный раздел карты сайта")
    body = await service.sitemap(*parsed)
    if body is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Шарда с таким номером нет")
    return _xml(body)


@router.api_route("/rss.xml", methods=_READ, summary="RSS-фид")
async def rss(
    service: ServiceDep,
    locale: Locale = Locale.RU,
    category: Annotated[str | None, Query(max_length=140, pattern=r"^[a-z0-9-]+$")] = None,
) -> Response:
    """Последние материалы блога целиком или одного его раздела."""
    return _xml(await service.rss(locale, category), "application/rss+xml")


@router.api_route(
    "/robots.txt",
    methods=_READ,
    response_class=PlainTextResponse,
    summary="robots.txt",
)
async def robots(service: ServiceDep) -> str:
    """Директивы обхода со ссылкой на sitemap."""
    return service.robots()


# Путь известен на старте: IndexNow требует, чтобы ключ лежал файлом в корне
# домена по адресу, который совпадает с самим ключом. Регистрировать вместо
# него шаблон вида /{key}.txt нельзя — он перехватывал бы весь /*.txt.
# Без настроенного ключа маршрута нет вовсе: пустой файл по угаданному адресу
# подтверждал бы владение доменом ничем.
_KEY = indexnow_key()
if _KEY is not None:
    router.include_router(key_file_router(_KEY))


class RedirectRule(BaseModel):
    """Одно правило переезда в том виде, в каком его читает прокси."""

    old_path: Annotated[str, Field(description="Старый путь без слэша на конце")]
    new_path: Annotated[str | None, Field(description="Новый путь; пусто при 410")] = None
    status: Annotated[int, Field(description="Код ответа: 301 или 410")] = 301


@router.api_route("/redirects", methods=_READ, summary="Карта переезда адресов")
async def redirects(session: SessionDep) -> list[RedirectRule]:
    """Вся карта переезда одним ответом.

    Отдаётся целиком намеренно: прокси держит её в памяти и обновляет по
    времени. Запрос к API на каждый входящий адрес превратил бы карту
    переезда в зависимость на горячем пути всего сайта.
    """
    return [
        RedirectRule(old_path=rule.old_path, new_path=rule.new_path, status=rule.status)
        for rule in await all_rules(session)
    ]


@router.post(
    "/csp-report",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Отчёт CSP",
    dependencies=[WriteRateLimit],
)
async def csp_report(request: Request) -> Response:
    """Принимает отчёт браузера о нарушении CSP и кладёт его в лог.

    Политика выкачена в режиме отчётов: включать enforce вслепую — значит
    ломать вход, комментарии и гидратацию. Эти записи и есть материал, по
    которому политика доводится до состояния, когда её можно включить.

    Тело читается сырым, а не разбирается схемой. Браузеры шлют отчёт с
    Content-Type `application/csp-report` (CSP 2) или `application/reports+json`
    (Reporting API), и ни один из них FastAPI не считает JSON: объявленная
    модель тела давала бы 422 на каждый настоящий отчёт. Отчёт, отклонённый
    приёмником, — это ровно те данные, ради которых приёмник и написан.
    """
    raw = (await request.body())[:_CSP_REPORT_LIMIT]
    try:
        report: object = json.loads(raw)
    except ValueError:
        report = raw.decode("utf-8", "replace")
    log.info("csp_violation", report=report, source=request.headers.get("referer"))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
