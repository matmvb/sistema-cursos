"""Utilitários compartilhados pelos testes."""

from __future__ import annotations

import re


def extract_hidden_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert match, "token CSRF não encontrado no formulário"
    return match.group(1)


def extract_meta_csrf(html: str) -> str:
    match = re.search(r'name="csrf-token"\s+content="([^"]+)"', html)
    assert match, "token CSRF não encontrado no meta"
    return match.group(1)
