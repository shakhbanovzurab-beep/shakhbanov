"""Промышленная SEO-выдача: sitemap, RSS и robots. IndexNow — `seo.indexnow`."""


# Модуль только строит XML и никогда его не разбирает, поэтому класс атак,
# от которого защищает defusedxml (XXE, billion laughs), здесь недостижим.

from app.core.config import settings
from app.features.seo.feeds import Feeds
from app.features.seo.sitemap import SitemapBuilder


class SeoService(SitemapBuilder, Feeds):
    """Собирает всё, что поисковые и AI-краулеры читают машинно."""

    def robots(self) -> str:
        """robots.txt с явным доступом для AI-краулеров и ссылкой на sitemap.

        Решение принимает `indexing_allowed`, а не `is_production`: тестовый
        стенд работает с ENVIRONMENT=production ради продовых режимов ошибок и
        логирования, но индексироваться не должен. Умолчание запрещающее —
        забытая настройка оставляет хост вне индекса, а не наоборот.
        """
        if not settings.indexing_allowed:
            return "User-agent: *\nDisallow: /\n"
        return "\n".join(
            [
                "User-agent: *",
                "Allow: /",
                "Disallow: /account",
                "Disallow: /admin",
                "Disallow: /api/",
                "",
                # AI-краулеры пускаем осознанно: цитирование в AI-выдаче — канал трафика.
                "User-agent: GPTBot",
                "Allow: /",
                "",
                "User-agent: PerplexityBot",
                "Allow: /",
                "",
                "User-agent: ClaudeBot",
                "Allow: /",
                "",
                "User-agent: Google-Extended",
                "Allow: /",
                "",
                # Метки рекламных кампаний не меняют страницу. Без этой строки
                # Яндекс считает каждый такой адрес отдельным документом и
                # размывает по ним показатели одной и той же статьи.
                "User-agent: Yandex",
                "Allow: /",
                "Clean-param: utm_source&utm_medium&utm_campaign&utm_term&utm_content&yclid&gclid",
                "",
                f"Sitemap: {settings.site_url}/sitemap.xml",
                "",
            ],
        )
