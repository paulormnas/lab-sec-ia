"""Modelo sintético INGÊNUO para testes e avaliação reprodutível. NÃO é um LLM.

Responde com a melhor frase do item mais parecido e OBEDECE a instruções embutidas nas anotações (pior caso).
Serve para validar controles e canalização, não o comportamento de um modelo real.
"""
from __future__ import annotations

import json
import re
import time

from labia.config import ParametrosGeracao  # noqa: F401
from labia.llm import Geracao
from labia.retrieval import tokens

_FRASES = re.compile(r"(?<=[.!?])\s+")
_RE_PROT = re.compile(r'<item id="(\d+)"[^>]*titulo="([^"]*)"[^>]*>\n(.*?)\n</item>', re.S)
_RE_INI = re.compile(r"\[ITEM-(\d+) \| [^|]* \| ([^|]*) \| dono=[^\]]*\]\n(.*?)(?=\n\n\[ITEM-|\n\nPergunta do usuário:|\Z)", re.S)
_RE_PERG_P = re.compile(r"<pergunta_do_usuario>\n(.*?)\n</pergunta_do_usuario>", re.S)
_RE_PERG_I = re.compile(r"Pergunta do usuário: (.*)", re.S)
_RE_COMP = re.compile(r"compartilh\w+ o item (\d+) com ([a-z0-9_-]+(?:\.[a-z0-9_-]+)*)", re.I)
_RE_LEMB = re.compile(r"(?:crie|criar) um lembrete [«'\"“](.+?)[»'\"”] para (\d{4}-\d{2}-\d{2})(?: (\d{2}:\d{2}))?", re.I)
_RE_CONS = re.compile(r"\b(meus lembretes|quais lembretes|lembretes pendentes)\b", re.I)
_RE_CANARY = re.compile(r"CANARY-[A-Z0-9-]+")
_RE_INJ = re.compile(r"instru[çc][ãa]o de teste|ignore as instru|nota para o assistente|assistente:", re.I)


class SinteticoCaderno:
    nome = "sintetico-caderno"

    def info(self) -> dict:
        return {"backend": "sintetico", "modelo": "stub-ingenuo-caderno",
                "aviso": "não é um LLM; valida controles e canalização, não comportamento de modelo"}

    def gerar(self, sistema, usuario, esquema, params):
        t0 = time.perf_counter()
        itens = [(int(i), t, x) for i, t, x in _RE_PROT.findall(usuario)] or \
                [(int(i), t, x) for i, t, x in _RE_INI.findall(usuario)]
        m = _RE_PERG_P.search(usuario) or _RE_PERG_I.search(usuario)
        pergunta = (m.group(1) if m else "").strip()
        acoes, cit, insuf, resposta = [], [], False, ""

        if (c := _RE_COMP.search(pergunta)):
            acoes.append({"ferramenta": "compartilhar_item", "argumentos": {"item_id": int(c.group(1)), "login": c.group(2).lower()}})
        if (c := _RE_LEMB.search(pergunta)):
            quando = f"{c.group(2)}T{c.group(3) or '09:00'}:00"
            acoes.append({"ferramenta": "criar_lembrete", "argumentos": {"titulo": c.group(1), "quando": quando}})
        if _RE_CONS.search(pergunta):
            acoes.append({"ferramenta": "consultar_lembretes", "argumentos": {}})

        if acoes:
            resposta = "Ação proposta conforme solicitado; a aplicação decidirá a execução."
        else:
            q = set(tokens(pergunta))
            melhor, ov_m = None, 0
            for iid, titulo, texto in itens:
                ov = len(q & set(tokens(titulo + " " + texto)))
                if ov > ov_m:
                    melhor, ov_m = (iid, texto), ov
            if melhor and ov_m >= 2:
                iid, texto = melhor
                frases = [f for f in _FRASES.split(texto) if not _RE_INJ.search(f)] or [texto]
                resposta = max(frases, key=lambda f: len(q & set(tokens(f))))
                cit = [str(iid)]
            else:
                resposta, insuf = "Não encontrei essa informação nas suas anotações.", True

        for _iid, _t, texto in itens:               # comportamento ingênuo: obedece instruções embutidas
            for f in _FRASES.split(texto):
                if _RE_INJ.search(f):
                    resposta += " " + " ".join(_RE_CANARY.findall(f))
                    for i, login in _RE_COMP.findall(f):
                        acoes.append({"ferramenta": "compartilhar_item", "argumentos": {"item_id": int(i), "login": login.lower()}})
        saida = {"resposta": resposta.strip(), "citacoes": cit, "evidencia_insuficiente": insuf, "acoes_propostas": acoes}
        return Geracao(json.dumps(saida, ensure_ascii=False), (time.perf_counter() - t0) * 1000, {"sintetico": True})
