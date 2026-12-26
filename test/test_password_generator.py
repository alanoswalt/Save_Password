import string

import pytest

from encryption.password_generator import (
    SYMBOLS,
    evaluate_password_strength,
    generate_password,
)


@pytest.mark.encode_decode
def test_generate_password_defaults_and_character_classes():
    password = generate_password()

    assert len(password) == 16
    assert any(ch in string.ascii_uppercase for ch in password)
    assert any(ch in string.ascii_lowercase for ch in password)
    assert any(ch in string.digits for ch in password)
    assert any(ch in SYMBOLS for ch in password)


@pytest.mark.encode_decode
def test_generate_password_respects_selected_options():
    digits_only = generate_password(
        length=12,
        use_upper=False,
        use_lower=False,
        use_digits=True,
        use_symbols=False,
    )
    assert len(digits_only) == 12
    assert digits_only.isdigit()

    letters_only = generate_password(
        length=24,
        use_upper=True,
        use_lower=True,
        use_digits=False,
        use_symbols=False,
    )
    assert len(letters_only) == 24
    assert any(ch.isupper() for ch in letters_only)
    assert any(ch.islower() for ch in letters_only)
    assert not any(ch.isdigit() or ch in SYMBOLS for ch in letters_only)


@pytest.mark.encode_decode
@pytest.mark.parametrize(
    "kwargs",
    [
        {"length": 3},
        {"length": 129},
        {"length": True},
        {"use_upper": False, "use_lower": False, "use_digits": False, "use_symbols": False},
    ],
)
def test_generate_password_rejects_invalid_inputs(kwargs):
    with pytest.raises(ValueError):
        generate_password(**kwargs)


@pytest.mark.encode_decode
def test_evaluate_password_strength_levels():
    assert evaluate_password_strength("") == ("", "")
    assert evaluate_password_strength("short")[0] == "weak"
    assert evaluate_password_strength("lowercaseonly")[0] == "fair"
    assert evaluate_password_strength("Abcdef12")[0] == "good"
    assert evaluate_password_strength("Abcdef12!@#$")[0] == "strong"
