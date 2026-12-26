"""Нарезка материала на чанки для семантического поиска.

Статья целиком в эмбеддинг не помещается и не должна: читателю нужен
конкретный раздел, а не средний вектор всего текста. Режем по структуре
Markdown, а не по числу символов вслепую, — заголовок и его текст остаются
вместе, и по пути заголовков цитата указывает на раздел, а не просто на статью.
"""

from dataclasses import dataclass

from markdown_it import MarkdownIt

from app.core.config import settings

# Разбор тем же markdown_it, что и рендер статей: второй парсер означал бы
# два разных представления одного текста и расхождение между ними.
_md = MarkdownIt("commonmark").enable(["table", "strikethrough"])

# Токены, внутри которых резать нельзя: половина функции или половина таблицы
# бесполезны обеим половинам.
_ATOMIC_TYPES = frozenset({"fence", "code_block", "table_open", "math_block"})

_HEADING_LEVELS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}


@dataclass(frozen=True, slots=True)
class Chunk:
    """Кусок материала вместе с его местом в структуре текста."""

    position: int
    heading_path: str
    text: str


@dataclass(slots=True)
class _Section:
    """Раздел материала: заголовок и весь текст до следующего заголовка."""

    heading_path: str
    blocks: list[str]

    @property
    def text(self) -> str:
        """Слитый текст раздела."""
        return "\n\n".join(block for block in self.blocks if block.strip())


def _heading_title(markdown: str, token_map: list[int] | None) -> str:
    """Текст заголовка по его положению в исходнике."""
    if token_map is None:
        return ""
    lines = markdown.splitlines()[token_map[0] : token_map[1]]
    return " ".join(lines).lstrip("#").strip()


def _sections(markdown: str) -> list[_Section]:
    """Разбивает материал на разделы по заголовкам.

    Путь заголовков копится стеком: раздел третьего уровня наследует название
    второго, иначе «Ограничения» из разных глав неотличимы друг от друга.
    """
    lines = markdown.splitlines()
    tokens = _md.parse(markdown)
    sections: list[_Section] = [_Section(heading_path="", blocks=[])]
    stack: list[tuple[int, str]] = []
    index = 0

    while index < len(tokens):
        token = tokens[index]
        if token.type == "heading_open":
            level = _HEADING_LEVELS.get(token.tag, 6)
            title = _heading_title(markdown, token.map)
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
            sections.append(
                _Section(heading_path=" / ".join(name for _, name in stack), blocks=[]),
            )
            # Тело заголовка уже разобрано в путь: сам текст в раздел не идёт.
            index += 3
            continue

        if token.map is not None and token.level == 0:
            sections[-1].blocks.append("\n".join(lines[token.map[0] : token.map[1]]).strip())
        index += 1

    return [section for section in sections if section.text]


def _paragraphs(text: str) -> list[str]:
    """Разбивает текст раздела на неделимые куски.

    Блок кода, таблица и формула остаются одним куском целиком: резать их
    посередине нельзя, даже если кусок вышел длиннее потолка.
    """
    parts: list[str] = []
    buffer: list[str] = []
    in_fence = False

    for block in text.split("\n\n"):
        fences = block.count("```")
        if in_fence or fences % 2 == 1:
            buffer.append(block)
            if fences % 2 == 1:
                in_fence = not in_fence
            if not in_fence:
                parts.append("\n\n".join(buffer))
                buffer = []
            continue
        parts.append(block)

    if buffer:
        parts.append("\n\n".join(buffer))
    return [part for part in parts if part.strip()]


def _tail(text: str, limit: int) -> str:
    """Хвост текста для перекрытия, обрезанный по границе абзаца или слова."""
    if len(text) <= limit:
        return text
    tail = text[-limit:]
    for separator in ("\n\n", ". ", " "):
        cut = tail.find(separator)
        if cut != -1:
            return tail[cut + len(separator) :]
    return tail


def _is_atomic(part: str) -> bool:
    """Кусок, который нельзя резать: код, таблица или выключная формула."""
    stripped = part.lstrip()
    return "```" in part or stripped.startswith(("|", "$$"))


def _split_long(part: str, limit: int) -> list[str]:
    """Дробит слишком длинный абзац по границам предложений.

    Сплошная простыня без пустых строк иначе осталась бы одним куском и могла
    не влезть в окно модели эмбеддингов. Код и таблицы сюда не попадают.
    """
    if len(part) <= limit or _is_atomic(part):
        return [part]

    pieces: list[str] = []
    current = ""
    for sentence in part.replace(". ", ".\n").split("\n"):
        candidate = f"{current} {sentence}".strip() if current else sentence
        if current and len(candidate) > limit:
            pieces.append(current)
            current = sentence
            continue
        current = candidate
    if current:
        pieces.append(current)
    return pieces


def _split_section(section: _Section, max_chars: int, overlap: int) -> list[str]:
    """Режет длинный раздел по границам абзацев с перекрытием."""
    pieces: list[str] = []
    current = ""

    parts = [
        piece
        for part in _paragraphs(section.text)
        for piece in _split_long(part, max_chars)
    ]
    for part in parts:
        candidate = f"{current}\n\n{part}" if current else part
        if current and len(candidate) > max_chars:
            pieces.append(current)
            # Перекрытие берётся из хвоста уже закрытого куска: мысль на стыке
            # иначе не попадает целиком ни в один из соседних чанков.
            head = _tail(current, overlap)
            current = f"{head}\n\n{part}" if head else part
            continue
        current = candidate

    if current:
        pieces.append(current)
    return pieces


def _merge_short(sections: list[_Section], limit: int, floor: int) -> list[_Section]:
    """Приклеивает слишком короткие разделы к предыдущему.

    Отдельный вектор на две строки текста только зашумляет выдачу. Склейка
    останавливается на потолке: длинный раздел короткому в нагрузку не идёт.
    """
    merged: list[_Section] = []
    for section in sections:
        previous = merged[-1] if merged else None
        fits = previous is not None and len(previous.text) + len(section.text) <= limit
        # Склеиваем, если короток любой из двух: короткий хвост статьи так же
        # бесполезен отдельным вектором, как и лид в одну строку перед первым
        # заголовком.
        too_small = previous is not None and (
            len(section.text) < floor or len(previous.text) < floor
        )
        if previous is not None and fits and too_small:
            # Заголовок присоединяемого раздела остаётся в тексте: без него
            # склеенный кусок не объясняет, о чём его вторая половина.
            previous.blocks.append(section.heading_path.rsplit(" / ", 1)[-1])
            previous.blocks.append(section.text)
            # Лид статьи идёт до первого заголовка и пути не имеет. Приняв
            # чужой раздел, кусок перестаёт быть безымянным.
            if not previous.heading_path:
                previous.heading_path = section.heading_path
            continue
        merged.append(_Section(heading_path=section.heading_path, blocks=[section.text]))
    return merged


def chunk_markdown(
    markdown: str,
    *,
    max_chars: int | None = None,
    overlap_chars: int | None = None,
    min_chars: int | None = None,
) -> list[Chunk]:
    """Режет материал на чанки по разделам.

    Раздел — естественная единица: у материалов блога медианный H2-раздел около
    шестисот символов и целиком помещается в один чанк. Режется только тот,
    что не влез в потолок; слишком короткий прилипает к соседу.
    """
    limit = max_chars if max_chars is not None else settings.search_chunk_max_chars
    overlap = overlap_chars if overlap_chars is not None else settings.search_chunk_overlap_chars
    floor = min_chars if min_chars is not None else settings.search_chunk_min_chars

    chunks: list[Chunk] = []
    for section in _merge_short(_sections(markdown), limit, floor):
        for piece in _split_section(section, limit, overlap):
            chunks.append(
                Chunk(position=len(chunks), heading_path=section.heading_path, text=piece),
            )
    return chunks
