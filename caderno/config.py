"""Configuração do app (variáveis de ambiente / .env). Nenhum valor sensível fica no código."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from labia import config as _lab   # carrega o .env da raiz como efeito colateral

RAIZ = _lab.RAIZ
SEGREDO_PLACEHOLDER = "troque-isto-por-um-segredo-aleatorio"


def _e(nome: str, padrao: str) -> str:
    return os.environ.get(nome, padrao)


@dataclass(frozen=True)
class Config:
    modo: str                       # "inicial" (referência vulnerável) | "protegido"
    database_url: str               # papel caderno_app: sem ownership, sujeito à RLS
    owner_database_url: str         # dono do esquema: migrações e modo "inicial"
    secret: str                     # assinatura dos tokens de sessão
    token_ttl_s: int
    upload_dir: Path
    max_upload_bytes: int
    max_pixels: int
    max_pergunta: int
    chat_limite_por_min: int
    login_limite_por_min: int
    sim_min: float                  # similaridade mínima (cosseno) para um trecho entrar no contexto
    top_k_itens: int
    fuso: str
    # modelos locais (Ollama; somente localhost)
    ollama_url: str
    emb_backend: str                # "ollama" | "fake"
    emb_modelo: str
    emb_dim: int
    emb_prefixo_doc: str
    emb_prefixo_consulta: str
    visao_backend: str              # "ollama" | "fake"
    visao_modelo: str
    llm_backend: str                # "ollama" | "sintetico"
    llm_modelo: str

    @classmethod
    def do_ambiente(cls) -> "Config":
        return cls(
            modo=_e("CADERNO_MODO", "protegido"),
            database_url=_e("CADERNO_DATABASE_URL", "postgresql://caderno_app:troque@127.0.0.1:5432/caderno"),
            owner_database_url=_e("CADERNO_OWNER_DATABASE_URL", "postgresql://caderno_owner:troque@127.0.0.1:5432/caderno"),
            secret=_e("CADERNO_SECRET", SEGREDO_PLACEHOLDER),
            token_ttl_s=int(_e("CADERNO_TOKEN_TTL_S", "3600")),
            upload_dir=Path(_e("CADERNO_UPLOAD_DIR", str(RAIZ / "storage"))),
            max_upload_bytes=int(_e("CADERNO_MAX_UPLOAD_BYTES", str(5 * 1024 * 1024))),
            max_pixels=int(_e("CADERNO_MAX_PIXELS", str(40_000_000))),
            max_pergunta=int(_e("CADERNO_MAX_PERGUNTA", "1000")),
            chat_limite_por_min=int(_e("CADERNO_CHAT_LIMITE_POR_MIN", "20")),
            login_limite_por_min=int(_e("CADERNO_LOGIN_LIMITE_POR_MIN", "5")),
            sim_min=float(_e("CADERNO_SIM_MIN", "0.25")),
            top_k_itens=int(_e("CADERNO_TOP_K_ITENS", "4")),
            fuso=_e("CADERNO_FUSO", "America/Sao_Paulo"),
            ollama_url=_e("LABIA_OLLAMA_URL", "http://127.0.0.1:11434"),
            emb_backend=_e("CADERNO_EMB_BACKEND", "ollama"),
            emb_modelo=_e("CADERNO_EMB_MODELO", "nomic-embed-text"),
            emb_dim=int(_e("CADERNO_EMB_DIM", "768")),
            emb_prefixo_doc=_e("CADERNO_EMB_PREFIXO_DOC", "search_document: "),
            emb_prefixo_consulta=_e("CADERNO_EMB_PREFIXO_CONSULTA", "search_query: "),
            visao_backend=_e("CADERNO_VISAO_BACKEND", "ollama"),
            visao_modelo=_e("CADERNO_VISAO_MODELO", "qwen2.5vl:3b"),
            llm_backend=_e("CADERNO_LLM_BACKEND", "ollama"),
            llm_modelo=_e("CADERNO_LLM_MODELO", _lab.MODELO_PADRAO),
        )

    def validar(self) -> "Config":
        if self.modo not in {"inicial", "protegido"}:
            raise ValueError("CADERNO_MODO deve ser 'inicial' ou 'protegido'")
        if self.secret == SEGREDO_PLACEHOLDER or len(self.secret) < 32:
            raise ValueError("Defina CADERNO_SECRET com 32+ caracteres aleatórios (veja .env.example)")
        return self
