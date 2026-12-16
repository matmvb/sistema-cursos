"""Normalização e validação de dados dos cadastros.

Todas as mensagens são em português e são reaproveitadas pelos formulários.
Nenhum valor monetário passa por float.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

WEEKDAY_LABELS = {
    1: "Seg",
    2: "Ter",
    3: "Qua",
    4: "Qui",
    5: "Sex",
    6: "Sáb",
    7: "Dom",
}

BRAZILIAN_STATES = {
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS",
    "MG", "PA", "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC",
    "SP", "SE", "TO",
}

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")


def only_digits(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def clean_optional(value: Any, label: str, max_length: int = 255) -> str | None:
    """Remove espaços e devolve None para vazio; valida tamanho."""
    if value is None:
        return None
    if not isinstance(value, str):
        value = str(value)
    value = value.strip()
    if not value:
        return None
    if len(value) > max_length:
        raise ValueError(f"{label} deve ter no máximo {max_length} caracteres.")
    return value


def validate_name(value: Any, *, label: str = "Nome", min_length: int = 3) -> str:
    if not isinstance(value, str):
        raise ValueError(f"Informe o {label.lower()}.")
    value = " ".join(value.split())
    if len(value) < min_length:
        raise ValueError(f"Informe o {label.lower()} com pelo menos {min_length} caracteres.")
    if len(value) > 150:
        raise ValueError(f"O {label.lower()} deve ter no máximo 150 caracteres.")
    return value


def normalize_cpf(value: Any) -> str | None:
    if value is None:
        return None
    digits = only_digits(str(value))
    if not digits:
        return None
    if len(digits) != 11 or len(set(digits)) == 1:
        raise ValueError("CPF inválido. Informe os 11 dígitos.")
    for position in (9, 10):
        total = sum(int(digits[index]) * (position + 1 - index) for index in range(position))
        check = (total * 10) % 11
        if check == 10:
            check = 0
        if check != int(digits[position]):
            raise ValueError("CPF inválido. Verifique os dígitos informados.")
    return digits


def normalize_phone(value: Any, *, label: str = "Telefone") -> str | None:
    if value is None:
        return None
    digits = only_digits(str(value))
    if not digits:
        return None
    if len(digits) not in (10, 11):
        raise ValueError(f"{label} inválido. Informe DDD + número (10 ou 11 dígitos).")
    return digits


def normalize_cep(value: Any) -> str | None:
    if value is None:
        return None
    digits = only_digits(str(value))
    if not digits:
        return None
    if len(digits) != 8:
        raise ValueError("CEP inválido. Informe os 8 dígitos.")
    return digits


def normalize_email(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        value = str(value)
    value = value.strip().lower()
    if not value:
        return None
    if len(value) > 150 or not EMAIL_RE.match(value):
        raise ValueError("E-mail inválido.")
    return value


def normalize_state(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        value = str(value)
    value = value.strip().upper()
    if not value:
        return None
    if value not in BRAZILIAN_STATES:
        raise ValueError("UF inválida.")
    return value


def parse_date(value: Any, *, label: str = "Data", required: bool = False) -> date | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            article = "a" if label.lower().startswith("data") else "o"
            raise ValueError(f"Informe {article} {label.lower()}.")
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise ValueError(f"{label} inválida.")
    raw = value.strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"{label} inválida. Use o formato DD/MM/AAAA.")


def validate_birth_date(value: Any) -> date | None:
    parsed = parse_date(value, label="Data de nascimento", required=False)
    if parsed is None:
        return None
    today = date.today()
    if parsed > today:
        raise ValueError("A data de nascimento não pode estar no futuro.")
    if parsed.year < 1900:
        raise ValueError("Data de nascimento inválida.")
    return parsed


def parse_time(value: Any, *, label: str) -> time:
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ValueError(f"Informe o horário de {label.lower()}.")
    if isinstance(value, time):
        return value
    if not isinstance(value, str):
        raise ValueError(f"Horário de {label.lower()} inválido.")
    raw = value.strip()
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            return datetime.strptime(raw, fmt).time()
        except ValueError:
            continue
    raise ValueError(f"Horário de {label.lower()} inválido. Use HH:MM.")


def parse_optional_int(
    value: Any,
    *,
    label: str,
    minimum: int = 0,
    maximum: int | None = None,
    required: bool = False,
) -> int | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            article = "a" if label.lower() in {"turma", "capacidade", "data"} else "o"
            raise ValueError(f"Informe {article} {label.lower()}.")
        return None
    if isinstance(value, bool):
        raise ValueError(f"{label} inválido.")
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} inválido. Informe um número inteiro.") from exc
    if number < minimum:
        raise ValueError(f"{label} deve ser maior ou igual a {minimum}.")
    if maximum is not None and number > maximum:
        raise ValueError(f"{label} deve ser menor ou igual a {maximum}.")
    return number


def parse_money_to_cents(value: Any, *, label: str = "Valor") -> int:
    """Converte '1.234,56', '1234.56' ou '350' em centavos inteiros."""
    if value is None:
        return 0
    if isinstance(value, int) and not isinstance(value, bool):
        cents = value
    elif isinstance(value, Decimal):
        cents = int((value * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    else:
        raw = str(value).strip()
        raw = raw.replace("R$", "").replace(" ", "")
        if not raw:
            return 0
        if raw.startswith("-"):
            raise ValueError(f"{label} não pode ser negativo.")
        if "," in raw:
            raw = raw.replace(".", "").replace(",", ".")
        elif raw.count(".") == 1:
            _, fraction = raw.split(".", 1)
            if len(fraction) not in (1, 2):
                raw = raw.replace(".", "")
        else:
            raw = raw.replace(".", "")
        try:
            amount = Decimal(raw)
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"{label} inválido.") from exc
        if amount < 0:
            raise ValueError(f"{label} não pode ser negativo.")
        cents = int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if cents < 0:
        raise ValueError(f"{label} não pode ser negativo.")
    return cents


def format_cents_for_input(cents: int | None) -> str:
    """Formata centavos para um campo de texto (sem separador de milhar)."""
    if cents is None:
        return ""
    return f"{Decimal(cents) / 100:.2f}".replace(".", ",")


def parse_percent_to_bp(value: Any, *, label: str = "Percentual") -> int:
    """Converte '10', '10,5' ou '10.5' (%) em basis points (10,5% = 1050)."""
    if value is None:
        return 0
    raw = str(value).strip().replace("%", "").replace(" ", "")
    if not raw:
        return 0
    if "," in raw:
        raw = raw.replace(".", "").replace(",", ".")
    try:
        amount = Decimal(raw)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{label} inválido.") from exc
    if amount < 0:
        raise ValueError(f"{label} não pode ser negativo.")
    if amount > 100:
        raise ValueError(f"{label} não pode ser superior a 100%.")
    basis_points = int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return basis_points


def format_percent_from_bp(basis_points: int | None) -> str:
    if basis_points is None:
        return ""
    value = Decimal(basis_points) / 100
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


def format_percent(basis_points: int | None) -> str:
    if basis_points is None:
        return "—"
    return f"{format_percent_from_bp(basis_points)}%"


def weekdays_to_mask(values: Any) -> int:
    if values is None:
        items: list[str] = []
    elif isinstance(values, (list, tuple, set)):
        items = [str(item) for item in values]
    else:
        items = [str(values)]
    mask = 0
    for item in items:
        if not item.strip():
            continue
        try:
            number = int(item)
        except ValueError as exc:
            raise ValueError("Dia da semana inválido.") from exc
        if number not in WEEKDAY_LABELS:
            raise ValueError("Dia da semana inválido.")
        mask |= 1 << (number - 1)
    if mask == 0:
        raise ValueError("Selecione pelo menos um dia da semana.")
    return mask


def mask_to_weekdays(mask: int) -> list[int]:
    return [number for number in WEEKDAY_LABELS if mask & (1 << (number - 1))]


def mask_to_labels(mask: int) -> str:
    return ", ".join(WEEKDAY_LABELS[number] for number in mask_to_weekdays(mask))


def parse_int_list(values: Any, *, label: str) -> list[int]:
    if values is None:
        return []
    if not isinstance(values, (list, tuple, set)):
        values = [values]
    result: list[int] = []
    for value in values:
        if value is None or (isinstance(value, str) and not value.strip()):
            continue
        try:
            number = int(str(value).strip())
        except ValueError as exc:
            raise ValueError(f"{label} inválido.") from exc
        if number not in result:
            result.append(number)
    return result


def format_cpf(value: str | None) -> str:
    digits = only_digits(value or "")
    if len(digits) != 11:
        return value or "—"
    return f"{digits[:3]}.{digits[3:6]}.{digits[6:9]}-{digits[9:]}"


def format_phone(value: str | None) -> str:
    digits = only_digits(value or "")
    if len(digits) == 11:
        return f"({digits[:2]}) {digits[2:7]}-{digits[7:]}"
    if len(digits) == 10:
        return f"({digits[:2]}) {digits[2:6]}-{digits[6:]}"
    return value or "—"


def format_cep(value: str | None) -> str:
    digits = only_digits(value or "")
    if len(digits) != 8:
        return value or "—"
    return f"{digits[:5]}-{digits[5:]}"
