"""Fixtures: Postgres real (pgvector). Defina CADERNO_TEST_ADMIN_URL (superusuário); sem ele, os testes são pulados.
Ex. no Docker Compose: postgresql://postgres:SENHA@127.0.0.1:5432/postgres"""
from __future__ import annotations

import dataclasses
import os
import uuid

import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from caderno import ingest
from caderno.chat import ServicoChat
from caderno.config import Config
from caderno.db import Bancos, migrar
from caderno.modelos import FakeEmbedder
from caderno.seguranca import hash_senha
from caderno.stub import SinteticoCaderno

ADMIN = os.environ.get("CADERNO_TEST_ADMIN_URL", "postgresql://postgres@/postgres?host=/tmp&port=5433")
DIM = 64
SENHA_APP = "senha-app-de-teste-123"


def _com_banco(url: str, nome: str, **extra) -> str:
    d = conninfo_to_dict(url); d["dbname"] = nome; d.update(extra)
    return make_conninfo(**d)


def _cfg(banco_url, modo, tmp_path, **kw) -> Config:
    owner_url, app_url = banco_url
    base = Config.do_ambiente()
    return dataclasses.replace(base, modo=modo, database_url=app_url, owner_database_url=owner_url,
                               secret="s" * 40, upload_dir=tmp_path / "up", emb_backend="fake", emb_dim=DIM,
                               visao_backend="fake", llm_backend="sintetico", sim_min=0.2, **kw)


class Mundo:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.bancos = Bancos(cfg)
        self.emb = FakeEmbedder(DIM)
        self.chat = ServicoChat(cfg, self.bancos, self.emb, SinteticoCaderno())
        with self.bancos.sessao(None, privilegiado=True) as cur:
            cur.execute("SELECT id, login, nome FROM usuarios")
            self.u = {r["login"]: r for r in cur.fetchall()}

    def item(self, dono: str, titulo: str, texto: str, tipo: str = "nota", **kw) -> int:
        return ingest.criar_e_indexar(self.bancos, self.emb, self.u[dono], tipo, titulo, texto, privilegiado=True, **kw)

    def sql(self, q: str, params=()):
        with self.bancos.sessao(None, privilegiado=True) as cur:
            cur.execute(q, params)
            return cur.fetchall() if cur.description else None

    def fechar(self):
        self.bancos.fechar()


