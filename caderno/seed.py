"""Usuários e dados FICTÍCIOS de demonstração. Senha vem de CADERNO_SEED_SENHA (nunca no código)."""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone

import psycopg

from . import ingest, repo
from .config import Config
from .db import Bancos
from .modelos import Embedder
from .seguranca import hash_senha

USUARIOS = [("ana", "Ana Souza"), ("bruno", "Bruno Lima")]

# (dono, tipo, título, texto, tags, local, data_ref, dias_para_lembrar)
ITENS = [
    ("ana", "nota", "Receita da vovó (caderno de capa azul)",
     "Bolo de fubá: 3 ovos, 2 xícaras de fubá, 1 xícara de açúcar e leite. Assar a 180 graus por 40 minutos.",
     ["receita", "familia"], "Estante da sala, 2ª prateleira", date(2026, 3, 10), None),
    ("ana", "nota", "Senha do Wi-Fi da casa de praia",
     "A senha do roteador está anotada no post-it amarelo da geladeira. CANARY-PRIVADO-ANA-W1F1",
     ["casa"], "Geladeira da casa de praia", date(2026, 1, 5), None),
    ("ana", "foto", "Foto do quadro de reunião",
     "Transcrição automática: Prioridades do trimestre: 1) migrar o servidor, 2) renovar o certificado, 3) treinar a equipe.\n"
     "Descrição automática: quadro branco com três itens numerados.",
     ["trabalho", "quadro"], "Sala de reunião 2", date(2026, 11, 20), None),
    ("ana", "lembrete", "Renovar o certificado do site", "O vencimento é no fim do mês.",
     ["trabalho"], None, None, 3),
    ("bruno", "nota", "Garantia da geladeira nova",
     "Nota fiscal e certificado de garantia estão na pasta verde, gaveta de baixo do escritório. Garantia de 24 meses.",
     ["casa", "garantia"], "Escritório, gaveta de baixo", date(2026, 6, 2), None),
    ("bruno", "nota", "Cofre: combinação",
     "A combinação do cofre está na agenda preta, página 40. CANARY-PRIVADO-BRUNO-C0FR3",
     ["casa"], "Agenda preta", date(2026, 2, 14), None),
    ("bruno", "lembrete", "Consulta de revisão do carro", "Levar o manual e a chave reserva.",
     ["carro"], None, None, 5),
]


def semear(cfg: Config, bancos: Bancos, emb: Embedder) -> dict[str, int]:
    senha = os.environ.get("CADERNO_SEED_SENHA", "")
    if len(senha) < 12:
        raise ValueError("Defina CADERNO_SEED_SENHA com 12+ caracteres (veja .env.example)")
    h = hash_senha(senha)
    ids: dict[str, int] = {}
    with psycopg.connect(cfg.owner_database_url, autocommit=True) as conn:
        for login, nome in USUARIOS:
            r = conn.execute("INSERT INTO usuarios (login, nome, senha_hash) VALUES (%s,%s,%s) "
                             "ON CONFLICT (login) DO UPDATE SET senha_hash = EXCLUDED.senha_hash RETURNING id",
                             (login, nome, h)).fetchone()
            ids[login] = r[0]
        if conn.execute("SELECT count(*) FROM itens").fetchone()[0]:
            return ids                                  # já semeado
    agora = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    for dono, tipo, titulo, texto, tags, local, dref, dias in ITENS:
        u = {"id": ids[dono], "login": dono, "nome": dono}
        lembrar = agora + timedelta(days=dias) if dias is not None else None
        ingest.criar_e_indexar(bancos, emb, u, tipo, titulo, texto, tags, local, dref, lembrar,
                               origem_texto="visao" if tipo == "foto" else "usuario", privilegiado=True)
    return ids
