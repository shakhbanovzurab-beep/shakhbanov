"""Проекты автора: витрина того, что доведено до работающего продукта.

Раньше список жил константой во фронтенде. Пока проект был один, это стоило
одной правки в коде, но добавление проекта требовало сборки и выкатки — то
есть автор не мог опубликовать свою же работу без разработчика. Здесь тот же
список, но редактируемый из админки.
"""

from sqlalchemy import Boolean, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Project(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Проект на витрине `/projects`."""

    __tablename__ = "projects"

    # Человеческий ключ: он же ключ списка в разметке и в адресах админки.
    # UUID сюда не годится — слаг виден в ссылках и читается глазами.
    slug: Mapped[str] = mapped_column(String(140), unique=True, index=True)
    # Название не переводится: у продукта одно имя на всех языках.
    name: Mapped[str] = mapped_column(String(120))
    href: Mapped[str] = mapped_column(String(500))
    # Видимая подпись адреса. Хранится, а не выводится из `href` при каждом
    # чтении: домен показывается читателю, и правило его вычисления менялось
    # бы вместе с оформлением карточки. Заполняет его сервис при записи.
    domain: Mapped[str] = mapped_column(String(200))
    # Адрес логотипа: файл из хранилища (`https://cdn…`) или из статики
    # фронтенда (`/projects/whisperer.webp`). Модель не выбирает за автора,
    # где лежит картинка, — она хранит то, что показывать.
    logo_url: Mapped[str] = mapped_column(String(500))
    # Год начала работы: без него «проект» неотличим от «идеи».
    since_year: Mapped[int] = mapped_column(Integer)
    summary_ru: Mapped[str] = mapped_column(Text)
    summary_en: Mapped[str] = mapped_column(Text)
    # Чем сделано — короткие метки, а не полный список зависимостей.
    stack: Mapped[list[str]] = mapped_column(JSONB, default=list)
    # Порядок на витрине задаёт автор, а не дата: сортировка по году
    # поставила бы вперёд то, что просто старше.
    position: Mapped[int] = mapped_column(Integer, default=0)
    # Черновик проекта виден в админке и не виден на сайте: проект пишется
    # не за один заход, а витрина обязана оставаться показом готового.
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, index=True)


__all__ = ["Project"]
