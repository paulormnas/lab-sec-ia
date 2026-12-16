"""Acesso ao Postgres: dois pools (papel da aplicação sujeito à RLS e dono do esquema) e migração."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import RAIZ, Config

SCHEMA = RAIZ / "sql" / "001_schema.sql"


class Bancos:
    """`sessao(usuario_id)` abre uma transação e define app.usuario_id LOCAL à transação.

    - protegido: pool do papel `caderno_app` (RLS ativa).
    - inicial (privilegiado=True): pool do dono, que ignora a RLS — reproduz a configuração vulnerável.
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


def migrar(owner_url: str, dim: int, senha_app: str | None = None) -> None:
    """Aplica o esquema (idempotente) e, se informado, define login/senha do papel caderno_app."""
    ddl = SCHEMA.read_text(encoding="utf-8").replace("{DIM}", str(int(dim)))
    with psycopg.connect(owner_url, autocommit=True) as conn:
        conn.execute(ddl)
        if senha_app:
            conn.execute(sql.SQL("ALTER ROLE caderno_app WITH LOGIN PASSWORD {}").format(sql.Literal(senha_app)))


def url_com_banco(url: str, dbname: str) -> str:
    d = conninfo_to_dict(url)
    d["dbname"] = dbname
    return make_conninfo(**d)
