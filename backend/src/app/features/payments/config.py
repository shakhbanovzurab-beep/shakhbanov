"""Настройки платёжного слайса: терминал Т-Банка, пределы сумм, чеки, файлы.

Свои настройки живут в слайсе, а не в `core/config.py`: общий файл упёрся в
предел длины, а платежам нужно двадцать полей, о которых остальной сайт
ничего не знает. Читаются они из того же `.env` под теми же плоскими
именами (`TBANK_TERMINAL_KEY`, `PAYMENTS_ENABLED`, …).
"""

from functools import lru_cache
from typing import Final, Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Сети, из которых банк шлёт уведомления (раздел документации об исключениях
# сетевых фильтров): 91.194.226.0/23, 91.218.132–135.0/24, 212.49.24.0/24,
# 212.233.80–83.0/24. Соседние /24 записаны здесь одной сетью.
_BANK_NETWORKS: Final = (
    "91.194.226.0/23",
    "91.218.132.0/22",
    "212.49.24.0/24",
    "212.233.80.0/22",
)

Taxation = Literal["osn", "usn_income", "usn_income_outcome", "esn", "patent"]


class PaymentSettings(BaseSettings):
    """Настройки приёма платежей. Пустой терминал — платежи выключены."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Выключатель — решение, а не следствие наличия ключей: терминал заводят
    # заранее, а принимать деньги начинают, когда готовы оферта и чеки. Пока
    # он выключен, форма и кнопка «Купить» не показываются, а создание
    # платежа отвечает 503. Уведомления и сверка работают всегда: платёж,
    # начатый до выключения, обязан дойти до конца.
    payments_enabled: bool = False
    # Ключ терминала и пароль из кабинета Т-Бизнеса (Магазины → Терминалы).
    # Пароль подписывает каждый запрос и проверяет каждое уведомление — он
    # живёт только здесь и никогда не уходит в браузер. Ключ на DEMO —
    # тестовый терминал: запросы идут на боевой адрес, деньги не списываются.
    tbank_terminal_key: str | None = None
    tbank_password: SecretStr | None = None
    tbank_api_url: str = "https://securepay.tinkoff.ru/v2"
    tbank_timeout_seconds: float = 15.0
    # Второй рубеж после подписи: уведомление из чужой сети отклоняется.
    # Пустой список снимает проверку — только если банк сменил адреса.
    tbank_notification_networks: list[str] = Field(default_factory=lambda: list(_BANK_NETWORKS))
    # Срок жизни ссылки на форму (RedirectDueDate). Час — с запасом на
    # 3-D Secure; по умолчанию банк держит ссылку сутки, и брошенный утром
    # заказ висел бы «в ожидании» до следующего утра.
    payments_link_ttl_minutes: int = Field(default=60, ge=5, le=1440)
    # Пределы пожертвования, ₽. Нижний отсекает проверку краденых карт
    # копеечными платежами, верхний — ошибку в лишний ноль.
    donation_min_rub: int = Field(default=50, ge=1)
    donation_max_rub: int = Field(default=300_000, ge=1)

    # Чеки 54-ФЗ. Пусто — чек не передаётся (касса к терминалу не
    # подключена). С подключённой кассой банк требует `Receipt` в каждом
    # платеже. Признаки предмета расчёта и ставка — решение бухгалтера.
    payments_receipt_taxation: Taxation | None = None
    payments_receipt_tax: str = "none"
    payments_receipt_ffd: Literal["1.05", "1.2"] = "1.2"
    payments_receipt_object_donation: str = "payment"
    payments_receipt_object_product: str = "intellectual_activity"

    # Закрытая корзина для файлов материалов: без публичного адреса и CDN.
    # Покупатель получает подписанную ссылку на `download_presign_seconds`.
    s3_private_bucket: str | None = None
    # Свои ключи и адрес закрытой корзины. Пусто — ключи общей корзины медиа
    # (`S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_ENDPOINT_URL`).
    s3_private_endpoint_url: str | None = None
    s3_private_region: str = "ru-1"
    s3_private_access_key: SecretStr | None = None
    s3_private_secret_key: SecretStr | None = None
    product_file_max_mb: int = Field(default=200, ge=1)
    # Срок ссылки на скачивание из письма. В кабинете ссылка выписывается
    # заново при каждом нажатии.
    download_link_ttl_hours: int = Field(default=72, ge=1)
    download_presign_seconds: int = Field(default=120, ge=30, le=3600)

    @property
    def configured(self) -> bool:
        """Есть ли у сервера всё, чтобы говорить с банком."""
        return bool(self.tbank_terminal_key and self.tbank_password)

    @property
    def accepting(self) -> bool:
        """Принимаются ли новые платежи прямо сейчас."""
        return self.payments_enabled and self.configured

    @property
    def is_demo(self) -> bool:
        """Тестовый терминал: деньги не списываются."""
        return bool(self.tbank_terminal_key and self.tbank_terminal_key.endswith("DEMO"))

    def password(self) -> str:
        """Пароль терминала; вызывается только там, где без него не обойтись."""
        if self.tbank_password is None:
            raise RuntimeError("TBANK_PASSWORD не задан")
        return self.tbank_password.get_secret_value()

    @model_validator(mode="after")
    def _refuse_half_configured(self) -> Self:
        """Включённые платежи без ключей — ошибка конфигурации, а не тишина.

        Иначе выключатель «включён», кнопка «Купить» видна, а каждый платёж
        падает на первом запросе к банку — и узнают об этом от покупателя.
        """
        if self.donation_min_rub > self.donation_max_rub:
            raise ValueError("DONATION_MIN_RUB больше DONATION_MAX_RUB")
        if self.payments_enabled and not self.configured:
            raise ValueError("PAYMENTS_ENABLED=true без TBANK_TERMINAL_KEY и TBANK_PASSWORD")
        return self


@lru_cache(maxsize=1)
def get_payment_settings() -> PaymentSettings:
    """Настройки читаются один раз за процесс."""
    return PaymentSettings()


payment_settings = get_payment_settings()
