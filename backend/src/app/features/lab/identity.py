"""Кто обратился к учебной среде и с кого спрашивать за потребление.

Владение и квоты разделены намеренно, потому что отвечают на разные вопросы.

Владение — про доступ: чья это сессия и можно ли в неё войти. Здесь довольно
идентификатора из cookie: подобрать чужой нельзя, а свой стереть — значит
потерять свои же сессии.

Квоты — про стоимость. Стереть cookie ничего не стоит, и квота, привязанная
только к нему, не ограничивает ничего: злоупотребляющий читатель обнуляет её
одним нажатием. Поэтому у гостя вторым ключом идёт подсеть. У вошедшего
аккаунт сильнее обоих, и адрес ему не нужен: за одним адресом сидит офис или
мобильный оператор, и общий бюджет наказал бы всех за одного.
"""

import hashlib
from dataclasses import dataclass
from ipaddress import AddressValueError, IPv4Address, ip_address
from typing import Annotated, Final

from fastapi import Depends, Request, Response

from app.core.config import settings
from app.core.deps import OptionalUserDep
from app.core.net import client_ip
from app.shared import anonymous
from app.shared.context import ContextDep

# Ширина сети, по которой считается бюджет гостя. Не один адрес: у мобильного
# оператора он меняется на каждом переподключении, и /24 переживает это.
IPV4_PREFIX: Final = 24
IPV6_PREFIX: Final = 56


def subnet_of(raw: str | None) -> str | None:
    """Подсеть адреса — ключ бюджета гостя."""
    if not raw:
        return None
    try:
        address = ip_address(raw)
    except (ValueError, AddressValueError):
        return None
    if isinstance(address, IPv4Address):
        octets = str(address).split(".")
        return "net:" + ".".join(octets[:3]) + ".0/24"
    # Остаётся IPv6: других семейств `ip_address` не возвращает.
    return f"net:{address.exploded[: IPV6_PREFIX // 4]}::/{IPV6_PREFIX}"


@dataclass(frozen=True, slots=True)
class Identity:
    """Читатель: чем владеет и с чего платит."""

    owner: str
    keys: tuple[str, ...]

    def session(self, named: str) -> str:
        """Ключ сессии: имя от клиента вместе с владельцем.

        Клиент называет сессию сам, и имя это — `useId` React: `notebook-:r1:`
        у каждого первого ноутбука на каждой странице у каждого посетителя.
        Оно уникально внутри страницы и совершенно неуникально между
        читателями.

        Приняв такое имя за общий ключ, система получала обе беды разом.
        Первый пришедший закреплял `:r1:` за собой, и все остальные получали
        «сессия принадлежит другому читателю» — то есть Python переставал
        работать у всех, кроме одного. А без проверки владения второй читатель
        просто попадал бы в чужую сессию.

        Ключ, выведенный из владельца, снимает и то, и другое: совпасть у
        разных читателей он не может, а подобрать чужой нельзя — для этого
        надо знать чужой идентификатор владельца.
        """
        digest = hashlib.blake2s(f"{self.owner}|{named}".encode(), digest_size=16)
        return digest.hexdigest()

    @classmethod
    def of_account(cls, user_id: str) -> "Identity":
        """Вошедший читатель: аккаунт сильнее адреса и cookie."""
        owner = f"u:{user_id}"
        return cls(owner=owner, keys=(owner,))

    @classmethod
    def of_guest(cls, anonymous_id: str, client_ip: str | None) -> "Identity":
        """Гость: cookie для владения, cookie и подсеть для бюджета."""
        owner = f"a:{anonymous_id}"
        subnet = subnet_of(client_ip)
        return cls(owner=owner, keys=(owner, subnet) if subnet else (owner,))


def identity_of(
    request: Request,
    response: Response,
    ctx: ContextDep,
    user: OptionalUserDep,
) -> Identity:
    """Кто обратился: аккаунт или гость с идентификатором из cookie.

    Зависимость общая у витрины и у чата Leo: песочница у них одна, и
    считать её по-разному значило бы дать читателю два бюджета вместо одного.

    Гостю идентификатор выдаётся здесь же: без него «никто» владел бы всеми
    сессиями сразу. Аккаунта не требуется — витрина публичная, и владелец
    нужен не для допуска, а для разделения.
    """
    if user is not None:
        return Identity.of_account(str(user.id))
    known = ctx.anonymous_id
    if not known:
        known = anonymous.new_anonymous_id()
        anonymous.remember(response, known, secure=settings.is_production)
    return Identity.of_guest(known, client_ip(request))


IdentityDep = Annotated[Identity, Depends(identity_of)]
