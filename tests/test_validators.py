"""Testes unitários das validações de cadastro."""

from __future__ import annotations

from datetime import date, time

import pytest

from app.schemas.common import (
    format_cents_for_input,
    format_cpf,
    format_phone,
    mask_to_weekdays,
    normalize_cep,
    normalize_cpf,
    normalize_email,
    normalize_phone,
    normalize_state,
    parse_date,
    parse_money_to_cents,
    parse_optional_int,
    parse_time,
    weekdays_to_mask,
)


def make_cpf(base: str) -> str:
    digits = [int(char) for char in base]
    for position in (9, 10):
        total = sum(digits[index] * (position + 1 - index) for index in range(position))
        check = (total * 10) % 11
        digits.append(0 if check == 10 else check)
    return "".join(str(value) for value in digits)


def test_cpf_accepts_valid_and_formats():
    cpf = make_cpf("123456789")
    normalized = normalize_cpf(f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}")
    assert normalized == cpf
    assert format_cpf(normalized) == f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"


def test_cpf_rejects_invalid_or_repeated():
    with pytest.raises(ValueError, match="CPF inválido"):
        normalize_cpf("111.111.111-11")
    with pytest.raises(ValueError, match="CPF inválido"):
        normalize_cpf("123.456.789-00")
    with pytest.raises(ValueError, match="11 dígitos"):
        normalize_cpf("123")
    assert normalize_cpf("") is None


def test_phone_and_cep_normalization():
    assert normalize_phone("(11) 98888-7777") == "11988887777"
    assert normalize_phone("") is None
    with pytest.raises(ValueError, match="Telefone inválido"):
        normalize_phone("1234")
    assert normalize_cep("01001-000") == "01001000"
    with pytest.raises(ValueError, match="CEP inválido"):
        normalize_cep("123")
    assert format_phone("11988887777") == "(11) 98888-7777"


def test_email_state_and_name():
    assert normalize_email("  MARIA@Example.COM ") == "maria@example.com"
    with pytest.raises(ValueError, match="E-mail inválido"):
        normalize_email("sem-arroba")
    assert normalize_state("sp") == "SP"
    with pytest.raises(ValueError, match="UF inválida"):
        normalize_state("XX")


def test_dates_accept_brazilian_and_iso():
    assert parse_date("12/04/1985") == date(1985, 4, 12)
    assert parse_date("1985-04-12") == date(1985, 4, 12)
    assert parse_date("") is None
    with pytest.raises(ValueError, match="Data inválida"):
        parse_date("31/02/2020")
    with pytest.raises(ValueError, match="Informe a data"):
        parse_date("", required=True)

def test_times_and_weekdays():
    assert parse_time("18:30", label="início") == time(18, 30)
    with pytest.raises(ValueError, match="Horário"):
        parse_time("25:00", label="início")
    mask = weekdays_to_mask(["1", "3", "5"])
    assert mask == 1 + 4 + 16
    assert mask_to_weekdays(mask) == [1, 3, 5]
    with pytest.raises(ValueError, match="pelo menos um dia"):
        weekdays_to_mask([])
    with pytest.raises(ValueError, match="Dia da semana"):
        weekdays_to_mask(["9"])


def test_money_is_stored_in_integer_cents():
    assert parse_money_to_cents("R$ 1.234,56") == 123456
    assert parse_money_to_cents("350") == 35000
    assert parse_money_to_cents("350,5") == 35050
    assert parse_money_to_cents("") == 0
    assert parse_money_to_cents("0,01") == 1
    with pytest.raises(ValueError, match="negativo"):
        parse_money_to_cents("-10,00")
    with pytest.raises(ValueError, match="inválido"):
        parse_money_to_cents("abc")
    assert format_cents_for_input(35000) == "350,00"
    assert format_cents_for_input(0) == "0,00"


def test_optional_integers():
    assert parse_optional_int("40", label="Carga horária", minimum=0) == 40
    assert parse_optional_int("", label="Carga horária") is None
    with pytest.raises(ValueError, match="maior ou igual"):
        parse_optional_int("-1", label="Carga horária", minimum=0)
    with pytest.raises(ValueError, match="Informe"):
        parse_optional_int("", label="Capacidade", required=True)
