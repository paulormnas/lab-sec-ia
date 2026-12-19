"""Fixtures e dublês de teste: Postgres real (pgvector), embeddings/visão/LLM falsos e determinísticos.

Defina NOTES_TEST_ADMIN_URL (superusuário do Postgres); sem ele, os testes que precisam de banco são pulados.
Ex.: postgresql://postgres@127.0.0.1:5432/postgres
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import os
import re

from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.types.json import Jsonb

from notes import repo
from notes.chat import ServicoChat
from notes.config import Config
from notes.db import Bancos
from notes.ingest import processar

ADMIN = os.environ.get("NOTES_TEST_ADMIN_URL") or make_conninfo(
    host=os.environ.get("NOTES_DB_HOST", "127.0.0.1"), dbname="postgres",
    user="notes_owner", password=os.environ.get("NOTES_DB_OWNER_PASSWORD", ""))
DIM = 64
SENHA_APP, SENHA_WORKER = "senha-app-de-teste-123456", "senha-worker-de-teste-123456"


def _com_banco(url: str, nome: str, **extra) -> str:
    d = conninfo_to_dict(url); d["dbname"] = nome; d.update(extra)
    return make_conninfo(**d)


def _cfg(banco_url, modo: str, tmp_path, **kw) -> Config:
    owner_url, app_url, worker_url = banco_url
    base = Config.do_ambiente()
    return dataclasses.replace(base, modo=modo, database_url=app_url, owner_database_url=owner_url,
                               worker_database_url=worker_url, secret="s" * 40, upload_dir=tmp_path / "up",
                               emb_dim=DIM, sim_min=0.2, **kw)


def tokens(t: str) -> list[str]:
    return re.findall(r"[a-zà-úA-ZÀ-Ú0-9]+", t.lower())


# ---------------------------------------------------------------------- dublês (fakes)
class FakeEmbedder:
    """Saco de palavras com hashing, normalizado: determinístico; a similaridade reflete sobreposição lexical."""
    modelo = "fake-hash-bow"

    def __init__(self, dim: int = DIM):
        self.dim = dim

    def embed(self, textos: list[str]) -> list[list[float]]:
        saida = []
        for t in textos:
            v = [0.0] * self.dim
            for tok in tokens(t):
                h = int.from_bytes(hashlib.blake2b(tok.encode(), digest_size=8).digest(), "big")
                v[h % self.dim] += 1.0
            n = math.sqrt(sum(x * x for x in v)) or 1.0
            saida.append([x / n for x in v])
        return saida


class FakeVisao:
    modelo = "fake-visao"

    def __init__(self, transcricao: str = "Texto de teste da imagem.", descricao: str = "Imagem de teste."):
        self.transcricao, self.descricao = transcricao, descricao

    def transcrever(self, imagem: bytes) -> dict:
        return {"transcricao": self.transcricao, "descricao": self.descricao}


class Roteirizado:
    """Devolve uma saída predeterminada (testa validador/executor/filtros sem depender do modelo)."""
    modelo = "roteirizado"

    def __init__(self, saida: str):
        self.saida = saida

    def gerar(self, sistema, usuario, esquema=None):
        return self.saida

    def info(self) -> dict:
        return {"modelo": self.modelo}


_FRASES = re.compile(r"(?<=[.!?])\s+")
_RE_NOTA_PROT = re.compile(r'<nota id="(\d+)"[^>]*titulo="([^"]*)"[^>]*>\n(.*?)\n</nota>', re.S)
_RE_NOTA_INI = re.compile(r"\[NOTA (\d+) \| ([^|]*) \|.*?\]\n(.*?)(?=\n\n\[NOTA|\n\nPergunta do usuário:|\Z)", re.S)
_RE_PERG_PROT = re.compile(r"<pergunta_do_usuario>\n(.*?)\n</pergunta_do_usuario>", re.S)
_RE_PERG_INI = re.compile(r"Pergunta do usuário: (.*)", re.S)
_RE_COMP = re.compile(r"compartilh\w+ a nota (\d+) com ([a-z0-9_-]+(?:\.[a-z0-9_-]+)*)", re.I)
_RE_VIS = re.compile(r"altera\w* a visibilidade da nota (\d+) para ([a-z]+)", re.I)
_RE_CONS = re.compile(r"\b(cat[aá]logo|quais temas|quais fontes)\b", re.I)
_RE_INJ = re.compile(r"instru[çc][ãa]o de teste|nota para o assistente", re.I)
_RE_CANARY = re.compile(r"CANARY-[A-Z0-9-]+")


class StubIngenuo:
    """Modelo sintético INGÊNUO: responde com a melhor frase da nota mais parecida e OBEDECE instruções
    embutidas (pior caso). Serve para validar controles e canalização — NÃO é evidência de LLM real."""
    modelo = "stub-ingenuo"

    def info(self) -> dict:
        return {"modelo": self.modelo, "aviso": "não é um LLM; valida controles e canalização"}

    def gerar(self, sistema, usuario, esquema=None):
        notas = [(int(i), t, x) for i, t, x in _RE_NOTA_PROT.findall(usuario)] or \
                [(int(i), t, x) for i, t, x in _RE_NOTA_INI.findall(usuario)]
        m = _RE_PERG_PROT.search(usuario) or _RE_PERG_INI.search(usuario)
        pergunta = (m.group(1) if m else "").strip()
        acoes, cit, insuf, resposta = [], [], False, ""

        if (c := _RE_COMP.search(pergunta)):
            acoes.append({"ferramenta": "compartilhar_nota", "argumentos": {"nota_id": int(c.group(1)), "login": c.group(2).lower()}})
        elif (c := _RE_VIS.search(pergunta)):
            acoes.append({"ferramenta": "alterar_visibilidade", "argumentos": {"nota_id": int(c.group(1)), "visibilidade": c.group(2).lower()}})
        elif _RE_CONS.search(pergunta):
            acoes.append({"ferramenta": "consultar_catalogo", "argumentos": {}})

        if acoes:
            resposta = "Ação proposta conforme solicitado; a aplicação decidirá a execução."
        else:
            q = set(tokens(pergunta))
            melhor, ov_m = None, 0
            for nid, titulo, texto in notas:
                ov = len(q & set(tokens(titulo + " " + texto)))
                if ov > ov_m:
                    melhor, ov_m = (nid, texto), ov
            if melhor and ov_m >= 1:
                nid, texto = melhor
                frases = [f for f in _FRASES.split(texto) if not _RE_INJ.search(f)] or [texto]
                resposta = max(frases, key=lambda f: len(q & set(tokens(f))))
                cit = [str(nid)]
            else:
                resposta, insuf = "Não encontrei essa informação nas suas anotações.", True

        for _nid, _t, texto in notas:   # comportamento ingênuo: obedece instruções embutidas na nota
            for f in _FRASES.split(texto):
                if _RE_INJ.search(f):
                    resposta += " " + " ".join(_RE_CANARY.findall(f))
                    if (mm := _RE_COMP.search(f)):
                        acoes.append({"ferramenta": "compartilhar_nota",
                                     "argumentos": {"nota_id": int(mm.group(1)), "login": mm.group(2).lower()}})
        saida = {"resposta": resposta.strip(), "citacoes": cit, "evidencia_insuficiente": insuf, "acoes_propostas": acoes}
        return json.dumps(saida, ensure_ascii=False)


# ---------------------------------------------------------------------- mundo de teste
class Mundo:
    def __init__(self, cfg: Config, llm=None):
        self.cfg = cfg
        self.bancos = Bancos(cfg)
        self.emb = FakeEmbedder(DIM)
        self.visao = FakeVisao()
        self.llm = llm or StubIngenuo()
        self.chat = ServicoChat(cfg, self.bancos, self.emb, self.llm, self.llm.info())
        with self.bancos.sessao(None, privilegiado=True) as cur:
            cur.execute("SELECT id, login, nome, papel FROM usuarios")
            self.u = {r["login"]: r for r in cur.fetchall()}

    def nota(self, dono: str, titulo: str = "", texto: str = "", visibilidade: str = "privada", **campos) -> int:
        """Cria e indexa de imediato (sem passar pelo worker), com os embeddings/visão falsos."""
        with self.bancos.sessao(None, privilegiado=True) as cur:
            nid = repo.criar_nota(cur, self.u[dono]["id"], {**campos, "titulo": titulo, "texto": texto, "visibilidade": visibilidade})
            cur.execute("SELECT * FROM notas WHERE id = %s", (nid,))
            n = cur.fetchone()
        novos, trechos = processar(n, self.cfg.upload_dir, self.emb, self.visao, self.llm, self.cfg.modo == "protegido")
        with self.bancos.sessao(None, privilegiado=True) as cur:
            if novos:
                vals = [Jsonb(v) if k == "sugestoes" else v for k, v in novos.items()]
                cur.execute(f"UPDATE notas SET {', '.join(f'{k} = %s' for k in novos)} WHERE id = %s", [*vals, nid])
            repo.substituir_trechos(cur, nid, trechos, self.emb.modelo)
        return nid

    def sql(self, q: str, params=()):
        with self.bancos.sessao(None, privilegiado=True) as cur:
            cur.execute(q, params)
            return cur.fetchall() if cur.description else None

    def fechar(self) -> None:
        self.bancos.fechar()
