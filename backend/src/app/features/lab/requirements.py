"""Разбор имён пакетов, которые просят поставить.

Живёт отдельно от установщика по необходимости: установщик тянет клиент
Docker, которого в образе API нет вовсе, а проверить имя пакета нужно и там —
и агенту, и эндпоинту, до того как запрос уйдёт в брокер. Второй валидатор
рядом с первым разошёлся бы с ним на первой же правке.

Форма строгая до отказа: имя по PEP 508, необязательные extras и точная
версия. Ни ссылок, ни путей, ни флагов, ни пробелов — всё это здесь просто не
разбирается, а не экранируется.
"""

import re
from typing import Final

from app.features.lab.limits import MAX_PACKAGE_NAME_CHARS, MAX_PACKAGES_PER_INSTALL

REQUIREMENT: Final = re.compile(
    r"^(?P<name>[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)"
    r"(?:\[(?P<extras>[A-Za-z0-9](?:[A-Za-z0-9,._-]*[A-Za-z0-9])?)\])?"
    r"(?:==(?P<version>[A-Za-z0-9](?:[A-Za-z0-9.+!*-]*[A-Za-z0-9*])?))?$",
)


class RequirementError(ValueError):
    """Названо что-то, что не является именем пакета."""


def parse_requirements(raw: list[str]) -> list[str]:
    """Разбирает список пакетов и собирает требования заново.

    Возвращает не то, что прислали, а то, что удалось разобрать: имя, extras и
    точная версия, склеенные из частей. Любой символ, не предусмотренный
    формой, приводит к отказу.
    """
    if not raw:
        message = "не названо ни одного пакета"
        raise RequirementError(message)
    if len(raw) > MAX_PACKAGES_PER_INSTALL:
        message = f"за раз ставится не больше {MAX_PACKAGES_PER_INSTALL} пакетов"
        raise RequirementError(message)

    built: list[str] = []
    for item in raw:
        text = item.strip()
        if len(text) > MAX_PACKAGE_NAME_CHARS:
            message = f"слишком длинное имя пакета: {text[:32]}…"
            raise RequirementError(message)
        match = REQUIREMENT.match(text)
        if match is None:
            message = f"«{text[:48]}» не похоже на имя пакета"
            raise RequirementError(message)

        name = match.group("name")
        extras = match.group("extras")
        version = match.group("version")
        requirement = name
        if extras:
            requirement += "[" + ",".join(part.strip() for part in extras.split(",")) + "]"
        if version:
            requirement += f"=={version}"
        built.append(requirement)
    return built
