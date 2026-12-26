"""Начальный реестр сущностей и их значимости.

Значимость отвечает на один вопрос: насколько важно, что это сделал **именно
он**. Выпуск модели у OpenAI — новость сам по себе; тот же выпуск у
безымянного стартапа новостью становится только от того, что в нём внутри.

Число ставится руками и живёт в истории схемы по той же причине, что и реестр
источников: это редакционное решение, а не конфигурация. Выводить значимость
из частоты упоминаний нельзя — чаще всех упоминают тех, о ком и так пишут все,
а новостью бывает первое слово незаметного.

Шкала грубая и такой задумана:

* 0.90–0.95 — действие само по себе новость: лаборатории переднего края и
  NVIDIA, от которой зависят все остальные;
* 0.75–0.85 — крупный игрок: его действие важно, но требует содержания;
* 0.55–0.70 — заметный участник рынка или известное имя;
* 0.40–0.50 — регуляторы и страны: важны, когда действуют, и молчат годами;
* 0.30 — значение по умолчанию для всего, чего в реестре нет.

Псевдонимы нужны не для красоты. «OpenAI», «Open AI» и «ChatGPT maker» — один
участник, и без списка написаний нормализация видит трёх разных.

Revision ID: 0033_news_entities
Revises: 0032_news_judgement
Create Date: 2026-09-15 10:00

"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0033_news_entities"
down_revision: str | Sequence[str] | None = "0032_news_judgement"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# имя, вид, значимость, псевдонимы
_ENTITIES: tuple[tuple[str, str, float, tuple[str, ...]], ...] = (
    # --- лаборатории переднего края ---------------------------------------
    ("OpenAI", "org", 0.95, ("open ai", "chatgpt maker", "openai")),
    ("Anthropic", "org", 0.95, ("anthropic",)),
    ("Google DeepMind", "org", 0.95, ("deepmind", "google deepmind", "deep mind")),
    ("NVIDIA", "org", 0.95, ("nvidia", "nvda")),
    ("Google", "org", 0.90, ("google", "alphabet")),
    ("Meta", "org", 0.85, ("meta", "facebook", "meta ai", "fair")),
    ("Microsoft", "org", 0.85, ("microsoft", "msft")),
    ("xAI", "org", 0.82, ("xai", "x.ai")),
    ("Apple", "org", 0.82, ("apple", "aapl")),
    ("Amazon", "org", 0.80, ("amazon", "aws", "amazon web services")),
    ("Mistral AI", "org", 0.78, ("mistral", "mistral ai")),
    ("DeepSeek", "org", 0.78, ("deepseek", "deep seek")),
    ("Alibaba", "org", 0.75, ("alibaba", "qwen team", "damo")),
    ("Hugging Face", "org", 0.72, ("hugging face", "huggingface", "hf")),
    ("Tesla", "org", 0.72, ("tesla", "tsla")),
    ("Perplexity", "org", 0.68, ("perplexity", "perplexity ai")),
    ("Cohere", "org", 0.62, ("cohere",)),
    ("Stability AI", "org", 0.60, ("stability ai", "stability")),
    ("Databricks", "org", 0.60, ("databricks", "mosaicml")),
    ("Scale AI", "org", 0.58, ("scale ai", "scale")),
    ("Moonshot AI", "org", 0.58, ("moonshot", "moonshot ai", "kimi")),
    ("Z.ai", "org", 0.58, ("z.ai", "zhipu", "zhipu ai")),
    ("EleutherAI", "org", 0.50, ("eleutherai", "eleuther")),
    # --- железо и производство --------------------------------------------
    ("TSMC", "org", 0.78, ("tsmc", "taiwan semiconductor")),
    ("AMD", "org", 0.72, ("amd",)),
    ("ASML", "org", 0.70, ("asml",)),
    ("Intel", "org", 0.68, ("intel", "intc")),
    ("Broadcom", "org", 0.65, ("broadcom", "avgo")),
    ("Samsung", "org", 0.62, ("samsung",)),
    ("Qualcomm", "org", 0.60, ("qualcomm",)),
    ("Arm", "org", 0.58, ("arm holdings", "arm ltd")),
    ("SK Hynix", "org", 0.55, ("sk hynix", "hynix")),
    # --- робототехника и автономность -------------------------------------
    ("Waymo", "org", 0.65, ("waymo",)),
    ("Figure", "org", 0.58, ("figure ai", "figure robotics")),
    ("Boston Dynamics", "org", 0.58, ("boston dynamics",)),
    ("Physical Intelligence", "org", 0.55, ("physical intelligence", "pi robotics")),
    # --- люди, чьё слово само по себе событие ------------------------------
    ("Jensen Huang", "person", 0.85, ("jensen huang", "huang")),
    ("Sam Altman", "person", 0.82, ("sam altman", "altman")),
    ("Dario Amodei", "person", 0.82, ("dario amodei", "amodei")),
    ("Demis Hassabis", "person", 0.80, ("demis hassabis", "hassabis")),
    ("Elon Musk", "person", 0.78, ("elon musk", "musk")),
    ("Ilya Sutskever", "person", 0.72, ("ilya sutskever", "sutskever")),
    ("Yann LeCun", "person", 0.68, ("yann lecun", "lecun")),
    ("Mira Murati", "person", 0.65, ("mira murati", "murati")),
    ("Andrej Karpathy", "person", 0.62, ("andrej karpathy", "karpathy")),
    ("Satya Nadella", "person", 0.70, ("satya nadella", "nadella")),
    ("Sundar Pichai", "person", 0.70, ("sundar pichai", "pichai")),
    # --- продукты и семейства моделей --------------------------------------
    ("ChatGPT", "product", 0.85, ("chatgpt", "chat gpt")),
    ("Claude", "model", 0.82, ("claude", "claude opus", "claude sonnet")),
    ("GPT", "model", 0.82, ("gpt", "gpt-5", "gpt-6", "gpt5", "gpt6")),
    ("Gemini", "model", 0.80, ("gemini",)),
    ("Llama", "model", 0.72, ("llama", "llama 4", "llama4")),
    ("Grok", "model", 0.70, ("grok",)),
    ("Qwen", "model", 0.68, ("qwen",)),
    ("Sora", "product", 0.68, ("sora",)),
    ("Copilot", "product", 0.65, ("github copilot", "copilot")),
    ("Siri", "product", 0.62, ("siri",)),
    ("Midjourney", "product", 0.55, ("midjourney",)),
    ("Model Context Protocol", "product", 0.55, ("model context protocol", "mcp")),
    # --- чипы ---------------------------------------------------------------
    ("Blackwell", "chip", 0.72, ("blackwell", "gb200", "b200")),
    ("TPU", "chip", 0.68, ("tpu", "trillium", "ironwood")),
    ("H100", "chip", 0.60, ("h100", "h200", "hopper")),
    ("MI300", "chip", 0.55, ("mi300", "mi325", "instinct")),
    # --- регуляторы и страны: важны, когда действуют -------------------------
    ("European Union", "country", 0.55, ("european union", "eu", "brussels", "ec")),
    ("United States", "country", 0.55, ("united states", "u.s.", "us", "washington")),
    ("China", "country", 0.55, ("china", "beijing", "prc")),
    ("FTC", "org", 0.50, ("ftc", "federal trade commission")),
    ("NIST", "org", 0.45, ("nist",)),
    ("EU AI Act", "product", 0.55, ("ai act", "eu ai act")),
    ("United Kingdom", "country", 0.45, ("united kingdom", "uk", "britain")),
    ("India", "country", 0.42, ("india", "new delhi")),
)

_TABLE = sa.table(
    "news_entities",
    sa.column("id", postgresql.UUID(as_uuid=True)),
    sa.column("created_at", sa.DateTime(timezone=True)),
    sa.column("updated_at", sa.DateTime(timezone=True)),
    sa.column("kind", sa.String()),
    sa.column("name", sa.String()),
    sa.column("aliases", postgresql.ARRAY(sa.String())),
    sa.column("importance", sa.Float()),
)


def upgrade() -> None:
    """Заводит реестр сущностей."""
    now = datetime.now(UTC)
    rows: list[dict[str, Any]] = [
        {
            "id": uuid4(),
            "created_at": now,
            "updated_at": now,
            "kind": kind,
            "name": name,
            # Само имя тоже псевдоним: нормализация ищет по этому списку, и
            # без него участник не нашёлся бы по собственному названию.
            "aliases": sorted({name.lower(), *aliases}),
            "importance": importance,
        }
        for name, kind, importance, aliases in _ENTITIES
    ]
    op.bulk_insert(_TABLE, rows)


def downgrade() -> None:
    """Убирает посеянные сущности."""
    names = [name for name, *_ in _ENTITIES]
    op.execute(
        sa.text("DELETE FROM news_entities WHERE name = ANY(:names)").bindparams(
            sa.bindparam("names", value=names, type_=sa.ARRAY(sa.String())),
        ),
    )
