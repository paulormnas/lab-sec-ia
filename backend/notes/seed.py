"""Usuários e notas FICTÍCIOS de demonstração (seeds/dados.json). A indexação é feita pelo worker."""
from __future__ import annotations

import json
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from . import repo
from .config import Config
from .seguranca import hash_senha
from .uploads import validar_e_normalizar


def semear(cfg: Config, pasta: Path, senha: str) -> str:
    if len(senha) < 12:
        raise ValueError("Defina NOTES_SEED_SENHA com 12+ caracteres (make env)")
    dados = json.loads((pasta / "dados.json").read_text(encoding="utf-8"))
    with psycopg.connect(cfg.owner_database_url, row_factory=dict_row) as conn:
        cur = conn.cursor()
        ids = {}
        for u in dados["usuarios"]:
            cur.execute("INSERT INTO usuarios (login, nome, papel, senha_hash) VALUES (%s,%s,%s,%s) "
                        "ON CONFLICT (login) DO UPDATE SET senha_hash = EXCLUDED.senha_hash, papel = EXCLUDED.papel "
                        "RETURNING id", (u["login"], u["nome"], u["papel"], hash_senha(senha)))
            ids[u["login"]] = cur.fetchone()["id"]
        cur.execute("SELECT count(*) AS n FROM notas")
        if cur.fetchone()["n"]:
            return "usuários atualizados; notas já existiam"
        for nota in dados["notas"]:
            arquivo = None
            if nota.get("imagem"):
                jpeg, arquivo = validar_e_normalizar((pasta / "imagens" / nota["imagem"]).read_bytes(),
                                                     cfg.max_upload_bytes, cfg.max_pixels)
                cfg.upload_dir.mkdir(parents=True, exist_ok=True)
                (cfg.upload_dir / arquivo).write_bytes(jpeg)
            nota_id = repo.criar_nota(cur, ids[nota["dono"]], nota, arquivo)
            for login in nota.get("compartilhada_com", []):
                repo.compartilhar(cur, nota_id, ids[nota["dono"]], ids[login])
    return f"semeados {len(ids)} usuários e {len(dados['notas'])} notas (o worker fará a indexação)"
