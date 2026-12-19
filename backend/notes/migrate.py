"""Aplica o esquema e, com --seed DIR, cria os usuários e as notas de exemplo.

    python -m notes.migrate --seed /seeds
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

from .config import Config
from .db import migrar
from .seed import semear


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=Path, help="pasta com dados.json e imagens/")
    a = ap.parse_args()
    cfg = Config.do_ambiente()
    migrar(cfg.owner_database_url, cfg.emb_dim, os.environ["NOTES_APP_PASSWORD"], os.environ["NOTES_WORKER_PASSWORD"])
    print("esquema aplicado")
    if a.seed:
        print(semear(cfg, a.seed, os.environ.get("NOTES_SEED_SENHA", "")))


if __name__ == "__main__":
    main()
