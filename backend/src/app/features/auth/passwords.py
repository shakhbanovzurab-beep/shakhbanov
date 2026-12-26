"""Требования к паролю — общие для формы и для API.

Индикатор в браузере считает те же четыре правила, но верить ему нельзя:
форму можно обойти, поэтому проверка повторяется здесь. Формулировки правил
совпадают со списком под полем ввода — читатель видит одно и то же и в форме,
и в ответе сервера.
"""

from typing import Final

MIN_LENGTH: Final = 8
MAX_LENGTH: Final = 128

# Пары «код правила → как оно звучит в сообщении об ошибке». Порядок тот же,
# что и в списке под полем пароля.
RULES: Final[tuple[tuple[str, str], ...]] = (
    ("length", f"не меньше {MIN_LENGTH} символов"),
    ("case", "строчные и прописные буквы"),
    ("digit", "хотя бы одна цифра"),
    ("symbol", "хотя бы один спецсимвол"),
)


def _has_case_mix(password: str) -> bool:
    """И строчные, и прописные буквы — в любом алфавите, не только латинском."""
    return any(char.islower() for char in password) and any(
        char.isupper() for char in password
    )


def failed_rules(password: str) -> list[str]:
    """Возвращает коды невыполненных правил; пустой список — пароль подходит."""
    checks: dict[str, bool] = {
        "length": len(password) >= MIN_LENGTH,
        "case": _has_case_mix(password),
        "digit": any(char.isdigit() for char in password),
        # Спецсимвол — всё, что не буква, не цифра и не пробел: так правило
        # не привязано к конкретной раскладке.
        "symbol": any(not char.isalnum() and not char.isspace() for char in password),
    }
    return [code for code, passed in checks.items() if not passed]


def ensure_strong(password: str) -> str:
    """Валидатор Pydantic: слабый пароль отвергается с перечнем недостающего."""
    failures = failed_rules(password)
    if not failures:
        return password

    titles = dict(RULES)
    missing = ", ".join(titles[code] for code in failures)
    message = f"Пароль слишком простой. Нужно: {missing}"
    raise ValueError(message)
