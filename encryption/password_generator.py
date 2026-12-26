"""Cryptographically strong password generation helpers."""

from __future__ import annotations

import secrets
import string

SYMBOLS = "!@#$%^&*()-_=+[]{}:;,.?/"
_SYSTEM_RANDOM = secrets.SystemRandom()


def generate_password(
    length: int = 16,
    use_upper: bool = True,
    use_lower: bool = True,
    use_digits: bool = True,
    use_symbols: bool = True,
) -> str:
    """Generate a random password guaranteeing one character per enabled class."""
    if not isinstance(length, int) or isinstance(length, bool):
        raise ValueError("Password length must be an integer.")
    if length < 4 or length > 128:
        raise ValueError("Password length must be between 4 and 128 characters.")

    groups: list[str] = []
    if use_upper:
        groups.append(string.ascii_uppercase)
    if use_lower:
        groups.append(string.ascii_lowercase)
    if use_digits:
        groups.append(string.digits)
    if use_symbols:
        groups.append(SYMBOLS)

    if not groups:
        raise ValueError("Select at least one character type.")
    if length < len(groups):
        raise ValueError(
            f"Password length must be at least {len(groups)} for the selected types."
        )

    pool = "".join(groups)
    chars = [secrets.choice(group) for group in groups]
    chars.extend(secrets.choice(pool) for _ in range(length - len(groups)))
    _SYSTEM_RANDOM.shuffle(chars)
    return "".join(chars)


def evaluate_password_strength(password: str) -> tuple[str, str]:
    """Return ``(level, message)`` feedback for a candidate master password."""
    if not password:
        return "", ""
    if len(password) < 8:
        return "weak", "Weak — use at least 8 characters"

    classes = sum(
        (
            any(ch.isupper() for ch in password),
            any(ch.islower() for ch in password),
            any(ch.isdigit() for ch in password),
            any(not ch.isalnum() for ch in password),
        )
    )
    if (len(password) >= 12 and classes >= 3) or (
        len(password) >= 10 and classes == 4
    ):
        return "strong", "Strong master password"
    if len(password) >= 8 and classes >= 3:
        return "good", "Good — 12+ characters is even stronger"
    return "fair", "Fair — mix upper, lower, numbers, or symbols"
