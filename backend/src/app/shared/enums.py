"""Перечисления, общие для нескольких слайсов."""

from enum import StrEnum


class Locale(StrEnum):
    """Языки контента и интерфейса."""

    RU = "ru"
    EN = "en"


class UserRole(StrEnum):
    """Роль определяет доступ к админке и модерации.

    Ролей четыре, а не три. Прежде «автор» и «администратор» отличались только
    двумя эндпоинтами настроек: автор мог править и снимать с публикации любую
    чужую статью, видел очередь модерации всего сайта и расход на модель в
    долларах. Между «пишет своё» и «отвечает за выпуск» появился редактор.
    """

    READER = "reader"
    AUTHOR = "author"
    EDITOR = "editor"
    ADMIN = "admin"


class Theme(StrEnum):
    """Предпочитаемая тема оформления."""

    LIGHT = "light"
    DARK = "dark"
    SYSTEM = "system"


class PostStatus(StrEnum):
    """Жизненный цикл материала."""

    DRAFT = "draft"
    SCHEDULED = "scheduled"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class ModerationStatus(StrEnum):
    """Состояние комментария в очереди премодерации."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    SPAM = "spam"


class DeviceType(StrEnum):
    """Тип устройства — признак для RecSys и аналитики."""

    DESKTOP = "desktop"
    MOBILE = "mobile"
    TABLET = "tablet"
    BOT = "bot"
    UNKNOWN = "unknown"


class EventType(StrEnum):
    """Поведенческие события — топливо для two-tower модели."""

    POST_IMPRESSION = "post_impression"
    POST_VIEW = "post_view"
    POST_SCROLL = "post_scroll"
    POST_READ_COMPLETE = "post_read_complete"
    POST_FAVORITE = "post_favorite"
    POST_UNFAVORITE = "post_unfavorite"
    POST_REACTION = "post_reaction"
    POST_SHARE = "post_share"
    NOTE_CREATED = "note_created"
    COMMENT_CREATED = "comment_created"
    COMMENT_VOTED = "comment_voted"
    SEARCH_QUERY = "search_query"
    REC_CLICK = "rec_click"
    LEO_ASK = "leo_ask"
    LEO_CITATION_CLICK = "leo_citation_click"


class RecSurface(StrEnum):
    """Поверхности, на которых показывается рекомендательная выдача."""

    HOME_CAROUSEL = "home_carousel"
    ARTICLE_FOOTER = "article_footer"
    SIDEBAR = "sidebar"
    SEARCH_IDLE = "search_idle"
    EMPTY_RESULTS = "empty_results"


class ColdStartStrategy(StrEnum):
    """Чем наполнять выдачу, пока о пользователе ничего не известно."""

    POPULAR = "popular"
    FRESH = "fresh"
    EDITORS_PICKS = "picks"


class NotificationKind(StrEnum):
    """Типы уведомлений в кабинете."""

    COMMENT_REPLY = "comment_reply"
    COMMENT_LIKE = "comment_like"
    # Решение модератора по своему комментарию. Без него отклонённая реплика
    # просто исчезала со страницы, и автор не узнавал ни что произошло, ни
    # почему: со стороны это выглядело как потеря текста сайтом.
    COMMENT_STATUS = "comment_status"
    # Реакция читателя на материал — его автору. Одна на читателя и материал:
    # второй смайл того же человека не звонит второй раз.
    POST_REACTION = "post_reaction"
    NEW_POST_IN_SERIES = "new_post_in_series"
    # Вышла новая статья. Создаётся один раз на читателя и материал, и только в
    # первые сутки после выхода: правка старой статьи не будит никого.
    NEW_POST = "new_post"
    LEO_DIGEST = "leo_digest"
    # Событие безопасности: смена почты, смена пароля, завершение сессий.
    # Читатель должен видеть их и там, куда смотрит каждый день, а не только
    # в почтовом ящике.
    ACCOUNT = "account"


class PushCategory(StrEnum):
    """Категория push-уведомления: читатель включает и выключает их по отдельности.

    Категорий меньше, чем видов уведомлений: голос за реплику и реакция на
    материал для читателя — одно и то же «мне ответили смайлом», и два
    тумблера там, где решение одно, только мешают.
    """

    REPLIES = "replies"
    REACTIONS = "reactions"
    POSTS = "posts"
    ACCOUNT = "account"


class PushStatus(StrEnum):
    """Судьба одной доставки push-уведомления на одно устройство."""

    PENDING = "pending"
    SENT = "sent"
    # Служба доставки отказала окончательно или попытки кончились.
    FAILED = "failed"
    # Не отправлялось намеренно: прочитано на сайте раньше, устарело,
    # категория выключена или исчерпан часовой предел устройства.
    SKIPPED = "skipped"


class AudioStatus(StrEnum):
    """Состояние озвучки языковой версии материала.

    `STALE` отличается от `FAILED` тем, что файл цел и лежит на месте — устарел
    текст под ним. Слушать такую озвучку нельзя: правка добавляет и убирает
    предложения, номера сдвигаются, и подсветка встала бы не на ту фразу, а
    щелчок по абзацу перемотал бы мимо. Поэтому она снимается с показа до
    пересборки, а не отдаётся читателю «почти верной».
    """

    PENDING = "pending"
    RUNNING = "running"
    READY = "ready"
    STALE = "stale"
    FAILED = "failed"


class NewsCandidateState(StrEnum):
    """Судьба найденной ссылки.

    `FILTERED` и `REJECTED` различаются не силой отказа, а его ценой. Первое —
    это дешёвый детерминированный отсев: чужая тема, мёртвый источник, точный
    дубль. Второе — отказ после того, как на кандидата уже потратили модель.
    Разделены они затем, что отношение одного к другому и есть мера того,
    насколько хорошо работают дешёвые фильтры.

    `FAILED` — тоже не отказ: страницу не удалось прочитать. Издатель закрыл
    её правилами, сервер не ответил, в разметке не оказалось текста. Смешать
    это с отказом по существу значило бы записать сбой сети в редакционное
    решение.
    """

    NEW = "new"
    FETCHED = "fetched"
    FILTERED = "filtered"
    CLUSTERED = "clustered"
    REJECTED = "rejected"
    FAILED = "failed"


class NewsEventState(StrEnum):
    """Состояние события, о котором пишут.

    `TRACKING` — не «в очереди», а «ждём подтверждений»: событие, о котором
    сказал один источник, ещё не новость. Из этого состояния выходят либо в
    работу, либо в отказ по истечении срока.
    """

    TRACKING = "tracking"
    READY = "ready"
    WRITING = "writing"
    PUBLISHED = "published"
    UPDATING = "updating"
    HELD = "held"
    REJECTED = "rejected"


class SourceKind(StrEnum):
    """Чем источник является, а не насколько ему доверяют.

    Уровень доверия — отдельное число и меняется со временем; вид источника
    постоянен и решает другое: официальный блог компании может быть
    первоисточником новости о себе, а издание — нет, каким бы авторитетным
    оно ни было.
    """

    OFFICIAL = "official"
    WIRE = "wire"
    MEDIA = "media"
    RESEARCH = "research"
    CODE = "code"
    REGULATOR = "regulator"


class FeedKind(StrEnum):
    """Способ обнаружения, а не содержимое канала."""

    RSS = "rss"
    ATOM = "atom"
    JSON = "json"
    API = "api"
    SITEMAP = "sitemap"


class NewsEventKind(StrEnum):
    """Род события — то, что решает форму статьи и вес новости.

    Определяется дешёвой моделью на триаже, а не угадывается по словам: «Х
    выпустил модель» и «Х прокомментировал выпуск модели» отличаются не
    лексикой, а тем, произошло ли что-нибудь.

    `NOT_NEWS` — не ошибка разбора, а полноправный ответ: обзор, мнение,
    подборка и реклама конференции доходят до этого шага регулярно, и назвать
    их прямо честнее, чем вычитать из отсутствия других признаков.
    """

    LAUNCH = "launch"
    RESEARCH = "research"
    FUNDING = "funding"
    POLICY = "policy"
    INCIDENT = "incident"
    PARTNERSHIP = "partnership"
    PERSONNEL = "personnel"
    RUMOR = "rumor"
    NOT_NEWS = "not_news"


class NewsDecision(StrEnum):
    """Что решено с событием — и запись об этом навсегда.

    `UPDATE` существует затем, чтобы развитие истории не порождало вторую
    статью: одно событие — один материал, а новые факты дописываются в него.
    Без этого решения система начинает плодить конкурирующие страницы об одном
    и том же, что хуже и для читателя, и для выдачи.
    """

    PUBLISH = "publish"
    HOLD = "hold"
    UPDATE = "update"
    REJECT = "reject"


class NewsEntityKind(StrEnum):
    """Чем является упомянутое имя."""

    ORG = "org"
    PRODUCT = "product"
    PERSON = "person"
    MODEL = "model"
    CHIP = "chip"
    COUNTRY = "country"


class NewsClaimKind(StrEnum):
    """Что именно утверждается — от этого зависит, чем проверять.

    Разделение не академическое. Цитата проверяется поиском подстроки, число —
    сравнением значения с единицей, а причинное утверждение не проверяется
    вовсе: «это приведёт к падению цен» — суждение, а не факт, и подтвердить
    его нечем ни человеку, ни машине.
    """

    NUMBER = "number"
    DATE = "date"
    QUOTE = "quote"
    ENTITY = "entity"
    SPEC = "spec"
    ATTRIBUTION = "attribution"
    CAUSAL = "causal"


class NewsClaimStatus(StrEnum):
    """Чем закончилась сверка утверждения.

    `UNSUPPORTED` и `CONFLICTING` — разные беды. Первое значит, что в
    доказательствах этого нет; такое утверждение удаляется. Второе значит, что
    в доказательствах сказано иное, и это немедленный отказ: текст спорит с
    источником, на который ссылается.
    """

    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    CONFLICTING = "conflicting"
    REMOVED = "removed"
    UNCHECKABLE = "uncheckable"


class NewsDraftState(StrEnum):
    """Судьба черновика."""

    WRITING = "writing"
    CHECKING = "checking"
    REVISING = "revising"
    READY = "ready"
    FAILED = "failed"
