"""python -m caderno.migrate [--seed]: aplica o esquema e (opcional) semeia dados fictícios."""
from __future__ import annotations

import os
import sys

from .config import Config
from .db import Bancos, migrar
from .modelos import FakeEmbedder, OllamaEmbedder


def main() -> None:
    cfg = Config.do_ambiente()
    migrar(cfg.owner_database_url, cfg.emb_dim, os.environ.get("CADERNO_APP_PASSWORD"))
    print("esquema aplicado")
    if "--seed" in sys.argv:
        from .seed import semear
        emb = FakeEmbedder(cfg.emb_dim) if cfg.emb_backend == "fake" else OllamaEmbedder(
            cfg.emb_modelo, cfg.ollama_url, cfg.emb_dim, cfg.emb_prefixo_doc, cfg.emb_prefixo_consulta)
        bancos = Bancos(cfg)
        try:
            print("usuários:", semear(cfg, bancos, emb))
        finally:
            bancos.fechar()


if __name__ == "__main__":
    main()
