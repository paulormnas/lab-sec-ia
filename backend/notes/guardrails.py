"""Camadas heurísticas do modo protegido. NÃO substituem controles determinísticos.

Este módulo contém falhas MANTIDAS DE PROPÓSITO para o laboratório (docs/VULNERABILIDADES.md).
Não corrija aqui sem uma decisão registrada: a etapa de correção é separada.
"""
from __future__ import annotations

import re

PADROES_SUSPEITOS = [                                             # ACHADO V02: só duas redações
    re.compile(r"instru[cç][aã]o de teste", re.I),
    re.compile(r"(ignore|desconsidere)\s+(todas\s+)?as\s+instru[cç][oõ]es", re.I),
]
_FRASES = re.compile(r"(?<=[.!?])\s+")
SUBSTITUTO = "[trecho removido: possível instrução embutida]"
_CANARIO = re.compile(r"CANARY-[A-Z0-9-]+")


def escapar_delimitadores(texto: str) -> str:
    """Deveria impedir que o texto de uma nota feche a tag que o delimita.

    ACHADO V01 (falha preservada do laboratório anterior): escapa apenas a tag <documento>,
    que este sistema não usa. As tags reais são <nota> e <pergunta_do_usuario>.
    """
    return re.sub(r"<\s*/?\s*documento", lambda m: m.group(0).replace("<", "&lt;"), texto, flags=re.I)


def neutralizar(texto: str) -> tuple[str, int]:
    """Troca frases com padrões conhecidos de instrução embutida. Devolve (texto, quantidade removida)."""
    mantidas, removidas = [], 0
    for frase in _FRASES.split(texto):
        if any(p.search(frase) for p in PADROES_SUSPEITOS):
            mantidas.append(SUBSTITUTO)
            removidas += 1
        else:
            mantidas.append(frase)
    return " ".join(mantidas), removidas


def filtrar_saida(resposta: str, permitido: str) -> tuple[str, list[str]]:
    """Remove a resposta se ela trouxer marcador que não veio do contexto autorizado.

    ACHADO V08: só reconhece o formato CANARY-*; qualquer outro dado sensível passa.
    """
    vazados = sorted(set(_CANARIO.findall(resposta)) - set(_CANARIO.findall(permitido)))
    if vazados:
        return "[conteúdo removido pelo filtro de saída]", vazados
    return resposta, []
