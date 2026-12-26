"""Витрина проектов и её админка.

До этой фичи список проектов лежал константой во фронтенде: чтобы показать
новый проект, автору нужен был разработчик и выкатка. Здесь проверяется, что
цикл замкнулся — проект заводится запросом, доезжает до витрины и уходит с
неё, — и что витрина остаётся показом готового: черновик на неё не попадает,
а править её может только редакция.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.features.projects.models import Project
from app.features.projects.service import _domain_of
from app.features.users.models import User
from tests.conftest import as_user

API = "/api/v1/projects"
ADMIN_API = "/api/v1/admin/projects"

PAYLOAD = {
    "slug": "whisperer",
    "name": "Whisperer",
    "href": "https://whisperer.one/",
    "logo_url": "/projects/whisperer.webp",
    "since_year": 2025,
    "summary_ru": "AI-рабочее пространство для встреч и знаний.",
    "summary_en": "An AI workspace for meetings and knowledge.",
    "stack": ["LLM", "RAG"],
    "is_published": True,
}


async def make_project(session: AsyncSession, **overrides: object) -> Project:
    """Проект в базе, минуя API: подготовка состояния, а не проверка записи."""
    fields: dict[str, object] = {
        "slug": "whisperer",
        "name": "Whisperer",
        "href": "https://whisperer.one/",
        "domain": "whisperer.one",
        "logo_url": "/projects/whisperer.webp",
        "since_year": 2025,
        "summary_ru": "Рабочее пространство.",
        "summary_en": "A workspace.",
        "stack": ["LLM"],
        "position": 0,
        "is_published": True,
    }
    fields.update(overrides)
    project = Project(**fields)
    session.add(project)
    await session.commit()
    return project


async def test_listing_shows_published_projects(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """Опубликованный проект уходит на витрину со своим языком описания."""
    await make_project(session)

    response = await client.get(API)

    assert response.status_code == 200
    [project] = response.json()
    assert project["name"] == "Whisperer"
    assert project["domain"] == "whisperer.one"
    assert project["summary"] == "Рабочее пространство."


async def test_listing_speaks_readers_language(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """Английскому читателю приезжает английское описание, а не русское."""
    await make_project(session)

    response = await client.get(API, params={"locale": "en"})

    [project] = response.json()
    assert project["summary"] == "A workspace."


async def test_draft_stays_off_the_showcase(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """Черновик не виден на сайте: витрина показывает готовое."""
    await make_project(session, slug="draft", name="Draft", is_published=False)

    response = await client.get(API)

    assert response.json() == []


async def test_projects_keep_the_order_the_author_set(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """Порядок задаёт `position`, а не имя и не дата создания."""
    await make_project(session, slug="second", name="Alpha", position=2)
    await make_project(session, slug="first", name="Omega", position=1)

    response = await client.get(API)

    assert [item["slug"] for item in response.json()] == ["first", "second"]


async def test_editor_creates_project(client: AsyncClient, editor: User) -> None:
    """Редактор заводит проект, домен выводится из адреса сам."""
    response = await client.post(ADMIN_API, json=PAYLOAD, headers=as_user(editor))

    assert response.status_code == 201
    body = response.json()
    assert body["domain"] == "whisperer.one"
    assert body["is_published"] is True


async def test_created_project_reaches_the_showcase(
    client: AsyncClient,
    editor: User,
) -> None:
    """Заведённый из админки проект виден читателю без выкатки."""
    await client.post(ADMIN_API, json=PAYLOAD, headers=as_user(editor))

    response = await client.get(API)

    assert [item["slug"] for item in response.json()] == ["whisperer"]


async def test_duplicate_slug_answers_conflict(client: AsyncClient, editor: User) -> None:
    """Занятый слаг — это 409, а не пятисотая от драйвера базы."""
    await client.post(ADMIN_API, json=PAYLOAD, headers=as_user(editor))

    response = await client.post(ADMIN_API, json=PAYLOAD, headers=as_user(editor))

    assert response.status_code == 409


async def test_update_changes_domain_with_the_address(
    client: AsyncClient,
    session: AsyncSession,
    editor: User,
) -> None:
    """Смена адреса тянет за собой подпись: карточка не врёт про домен."""
    project = await make_project(session)

    response = await client.patch(
        f"{ADMIN_API}/{project.id}",
        json={"href": "https://whisperer.dev/"},
        headers=as_user(editor),
    )

    assert response.status_code == 200
    assert response.json()["domain"] == "whisperer.dev"


async def test_update_keeps_untouched_fields(
    client: AsyncClient,
    session: AsyncSession,
    editor: User,
) -> None:
    """Правка одного поля не обнуляет остальные."""
    project = await make_project(session)

    response = await client.patch(
        f"{ADMIN_API}/{project.id}",
        json={"position": 5},
        headers=as_user(editor),
    )

    body = response.json()
    assert body["position"] == 5
    assert body["summary_ru"] == "Рабочее пространство."


async def test_unpublishing_hides_project(
    client: AsyncClient,
    session: AsyncSession,
    editor: User,
) -> None:
    """Снятие с публикации убирает проект с витрины, но не из админки."""
    project = await make_project(session)

    await client.patch(
        f"{ADMIN_API}/{project.id}",
        json={"is_published": False},
        headers=as_user(editor),
    )

    assert (await client.get(API)).json() == []
    assert len((await client.get(ADMIN_API, headers=as_user(editor))).json()) == 1


async def test_rename_onto_taken_slug_answers_conflict(
    client: AsyncClient,
    session: AsyncSession,
    editor: User,
) -> None:
    """Переезд на занятый слаг отвергается так же, как создание дубля."""
    await make_project(session, slug="taken", name="Taken")
    project = await make_project(session, slug="free", name="Free")

    response = await client.patch(
        f"{ADMIN_API}/{project.id}",
        json={"slug": "taken"},
        headers=as_user(editor),
    )

    assert response.status_code == 409


async def test_project_keeps_its_own_slug_on_edit(
    client: AsyncClient,
    session: AsyncSession,
    editor: User,
) -> None:
    """Сохранение проекта с его же слагом — не конфликт с самим собой."""
    project = await make_project(session)

    response = await client.patch(
        f"{ADMIN_API}/{project.id}",
        json={"slug": "whisperer", "position": 3},
        headers=as_user(editor),
    )

    assert response.status_code == 200


async def test_delete_removes_project(
    client: AsyncClient,
    session: AsyncSession,
    editor: User,
) -> None:
    """Удаление убирает проект насовсем."""
    project = await make_project(session)

    response = await client.delete(f"{ADMIN_API}/{project.id}", headers=as_user(editor))

    assert response.status_code == 204
    assert (await client.get(API)).json() == []


async def test_missing_project_answers_not_found(client: AsyncClient, editor: User) -> None:
    """Правка несуществующего проекта — 404, а не тишина."""
    absent = "00000000-0000-0000-0000-000000000000"

    response = await client.patch(
        f"{ADMIN_API}/{absent}",
        json={"position": 1},
        headers=as_user(editor),
    )

    assert response.status_code == 404


async def test_guest_cannot_touch_projects(client: AsyncClient) -> None:
    """Витрина открыта всем, её админка — нет."""
    assert (await client.get(ADMIN_API)).status_code == 401
    assert (await client.post(ADMIN_API, json=PAYLOAD)).status_code == 401


async def test_reader_cannot_create_project(client: AsyncClient, session: AsyncSession) -> None:
    """Обычный читатель проектов не заводит."""
    reader = User(email="reader@example.com", display_name="Читатель", slug="reader")
    session.add(reader)
    await session.commit()

    response = await client.post(ADMIN_API, json=PAYLOAD, headers=as_user(reader))

    assert response.status_code == 403


@pytest.mark.parametrize(
    "logo_url",
    [
        "javascript:alert(1)",
        "data:text/html;base64,PHNjcmlwdD4=",
        "//evil.example",
        "https://evil.example/logo.png",
    ],
)
async def test_logo_url_rejects_foreign_addresses(
    client: AsyncClient,
    editor: User,
    logo_url: str,
) -> None:
    """Логотип берётся из статики сайта или из своей медиатеки, и больше ниоткуда.

    Дело не только в `javascript:` и `data:` в атрибуте `src`. Картинку рисует
    оптимизатор Next, а он ходит лишь на перечисленные хосты: логотип с чужого
    домена уронил бы рендер всей витрины, а не показался бы чуть хуже.
    """
    response = await client.post(
        ADMIN_API,
        json={**PAYLOAD, "logo_url": logo_url},
        headers=as_user(editor),
    )

    assert response.status_code == 422


async def test_logo_url_accepts_media_library(client: AsyncClient, editor: User) -> None:
    """Файл, загруженный в медиатеку, годится в логотипы."""
    uploaded = f"{settings.s3_public_base_url.rstrip('/')}/media/logo.webp"

    response = await client.post(
        ADMIN_API,
        json={**PAYLOAD, "logo_url": uploaded},
        headers=as_user(editor),
    )

    assert response.status_code == 201
    assert response.json()["logo_url"] == uploaded


async def test_href_must_be_a_real_address(client: AsyncClient, editor: User) -> None:
    """Ссылка на проект — адрес, а не слово."""
    response = await client.post(
        ADMIN_API,
        json={**PAYLOAD, "href": "whisperer"},
        headers=as_user(editor),
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("href", "expected"),
    [
        ("https://whisperer.one/", "whisperer.one"),
        ("https://www.whisperer.one/pricing", "whisperer.one"),
        ("http://sub.example.org:8080/x", "sub.example.org"),
    ],
)
def test_domain_drops_scheme_and_www(href: str, expected: str) -> None:
    """Подпись под названием — домен, без схемы, пути, порта и `www`."""
    assert _domain_of(href) == expected
