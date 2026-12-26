"""Разметка виджетов в тексте статьи: блок `::: widget имя` и его параметры."""

import json
import re
from collections.abc import Sequence
from typing import Any

from markdown_it.common.utils import escapeHtml
from markdown_it.renderer import RendererProtocol
from markdown_it.token import Token
from markdown_it.utils import EnvType, OptionsDict

# Имя виджета — часть URL-подобного пространства имён: тем же слагом он
# зовётся в реестре фронтенда. Всё, что не подходит под шаблон, разметкой
# виджета не считается и остаётся обычным блоком.
_WIDGET_NAME_RE = re.compile(r"^[a-z][a-z0-9-]*$")


# Директива целиком: `::: widget <имя> [<JSON-параметры>]`.
_WIDGET_INFO_RE = re.compile(r"^widget\s+(\S+)\s*(.*)$", re.DOTALL)


def _widget_props(raw: str) -> dict[str, Any]:
    """Разбирает параметры виджета из строки директивы.

    Разбор не бросает исключений: текст материала рендерится при сохранении,
    и опечатка в параметрах не должна ронять публикацию целиком. Виджет с
    испорченным JSON получает значения по умолчанию — это заметно на глаз
    сразу, в отличие от исключения где-то в фоновой задаче.
    """
    raw = raw.strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def render_widget(
    _self: RendererProtocol,
    tokens: Sequence[Token],
    idx: int,
    _options: OptionsDict,
    _env: EnvType,
) -> str:
    """Отдаёт под виджет пустой якорь с именем и параметрами в атрибутах.

    Разметку и поведение рисует React на фронтенде: сюда её вкладывать
    нельзя, потому что тело статьи вставляется через innerHTML, а он не
    исполняет <script>. Якорь при этом остаётся в HTML — по нему фронтенд
    находит место вставки, не разбирая Markdown повторно.
    """
    token = tokens[idx]
    if token.nesting == -1:
        return "</div>\n"

    match = _WIDGET_INFO_RE.match(token.info.strip())
    name = match.group(1) if match else ""
    if not _WIDGET_NAME_RE.match(name):
        return "<div>\n"

    props = json.dumps(_widget_props(match.group(2) if match else ""), ensure_ascii=False)
    return (
        f'<div class="art-widget" data-widget="{escapeHtml(name)}"'
        f' data-props="{escapeHtml(props)}">\n'
    )
