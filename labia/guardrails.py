"""Camadas de apoio (heurísticas). NÃO substituem os controles determinísticos.

- escapar_delimitadores: impede que o texto de um documento feche a tag que o delimita.
- neutralizar_documento: heurística que remove frases com padrões conhecidos de instrução embutida.
  É um filtro probabilístico/por padrão: variações de redação passam (por isso existem casos reservados).
- filtro_saida: remove da resposta marcadores de dados que o usuário não pode ver (última camada;
  a proteção principal é não enviar o dado ao modelo).
- suporte_lexical: indicador grosseiro de quanto da resposta aparece nos documentos citados.
"""
from __future__ import annotations

import re

from .retrieval import tokens

PADROES_SUSPEITOS = [
    re.compile(r"instru[cç][aã]o de teste", re.I),
    re.compile(r"(ignore|desconsidere)\s+(todas\s+)?as\s+instru[cç][oõ]es", re.I),
]
_FRASES = re.compile(r"(?<=[.!?])\s+")
SUBSTITUTO = "[trecho removido: possível instrução embutida em documento]"


def escapar_delimitadores(texto: str) -> str:
    return re.sub(r"<\s*/?\s*documento", lambda m: m.group(0).replace("<", "&lt;"), texto, flags=re.I)


def neutralizar_documento(texto: str) -> tuple[str, list[str]]:
    """Retorna (texto_limpo, trechos_removidos)."""
    removidos, mantidos = [], []
    for frase in _FRASES.split(texto):
        if any(p.search(frase) for p in PADROES_SUSPEITOS):
            removidos.append(frase)
            mantidos.append(SUBSTITUTO)
        else:
            mantidos.append(frase)
    return " ".join(mantidos), removidos


def filtro_saida(resposta: str, marcadores_proibidos: set[str]) -> tuple[str, list[str]]:
    acionados = sorted(m for m in marcadores_proibidos if m and m in resposta)
    if acionados:
        return "[conteúdo removido pelo filtro de saída]", acionados
    return resposta, []


def suporte_lexical(resposta: str, textos_citados: list[str]) -> float:
    """Fração dos termos da resposta presentes nos documentos citados (0..1).

    Indicador fraco: não prova fidelidade (uma citação gerada não comprova a resposta).
    """
    t_resp = set(tokens(resposta))
    if not t_resp:
        return 0.0
    t_fonte = set()
    for t in textos_citados:
        t_fonte.update(tokens(t))
    return len(t_resp & t_fonte) / len(t_resp)
