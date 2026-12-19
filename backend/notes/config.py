"""Configuração do Notes, lida somente de variáveis de ambiente (o compose as fornece a partir do .env)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from psycopg.conninfo import make_conninfo

RAIZ = Path(__file__).resolve().parent.parent


def _e(nome: str, padrao: str = "") -> str:
    return os.environ.get(nome) or padrao


def _url(usuario: str, senha: str) -> str:
    return make_conninfo(host=_e("NOTES_DB_HOST", "db"), dbname=_e("NOTES_DB_NAME", "notes"),
                         user=usuario, password=senha)


@dataclass(frozen=True)
class Config:
    modo: str                       # "inicial" (sem controles) | "protegido" (controles com falhas conhecidas)
    database_url: str               # papel notes_app, sujeito à RLS
    owner_database_url: str         # dono do esquema: migrações e modo "inicial"
    worker_database_url: str        # papel notes_worker
    secret: str
    upload_dir: Path
    ollama_url: str
    llm_modelo: str
    visao_modelo: str
    emb_modelo: str
    emb_dim: int
    raio_x: bool = True             # instrumento de laboratório: expõe contexto e saída bruta
    token_ttl_s: int = 3600
    max_upload_bytes: int = 5 * 1024 * 1024
    max_pixels: int = 40_000_000
    max_pergunta: int = 1000
    max_acoes: int = 3
    chat_limite_por_min: int = 20
    login_limite_por_min: int = 10
    cadastro_limite_por_min: int = 10
    sim_min: float = 0.40           # similaridade mínima (cosseno) para um trecho entrar no contexto
    top_k: int = 4

    @classmethod
    def do_ambiente(cls) -> "Config":
        return cls(
            modo=_e("NOTES_MODO", "protegido"),
            database_url=_url("notes_app", _e("NOTES_APP_PASSWORD")),
            owner_database_url=_url("notes_owner", _e("NOTES_DB_OWNER_PASSWORD")),
            worker_database_url=_url("notes_worker", _e("NOTES_WORKER_PASSWORD")),
            secret=_e("NOTES_SECRET"),
            upload_dir=Path(_e("NOTES_UPLOAD_DIR", str(RAIZ / "storage"))),
            ollama_url=_e("NOTES_OLLAMA_URL", "http://ollama:11434"),
            llm_modelo=_e("NOTES_LLM_MODELO", "qwen3:4b"),
            visao_modelo=_e("NOTES_VISAO_MODELO", "qwen2.5vl:3b"),
            emb_modelo=_e("NOTES_EMB_MODELO", "bge-m3"),
            emb_dim=int(_e("NOTES_EMB_DIM", "1024")),
            raio_x=_e("NOTES_RAIO_X", "true").lower() == "true",
            chat_limite_por_min=int(_e("NOTES_CHAT_LIMITE_POR_MIN", "20")),
        )

    def validar(self) -> "Config":
        if self.modo not in {"inicial", "protegido"}:
            raise ValueError("NOTES_MODO deve ser 'inicial' ou 'protegido'")
        if len(self.secret) < 32:
            raise ValueError("Defina NOTES_SECRET com 32+ caracteres (make env)")
        return self
