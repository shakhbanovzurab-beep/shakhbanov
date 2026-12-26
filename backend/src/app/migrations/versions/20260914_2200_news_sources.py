"""Начальный реестр новостных источников.

Реестр — это редакционное решение, а не конфигурация, и место ему в истории
схемы: кто попал в список и с каким доверием, видно в diff, а не в дампе
рабочей базы.

Три вещи, которые стоит прочитать, прежде чем менять список.

**Организация важнее домена.** `org` заполнен так, чтобы подсчёт независимых
подтверждений не обманывался вывесками: Ars Technica и WIRED — один Condé
Nast, GitHub — это Microsoft, DeepMind и blog.google — один Google. Пять
изданий одной группы, перепечатавших друг друга, дадут одно подтверждение, а
не пять, и это единственный способ отличить новость от эха.

**arXiv — не то же самое, что журнал.** Препринт не прошёл рецензирования, и
авторитет у него соответствующий: он попадает в реестр как повод посмотреть,
а не как подтверждение. Ставить ему единицу за то, что он «научный», значило
бы принять за факт любой загруженный файл.

**У Anthropic нет ленты.** Ни по одному из общепринятых адресов — проверено.
Источник при этом первого уровня по нашей теме, поэтому читается карта сайта:
она отдаёт адреса раздела с датой правки, и этого хватает, чтобы заметить
публикацию. Заголовок оттуда приходит черновой, из адреса, — настоящий
поставит шаг чтения страницы.

Агрегаторов в списке нет намеренно. Hacker News и подобные ведут на чужие
домены, и запись о находке приписала бы новость не тому, кто её сказал. Чтобы
читать их, нужно уметь разрешать ссылку в настоящего издателя, а этого пока
нет.

Revision ID: 0031_news_sources
Revises: 0030_news_discovery
Create Date: 2026-09-14 22:00

"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0031_news_sources"
down_revision: str | Sequence[str] | None = "0030_news_discovery"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Как часто опрашивать. Первоисточник — часто: у анонса компании про себя нет
# конкурентов, и минуты здесь решают. Препринты и регуляторы — редко: там не
# бывает срочного.
_FAST = 300
_NORMAL = 900
_SLOW = 3600

# домен, имя, вид, уровень, организация, авторитет, темы
_SOURCES: tuple[tuple[str, str, str, int, str, float, tuple[str, ...]], ...] = (
    # --- первый уровень: говорят о себе сами ---------------------------------
    ("openai.com", "OpenAI", "official", 1, "OpenAI", 0.95, ("llm", "ai")),
    ("anthropic.com", "Anthropic", "official", 1, "Anthropic", 0.95, ("llm", "ai")),
    ("deepmind.google", "Google DeepMind", "official", 1, "Google", 0.95, ("ai", "research")),
    ("blog.google", "Google", "official", 1, "Google", 0.92, ("ai", "llm")),
    ("research.google", "Google Research", "official", 1, "Google", 0.92, ("research", "ai")),
    ("mistral.ai", "Mistral AI", "official", 1, "Mistral", 0.92, ("llm", "opensource")),
    ("huggingface.co", "Hugging Face", "official", 1, "Hugging Face", 0.90, ("opensource", "llm")),
    ("blogs.nvidia.com", "NVIDIA", "official", 1, "NVIDIA", 0.92, ("chips", "infra")),
    ("microsoft.com", "Microsoft Research", "official", 1, "Microsoft", 0.92, ("research", "ai")),
    ("machinelearning.apple.com", "Apple ML", "official", 1, "Apple", 0.92, ("research", "ai")),
    ("aws.amazon.com", "AWS", "official", 1, "Amazon", 0.90, ("infra", "ai")),
    ("engineering.fb.com", "Meta Engineering", "official", 1, "Meta", 0.90, ("infra", "ai")),
    # GitHub принадлежит Microsoft: одна организация, один голос.
    ("github.blog", "GitHub", "official", 1, "Microsoft", 0.88, ("code", "agents")),
    ("qwenlm.github.io", "Qwen", "official", 1, "Alibaba", 0.88, ("llm", "opensource")),
    ("blog.eleuther.ai", "EleutherAI", "research", 1, "EleutherAI", 0.85, ("research", "opensource")),
    # --- регуляторы: первоисточник по своим же решениям -----------------------
    ("ftc.gov", "FTC", "regulator", 1, "FTC", 0.95, ("policy",)),
    ("ec.europa.eu", "European Commission", "regulator", 1, "EU", 0.95, ("policy",)),
    ("nist.gov", "NIST", "regulator", 1, "NIST", 0.95, ("policy", "security")),
    # --- наука: повод посмотреть, а не подтверждение --------------------------
    ("arxiv.org", "arXiv", "research", 2, "arXiv", 0.70, ("research",)),
    ("news.mit.edu", "MIT News", "research", 2, "MIT", 0.85, ("research", "ai")),
    # --- второй уровень: издания, отвечающие за ошибку ------------------------
    ("theverge.com", "The Verge", "media", 2, "Vox Media", 0.80, ("ai", "llm")),
    ("arstechnica.com", "Ars Technica", "media", 2, "Condé Nast", 0.82, ("ai", "infra")),
    ("wired.com", "WIRED", "media", 2, "Condé Nast", 0.80, ("ai", "policy")),
    (
        "technologyreview.com",
        "MIT Technology Review",
        "media",
        2,
        "MIT",
        0.85,
        ("ai", "research"),
    ),
    ("techcrunch.com", "TechCrunch", "media", 2, "Yahoo", 0.75, ("ai", "llm")),
    ("cnbc.com", "CNBC", "media", 2, "NBCUniversal", 0.80, ("ai", "policy")),
    ("spectrum.ieee.org", "IEEE Spectrum", "media", 2, "IEEE", 0.85, ("robotics", "chips")),
    ("theregister.com", "The Register", "media", 2, "Situation Publishing", 0.75, ("ai", "infra")),
    ("semianalysis.com", "SemiAnalysis", "media", 2, "SemiAnalysis", 0.82, ("chips", "infra")),
    ("404media.co", "404 Media", "media", 2, "404 Media", 0.78, ("ai", "policy")),
    ("scmp.com", "South China Morning Post", "media", 2, "SCMP", 0.75, ("ai", "chips")),
    ("bleepingcomputer.com", "BleepingComputer", "media", 2, "BleepingComputer", 0.80, ("security",)),
    ("krebsonsecurity.com", "Krebs on Security", "media", 2, "Krebs", 0.85, ("security",)),
    # --- третий уровень: профильные, но без редакции такого веса --------------
    ("zdnet.com", "ZDNET", "media", 3, "Ziff Davis", 0.65, ("ai",)),
    ("infoq.com", "InfoQ", "media", 3, "C4Media", 0.70, ("ai", "infra")),
    ("marktechpost.com", "MarkTechPost", "media", 3, "MarkTechPost", 0.55, ("ai", "research")),
    ("syncedreview.com", "Synced", "media", 3, "Synced", 0.60, ("ai", "research")),
    ("aibusiness.com", "AI Business", "media", 3, "Informa", 0.60, ("ai", "policy")),
    ("techxplore.com", "Tech Xplore", "media", 3, "Science X", 0.60, ("ai", "research")),
    ("tomshardware.com", "Tom's Hardware", "media", 3, "Future", 0.65, ("chips",)),
    ("simonwillison.net", "Simon Willison", "media", 3, "Simon Willison", 0.70, ("llm", "agents")),
)

# домен, вид канала, адрес, интервал, раздел
_FEEDS: tuple[tuple[str, str, str, int, str], ...] = (
    ("openai.com", "rss", "https://openai.com/news/rss.xml", _FAST, ""),
    ("anthropic.com", "sitemap", "https://www.anthropic.com/sitemap.xml", _FAST, "/news"),
    ("anthropic.com", "sitemap", "https://www.anthropic.com/sitemap.xml", _FAST, "/research"),
    ("deepmind.google", "rss", "https://deepmind.google/blog/rss.xml", _FAST, ""),
    ("blog.google", "rss", "https://blog.google/technology/ai/rss/", _FAST, ""),
    ("research.google", "rss", "https://research.google/blog/rss/", _NORMAL, ""),
    ("mistral.ai", "rss", "https://mistral.ai/rss.xml", _FAST, ""),
    ("huggingface.co", "rss", "https://huggingface.co/blog/feed.xml", _NORMAL, ""),
    ("blogs.nvidia.com", "rss", "https://blogs.nvidia.com/feed/", _NORMAL, ""),
    ("microsoft.com", "rss", "https://www.microsoft.com/en-us/research/feed/", _NORMAL, ""),
    ("machinelearning.apple.com", "rss", "https://machinelearning.apple.com/rss.xml", _SLOW, ""),
    ("aws.amazon.com", "rss", "https://aws.amazon.com/blogs/machine-learning/feed/", _NORMAL, ""),
    ("engineering.fb.com", "rss", "https://engineering.fb.com/feed/", _NORMAL, ""),
    ("github.blog", "rss", "https://github.blog/feed/", _NORMAL, ""),
    ("qwenlm.github.io", "rss", "https://qwenlm.github.io/blog/index.xml", _NORMAL, ""),
    ("blog.eleuther.ai", "rss", "https://blog.eleuther.ai/index.xml", _SLOW, ""),
    ("ftc.gov", "rss", "https://www.ftc.gov/feeds/press-release.xml", _SLOW, ""),
    ("ec.europa.eu", "rss", "https://digital-strategy.ec.europa.eu/en/rss.xml", _SLOW, ""),
    ("nist.gov", "rss", "https://www.nist.gov/news-events/news/rss.xml", _SLOW, ""),
    ("arxiv.org", "rss", "https://rss.arxiv.org/rss/cs.AI", _SLOW, ""),
    ("arxiv.org", "rss", "https://rss.arxiv.org/rss/cs.CL", _SLOW, ""),
    ("arxiv.org", "rss", "https://rss.arxiv.org/rss/cs.LG", _SLOW, ""),
    ("arxiv.org", "rss", "https://rss.arxiv.org/rss/cs.CV", _SLOW, ""),
    ("arxiv.org", "rss", "https://rss.arxiv.org/rss/cs.RO", _SLOW, ""),
    ("news.mit.edu", "rss", "https://news.mit.edu/rss/topic/artificial-intelligence2", _NORMAL, ""),
    (
        "theverge.com",
        "rss",
        "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
        _NORMAL,
        "",
    ),
    ("arstechnica.com", "rss", "https://arstechnica.com/ai/feed/", _NORMAL, ""),
    ("wired.com", "rss", "https://www.wired.com/feed/tag/ai/latest/rss", _NORMAL, ""),
    ("technologyreview.com", "rss", "https://www.technologyreview.com/feed/", _NORMAL, ""),
    (
        "techcrunch.com",
        "rss",
        "https://techcrunch.com/category/artificial-intelligence/feed/",
        _NORMAL,
        "",
    ),
    ("cnbc.com", "rss", "https://www.cnbc.com/id/19854910/device/rss/rss.html", _NORMAL, ""),
    (
        "spectrum.ieee.org",
        "rss",
        "https://spectrum.ieee.org/feeds/topic/artificial-intelligence.rss",
        _NORMAL,
        "",
    ),
    ("spectrum.ieee.org", "rss", "https://spectrum.ieee.org/feeds/topic/robotics.rss", _SLOW, ""),
    (
        "theregister.com",
        "atom",
        "https://www.theregister.com/software/ai_ml/headlines.atom",
        _NORMAL,
        "",
    ),
    ("semianalysis.com", "rss", "https://www.semianalysis.com/feed", _SLOW, ""),
    ("404media.co", "rss", "https://www.404media.co/rss/", _NORMAL, ""),
    ("scmp.com", "rss", "https://www.scmp.com/rss/36/feed", _NORMAL, ""),
    ("bleepingcomputer.com", "rss", "https://www.bleepingcomputer.com/feed/", _NORMAL, ""),
    ("krebsonsecurity.com", "rss", "https://krebsonsecurity.com/feed/", _SLOW, ""),
    (
        "zdnet.com",
        "rss",
        "https://www.zdnet.com/topic/artificial-intelligence/rss.xml",
        _NORMAL,
        "",
    ),
    ("infoq.com", "rss", "https://feed.infoq.com/ai-ml-data-eng/", _NORMAL, ""),
    ("marktechpost.com", "rss", "https://www.marktechpost.com/feed/", _NORMAL, ""),
    ("syncedreview.com", "rss", "https://syncedreview.com/feed/", _NORMAL, ""),
    ("aibusiness.com", "rss", "https://aibusiness.com/rss.xml", _NORMAL, ""),
    (
        "techxplore.com",
        "rss",
        "https://techxplore.com/rss-feed/machine-learning-ai-news/",
        _NORMAL,
        "",
    ),
    ("tomshardware.com", "rss", "https://www.tomshardware.com/feeds/all", _NORMAL, ""),
    ("simonwillison.net", "atom", "https://simonwillison.net/atom/everything/", _NORMAL, ""),
)


# Описания таблиц для вставки. Перечислены руками, а не взяты из метаданных
# моделей: миграция обязана пережить переименование поля в коде — иначе
# однажды применённая ревизия перестанет применяться на чистой базе.
_SOURCE_TABLE = sa.table(
    "news_sources",
    sa.column("created_at", sa.DateTime(timezone=True)),
    sa.column("updated_at", sa.DateTime(timezone=True)),
    sa.column("id", postgresql.UUID(as_uuid=True)),
    sa.column("domain", sa.String()),
    sa.column("name", sa.String()),
    sa.column("kind", sa.String()),
    sa.column("tier", sa.SmallInteger()),
    sa.column("org", sa.String()),
    sa.column("language", sa.String()),
    sa.column("topics", postgresql.ARRAY(sa.String())),
    sa.column("homepage", sa.String()),
)

_TRUST_TABLE = sa.table(
    "news_source_trust",
    sa.column("created_at", sa.DateTime(timezone=True)),
    sa.column("updated_at", sa.DateTime(timezone=True)),
    sa.column("source_id", postgresql.UUID(as_uuid=True)),
    sa.column("authority", sa.Float()),
    sa.column("accuracy", sa.Float()),
    sa.column("date_reliability", sa.Float()),
)

_FEED_TABLE = sa.table(
    "news_feeds",
    sa.column("created_at", sa.DateTime(timezone=True)),
    sa.column("updated_at", sa.DateTime(timezone=True)),
    sa.column("id", postgresql.UUID(as_uuid=True)),
    sa.column("source_id", postgresql.UUID(as_uuid=True)),
    sa.column("kind", sa.String()),
    sa.column("url", sa.String()),
    sa.column("poll_interval_s", sa.Integer()),
    sa.column("path_prefix", sa.String()),
    sa.column("enabled", sa.Boolean()),
    sa.column("failure_streak", sa.SmallInteger()),
)


def upgrade() -> None:
    """Заводит источники, их доверие и каналы обнаружения."""
    ids = {domain: uuid4() for domain, *_ in _SOURCES}
    # Метки времени проставляются здесь, а не умолчанием базы: `bulk_insert`
    # перечисляет колонки явно, и значения по умолчанию из модели до него не
    # доезжают.
    now = datetime.now(UTC)
    stamps = {"created_at": now, "updated_at": now}

    sources: list[dict[str, Any]] = [
        {
            **stamps,
            "id": ids[domain],
            "domain": domain,
            "name": name,
            "kind": kind,
            "tier": tier,
            "org": org,
            "language": "en",
            "topics": list(topics),
            "homepage": f"https://{domain}/",
        }
        for domain, name, kind, tier, org, _authority, topics in _SOURCES
    ]
    trust: list[dict[str, Any]] = [
        {
            **stamps,
            "source_id": ids[domain],
            "authority": authority,
            # Точность и надёжность дат начинаются с нейтральной половины:
            # заслужить их можно только поведением, а поставить руками значило
            # бы выдать аванс, который потом никто не проверит.
            "accuracy": 0.5,
            "date_reliability": 0.5,
        }
        for domain, _name, _kind, _tier, _org, authority, _topics in _SOURCES
    ]
    feeds: list[dict[str, Any]] = [
        {
            **stamps,
            "id": uuid4(),
            "source_id": ids[domain],
            "kind": kind,
            "url": url,
            "poll_interval_s": interval,
            "path_prefix": prefix,
            "enabled": True,
            "failure_streak": 0,
        }
        for domain, kind, url, interval, prefix in _FEEDS
    ]

    op.bulk_insert(_SOURCE_TABLE, sources)
    op.bulk_insert(_TRUST_TABLE, trust)
    op.bulk_insert(_FEED_TABLE, feeds)


def downgrade() -> None:
    """Убирает посеянные источники вместе с их лентами.

    Каскад по внешнему ключу снимет и доверие, и ленты, и найденных кандидатов:
    без источника они всё равно ничего не значат.
    """
    domains = [domain for domain, *_ in _SOURCES]
    op.execute(
        sa.text("DELETE FROM news_sources WHERE domain = ANY(:domains)").bindparams(
            sa.bindparam("domains", value=domains, type_=sa.ARRAY(sa.String())),
        ),
    )
