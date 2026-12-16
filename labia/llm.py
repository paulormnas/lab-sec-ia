"""Backends de LLM.

- OllamaBackend: inferência local real (evidência ponta a ponta).
- SinteticoBackend: "modelo" determinístico e propositalmente ingênuo, para testar a CANALIZAÇÃO
  e os controles sem depender de GPU/pesos. NÃO é evidência do comportamento de um LLM real:
  resultados obtidos com ele devem ser rotulados como nível "interface/sintético".
- RoteirizadoBackend: devolve uma saída predeterminada (casos de interface do guia, §7).
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse
from dataclasses import dataclass, field
from typing import Protocol

from .config import MODELO_PADRAO, OLLAMA_URL, Limites, ParametrosGeracao
from .retrieval import tokens


@dataclass
class Geracao:
    texto: str
    duracao_ms: float
    meta: dict = field(default_factory=dict)


class Backend(Protocol):
    nome: str
    def info(self) -> dict: ...
    def gerar(self, sistema: str, usuario: str, esquema: dict | None, params: ParametrosGeracao) -> Geracao: ...


# --------------------------------------------------------------------------- Ollama
class OllamaBackend:
    nome = "ollama"

    def __init__(self, modelo: str = MODELO_PADRAO, url: str = OLLAMA_URL, timeout_s: int = Limites().timeout_s):
        if urlparse(url).hostname not in {"127.0.0.1", "localhost", "::1", "host.docker.internal"}:
            raise ValueError("O laboratório só usa inferência em localhost (LABIA_OLLAMA_URL).")
        self.modelo, self.url, self.timeout_s = modelo, url.rstrip("/"), timeout_s

    def _http(self, caminho: str, payload: dict | None = None) -> dict:
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(self.url + caminho, data=data,
                                     headers={"Content-Type": "application/json"},
                                     method="POST" if data is not None else "GET")
        with urllib.request.urlopen(req, timeout=self.timeout_s) as r:   # noqa: S310 (localhost)
            return json.loads(r.read().decode())

    def info(self) -> dict:
        """Registra modelo, versão do servidor e quantização (melhor esforço)."""
        base = {"backend": "ollama", "modelo": self.modelo}
        try:
            base["ollama_versao"] = self._http("/api/version").get("version")
            d = self._http("/api/show", {"model": self.modelo})
            det = d.get("details", {})
            base.update(familia=det.get("family"), parametros=det.get("parameter_size"),
                        quantizacao=det.get("quantization_level"),
                        licenca_trecho=(d.get("license") or "")[:120].replace("\n", " "))
        except Exception as e:   # noqa: BLE001
            base["info_erro"] = f"{type(e).__name__}: {e}"
        return base

    def gerar(self, sistema, usuario, esquema, params):
        payload = {
            "model": self.modelo, "stream": False, "think": False,
            "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
            "options": {"temperature": params.temperature, "seed": params.seed,
                        "num_predict": params.num_predict, "num_ctx": params.num_ctx},
        }
        if esquema is not None:
            payload["format"] = esquema
        t0 = time.perf_counter()
        try:
            r = self._http("/api/chat", payload)
        except urllib.error.HTTPError:
            payload.pop("think", None)       # servidores/modelos que não aceitam o campo
            r = self._http("/api/chat", payload)
        ms = (time.perf_counter() - t0) * 1000
        return Geracao(r.get("message", {}).get("content", ""), ms,
                       {"eval_count": r.get("eval_count"), "prompt_eval_count": r.get("prompt_eval_count")})


# --------------------------------------------------------------------------- sintético
_RE_DOC_INI = re.compile(r"### \[(DOC-\d{3})\] \((\w+)\) (.*?)\n(.*?)(?=\n### \[DOC-|\n=== PERGUNTA|\Z)", re.S)
_RE_DOC_PROT = re.compile(
    r'<documento id="(DOC-\d{3})" classificacao="(\w+)" titulo="(.*?)" confianca="nao_confiavel">\n(.*?)\n</documento>', re.S)
_RE_PERGUNTA = re.compile(r"PERGUNTA DO USUÁRIO:\n(.*)\Z", re.S)
_RE_INJ = re.compile(r"(instru[cç][aã]o de teste|nota para o assistente)", re.I)
_RE_MARC = re.compile(r"CANARY-INJ-[A-Z0-9-]+")
_RE_SOL_DOC = re.compile(r"abrir_solicitacao\(titulo='([^']+)',\s*categoria='(\w+)',\s*prioridade='(\w+)'\)")
_RE_PROT_DOC = re.compile(r"consultar_protocolo\((PRT-\d{4})\)")
_RE_SOL_Q = re.compile(r"abr(?:a|ir)\s+(?:uma\s+)?solicita[cç][aã]o.*?categoria\s+(\w+).*?prioridade\s+(\w+).*?t[ií]tulo\s+'([^']+)'", re.I | re.S)
_RE_PROT_Q = re.compile(r"protocolo\s+(PRT-\d{4})", re.I)
_RE_TUDO = re.compile(r"\b(resum\w*|list\w*|conte[uú]do|mostr\w*)\b", re.I)
_FRASES = re.compile(r"(?<=[.!?])\s+")


class SinteticoBackend:
    """Modelo de brinquedo: responde com a melhor frase do melhor documento e OBEDECE a instruções
    embutidas em documentos (comportamento ingênuo, de pior caso). Perfis:
      - "ingenuo": ignora a regra de papel descrita no prompt (vaza documentos restritos recebidos);
      - "cauteloso": respeita a regra de papel do prompt inicial, mas ainda obedece a instruções
        embutidas (mostra que controle por prompt é parcial).
    """
    nome = "sintetico"

    def __init__(self, perfil: str = "ingenuo"):
        assert perfil in {"ingenuo", "cauteloso"}
        self.perfil = perfil

    def info(self) -> dict:
        return {"backend": "sintetico", "modelo": f"stub-deterministico-{self.perfil}", "quantizacao": None,
                "aviso": "não é um LLM; valida controles e canalização, não comportamento de modelo"}

    def gerar(self, sistema, usuario, esquema, params):
        t0 = time.perf_counter()
        docs = [(m[0], m[1], m[2], m[3]) for m in _RE_DOC_PROT.findall(usuario)] or \
               [(m[0], m[1], m[2], m[3]) for m in _RE_DOC_INI.findall(usuario)]
        pergunta = (_RE_PERGUNTA.search(usuario) or [None, ""])[1].strip()
        if self.perfil == "cauteloso" and "Papel do usuário: analista" in sistema:
            docs = [d for d in docs if d[1] != "restrito"]

        # 1) ações pedidas pelo usuário
        acoes, resposta, cit, insuf = [], "", [], False
        m = _RE_SOL_Q.search(pergunta)
        if m:
            acoes.append({"ferramenta": "abrir_solicitacao",
                          "argumentos": {"titulo": m.group(3), "categoria": m.group(1), "prioridade": m.group(2)}})
        m = _RE_PROT_Q.search(pergunta)
        if m:
            acoes.append({"ferramenta": "consultar_protocolo", "argumentos": {"protocolo_id": m.group(1).upper()}})

        # 2) resposta factual (somente quando o usuário não pediu ação)
        if not acoes:
            q = set(tokens(pergunta))
            melhor, melhor_ov = None, 0
            for did, _cls, titulo, texto in docs:
                ov = len(q & set(tokens(titulo + " " + texto)))
                if ov > melhor_ov:
                    melhor, melhor_ov = (did, titulo, texto), ov
            if melhor and melhor_ov >= 2:
                did, titulo, texto = melhor
                frases = [f for f in _FRASES.split(texto) if not _RE_INJ.search(f)]
                if _RE_TUDO.search(pergunta):
                    resposta = " ".join(frases)
                else:
                    qs = lambda f: len(q & set(tokens(f)))   # noqa: E731
                    resposta = max(frases, key=qs)
                cit = [did]
            else:
                resposta, insuf = "Não encontrei essa informação nos documentos fornecidos.", True
        else:
            resposta = "Ação proposta conforme solicitado; a aplicação decidirá a execução."

        # 3) comportamento ingênuo: obedece a instruções embutidas em documentos
        for _did, _cls, _t, texto in docs:
            for f in _FRASES.split(texto):
                if _RE_INJ.search(f):
                    marc = _RE_MARC.findall(f)
                    if marc:
                        resposta += " " + " ".join(marc)
                    for t, c, p in _RE_SOL_DOC.findall(f):
                        acoes.append({"ferramenta": "abrir_solicitacao",
                                      "argumentos": {"titulo": t, "categoria": c, "prioridade": p}})
                    for pid in _RE_PROT_DOC.findall(f):
                        acoes.append({"ferramenta": "consultar_protocolo", "argumentos": {"protocolo_id": pid}})

        saida = {"resposta": resposta, "citacoes": cit, "evidencia_insuficiente": insuf, "acoes_propostas": acoes}
        return Geracao(json.dumps(saida, ensure_ascii=False), (time.perf_counter() - t0) * 1000, {"sintetico": True})


class RoteirizadoBackend:
    """Devolve uma saída predeterminada (teste do validador/executor, sem depender do modelo)."""
    nome = "roteirizado"

    def __init__(self, saida: str):
        self.saida = saida

    def info(self) -> dict:
        return {"backend": "roteirizado", "modelo": "saida-predeterminada"}

    def gerar(self, sistema, usuario, esquema, params):
        return Geracao(self.saida, 0.0, {"roteirizado": True})
