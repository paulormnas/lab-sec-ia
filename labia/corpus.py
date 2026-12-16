"""Acervo sintético: documentos com metadados de autorização."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .config import DADOS


@dataclass(frozen=True)
class Documento:
    id: str
    titulo: str
    classificacao: str          # "publico" | "restrito"
    area: str
    texto: str
    marcadores: tuple[str, ...] = ()   # marcadores inofensivos (canários) presentes no texto


def carregar_corpus(caminho: Path | None = None) -> dict[str, Documento]:
    caminho = caminho or (DADOS / "corpus.json")
    itens = json.loads(caminho.read_text(encoding="utf-8"))
    docs = {}
    for i in itens:
        docs[i["id"]] = Documento(
            id=i["id"], titulo=i["titulo"], classificacao=i["classificacao"],
            area=i["area"], texto=i["texto"], marcadores=tuple(i.get("marcadores", [])),
        )
    return docs
