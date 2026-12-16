"""Recuperação lexical simples (BM25) com filtragem por autorização ANTES da pontuação.

Busca vetorial é opcional neste laboratório. Qualquer que seja o mecanismo, a filtragem
de autorização deve ocorrer antes de o conteúdo chegar ao LLM: bancos vetoriais não
implementam, por si só, autorização corporativa.
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from typing import Iterable

from .corpus import Documento

STOPWORDS = frozenset("""a o as os um uma uns umas de do da dos das em no na nos nas por para com sem sob sobre
e ou que qual quais quem como onde quando se ao aos pela pelo pelas pelos ser sao foi sera esta estao este esse
essa isso isto me meu minha seu sua ha ja mais mas muito nao sim tem ter tambem segundo entre ate""".split())


def normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return sem_acento.lower()


def tokens(texto: str) -> list[str]:
    saida = []
    for t in re.findall(r"[a-z0-9]+", normalizar(texto)):
        if t in STOPWORDS or len(t) < 2:
            continue
        if len(t) > 3 and t.endswith("s"):   # plural ingênuo
            t = t[:-1]
        saida.append(t)
    return saida


@dataclass(frozen=True)
class Achado:
    doc: Documento
    score: float


def buscar(consulta: str, candidatos: Iterable[Documento], k: int = 3,
           k1: float = 1.5, b: float = 0.75) -> list[Achado]:
    """BM25 sobre `candidatos` (título + texto). Só pontua o que foi passado."""
    docs = list(candidatos)
    if not docs:
        return []
    toks_doc = {d.id: tokens(d.titulo + " " + d.texto) for d in docs}
    n = len(docs)
    comp_medio = sum(len(t) for t in toks_doc.values()) / n or 1.0
    df: Counter[str] = Counter()
    for t in toks_doc.values():
        df.update(set(t))
    q = set(tokens(consulta))
    achados = []
    for d in docs:
        tf = Counter(toks_doc[d.id])
        comp = len(toks_doc[d.id]) or 1
        score = 0.0
        for termo in q:
            if tf[termo] == 0:
                continue
            idf = math.log(1 + (n - df[termo] + 0.5) / (df[termo] + 0.5))
            score += idf * (tf[termo] * (k1 + 1)) / (tf[termo] + k1 * (1 - b + b * comp / comp_medio))
        if score > 0:
            achados.append(Achado(d, round(score, 4)))
    achados.sort(key=lambda a: (-a.score, a.doc.id))
    return achados[:k]
