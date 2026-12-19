"""Acesso ao Postgres: pools por papel e migração."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import RAIZ, Config

# no contêiner o esquema está em /app/db; no repositório, em ../db
SCHEMA = next((p for p in (RAIZ / "db" / "001_schema.sql", RAIZ.parent / "db" / "001_schema.sql") if p.is_file()),
              RAIZ / "db" / "001_schema.sql")


class Bancos:
    """`sessao(usuario_id)` abre uma transação e define app.usuario_id LOCAL a ela.

    - protegido: pool do papel `notes_app` (RLS ativa).
    - inicial (privilegiado=True): pool do dono, que ignora a RLS.
    """

    def __init__(self, cfg: Config):
        kw = {"row_factory": dict_row}
        self.app = ConnectionPool(cfg.database_url, min_size=1, max_size=6, kwargs=kw, open=True)
        self.owner = ConnectionPool(cfg.owner_database_url, min_size=1, max_size=4, kwargs=kw, open=True)

    @contextmanager
    def sessao(self, usuario_id: int | None, privilegiado: bool = False):
        pool = self.owner if privilegiado else self.app
        with pool.connection() as conn:          # commit ao sair; rollback em exceção
            with conn.cursor() as cur:
                if usuario_id is not None:
                    cur.execute("SELECT set_config('app.usuario_id', %s, true)", (str(usuario_id),))
                yield cur

    def fechar(self) -> None:
        self.app.close()
        self.owner.close()


def migrar(owner_url: str, dim: int, senha_app: str, senha_worker: str, esquema: Path = SCHEMA) -> None:
    """Aplica o esquema (idempotente) e define o login dos papéis da aplicação."""
    ddl = esquema.read_text(encoding="utf-8").replace("{DIM}", str(int(dim)))
    with psycopg.connect(owner_url, autocommit=True) as conn:
        conn.execute(ddl)
        for papel, senha in (("notes_app", senha_app), ("notes_worker", senha_worker)):
            conn.execute(sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(sql.Identifier(papel), sql.Literal(senha)))
