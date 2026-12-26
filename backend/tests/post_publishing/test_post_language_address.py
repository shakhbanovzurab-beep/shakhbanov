"""Публикация материала: адрес языковой версии."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.posts.editing import PostEditor
from app.features.posts.schemas import PostCreate, PostUpdate, TranslationWrite
from app.features.posts.service import PostService
from app.models import User
from app.shared.enums import Locale, PostStatus
from tests.post_publishing.publishing_forms import BODY, _payload, _translation


async def test_english_version_gets_an_english_address_not_a_transliteration(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    """Правило рубрики: транслитерация — русский адрес, у английского свой.

    До появления слага на языковой версии английская страница жила по
    транслитерации русского заголовка, то есть по набору букв, который в
    англоязычной выдаче не сообщает ни темы, ни ключевого слова.
    """
    payload = PostCreate(
        translations=[
            _translation("Психология масс", Locale.RU),
            _translation("The psychology of crowds", Locale.EN),
        ],
        status=PostStatus.PUBLISHED,
    )

    post = await PostEditor(session).create(payload, editor)
    detail = await PostService(session).get_detail(post.slug, Locale.EN)

    assert post.slug == "psihologiya-mass"
    assert detail.slug == "psychology-crowds"
    assert detail.locale_slugs == {
        Locale.RU: "psihologiya-mass",
        Locale.EN: "psychology-crowds",
    }


async def test_editor_may_set_the_english_address_by_hand(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    payload = PostCreate(
        translations=[
            _translation("Психология масс", Locale.RU),
            TranslationWrite(
                locale=Locale.EN,
                title="Le Bon on Peoples and Crowds",
                lead="Lead.",
                body_md=BODY,
                slug="le-bon-psychology-of-crowds",
            ),
        ],
        status=PostStatus.PUBLISHED,
    )

    post = await PostEditor(session).create(payload, editor)
    detail = await PostService(session).get_detail(post.slug, Locale.EN)

    assert detail.slug == "le-bon-psychology-of-crowds"


async def test_material_answers_by_the_address_of_any_of_its_versions(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    """Чужой адрес отдаёт материал, но объявляет канонический адрес читателя.

    Так страница узнаёт, что пришедший адрес не её, и уводит читателя одним
    301 вместо 404 — и вместо второго адреса той же статьи.
    """
    payload = PostCreate(
        translations=[
            _translation("Психология масс", Locale.RU),
            _translation("The psychology of crowds", Locale.EN),
        ],
        status=PostStatus.PUBLISHED,
    )
    post = await PostEditor(session).create(payload, editor)
    service = PostService(session)

    by_russian_address = await service.get_detail("psihologiya-mass", Locale.EN)
    by_english_address = await service.get_detail("psychology-crowds", Locale.RU)

    assert post.slug == "psihologiya-mass"
    assert by_russian_address.slug == "psychology-crowds"
    assert by_english_address.slug == "psihologiya-mass"


async def test_renamed_english_address_keeps_its_history(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    posts = PostEditor(session)
    created = await posts.create(
        PostCreate(
            translations=[
                _translation("Психология масс", Locale.RU),
                _translation("The psychology of crowds", Locale.EN),
            ],
            status=PostStatus.PUBLISHED,
        ),
        editor,
    )
    await posts.update(
        created.id,
        PostUpdate(
            translations=[
                _translation("Психология масс", Locale.RU),
                TranslationWrite(
                    locale=Locale.EN,
                    title="The psychology of crowds",
                    lead="Lead.",
                    body_md=BODY,
                    slug="le-bon-the-crowd",
                ),
            ],
        ),
        editor,
    )

    service = PostService(session)
    assert await service.current_slug("psychology-crowds", Locale.EN) == "le-bon-the-crowd"
    # Русский адрес переезда не заметил: у каждой версии своя история.
    assert (await service.get_detail("psihologiya-mass", Locale.RU)).slug == "psihologiya-mass"


async def test_published_english_address_survives_a_title_fix(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    """Опечатка в заголовке не уносит накопленный ссылочный вес."""
    posts = PostEditor(session)
    created = await posts.create(
        PostCreate(
            translations=[
                _translation("Психология масс", Locale.RU),
                _translation("The psychology of crowds", Locale.EN),
            ],
            status=PostStatus.PUBLISHED,
        ),
        editor,
    )

    updated = await posts.update(
        created.id,
        PostUpdate(
            translations=[
                _translation("Психология масс", Locale.RU),
                _translation("The psychology of crowds, revisited", Locale.EN),
            ],
        ),
        editor,
    )

    assert updated.locale_slugs[Locale.EN] == "psychology-crowds"


async def test_english_version_can_be_added_to_a_published_article(
    session: AsyncSession,
    author: User,
    editor: User,
) -> None:
    """Перевод, дописанный позже, получает собственный адрес.

    Английская версия обычно появляется не вместе со статьёй, а через
    несколько дней после неё. Адрес ей выдаётся тогда же — русский при этом
    не двигается, и накопленный ссылочный вес остаётся на месте.
    """
    posts = PostEditor(session)
    created = await posts.create(
        _payload("Психология масс", status=PostStatus.PUBLISHED),
        editor,
    )

    updated = await posts.update(
        created.id,
        PostUpdate(
            translations=[
                _translation("Психология масс", Locale.RU),
                _translation("The psychology of crowds", Locale.EN),
            ],
        ),
        editor,
    )

    assert updated.locale_slugs == {
        Locale.RU: "psihologiya-mass",
        Locale.EN: "psychology-crowds",
    }
