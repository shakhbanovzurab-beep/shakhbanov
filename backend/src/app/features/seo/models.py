"""Карта переезда адресов со старой платформы."""

from sqlalchemy import Index, SmallInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin

# Коды, которые правило имеет право вернуть. 302 в карте переезда — ошибка,
# а не выбор: временный редирект не переносит ссылочный вес, и поисковик
# продолжает держать в индексе старый адрес.
REDIRECT_STATUSES = (301, 410)


class Redirect(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Правило переезда: старый адрес, новый адрес и код ответа.

    `PostSlugHistory` покрывает смену слага *внутри* новой платформы и про
    старые адреса не знает ничего: она хранит слаг, а не путь, и цель
    берёт из `posts.slug`. Переезд же имеет дело с произвольными путями
    (`/about-me`, `/2fa`, `/category/news`), у которых на новой платформе
    может не быть соответствия вовсе.

    `new_path` пуст при `status = 410`. Там, где эквивалента нет, 410 честнее
    301: массовый редирект на главную поисковик читает как мягкую 404 и
    накопленный вес всё равно теряет, а 410 прямо говорит, что страницы больше
    не будет, и убирает адрес из индекса быстрее.

    Путь хранится нормализованным — без завершающего слэша и без строки
    запроса, — потому что старые адреса приходят в обеих формах, а
    цепочка «308 на слэш, потом 301 на новый адрес» запрещена собственным
    стандартом проекта.
    """

    __tablename__ = "redirects"
    __table_args__ = (Index("ix_redirects_old_path", "old_path", unique=True),)

    old_path: Mapped[str] = mapped_column(String(512))
    new_path: Mapped[str | None] = mapped_column(String(512), default=None)
    status: Mapped[int] = mapped_column(SmallInteger, default=301)
    reason: Mapped[str | None] = mapped_column(String(300), default=None)
