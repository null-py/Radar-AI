import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit


def instant(value):
    if not isinstance(value, str) or "T" not in value:
        raise ValueError("Indique fecha y hora ISO 8601 con desplazamiento UTC")
    result = datetime.fromisoformat(value)
    if result.utcoffset() is None:
        raise ValueError("Falta el desplazamiento UTC")
    return result


def label(value):
    return isinstance(value, str) and bool(value.strip())


def matches(value, expected):
    return label(value) and " ".join(value.casefold().split()) == " ".join(expected.casefold().split())


def web_url(value):
    if not label(value) or any(char.isspace() for char in value):
        return False
    try:
        parsed = urlsplit(value)
        return parsed.scheme == "https" and bool(parsed.hostname) and parsed.username is None
    except ValueError:
        return False


def amount(value):
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("Importe inválido") from exc
    if not result.is_finite() or result < 0:
        raise ValueError("Importe inválido")
    return result


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", value) is not None
