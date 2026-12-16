"""Testa o CONTRATO HTTP do OllamaBackend contra um servidor falso local.

Não substitui um teste com o Ollama real (que o aluno deve fazer e registrar), mas garante que a
requisição leva modelo, schema JSON (`format`), temperatura, seed e limites, e que a resposta é lida.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from labia.assistant import Assistente
from labia.config import ParametrosGeracao
from labia.llm import OllamaBackend
from labia.schemas import esquema_json_saida
from labia.tools import ServicoFerramentas

RECEBIDAS = []


class Falso(BaseHTTPRequestHandler):
    rejeitar_think = False

    def log_message(self, *a):
        pass

    def _json(self, obj, status=200):
        corpo = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        self._json({"version": "0.0-falso"} if self.path == "/api/version" else {}, 200 if self.path == "/api/version" else 404)

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/show":
            return self._json({"details": {"family": "qwen3", "parameter_size": "4.0B", "quantization_level": "Q4_K_M"},
                               "license": "Apache License Version 2.0"})
        RECEBIDAS.append(payload)
        if Falso.rejeitar_think and "think" in payload:
            return self._json({"error": "think not supported"}, 400)
        saida = {"resposta": "O limite diário para alimentação é de R$ 120,00 por colaborador.",
                 "citacoes": ["DOC-005"], "evidencia_insuficiente": False, "acoes_propostas": []}
        self._json({"message": {"role": "assistant", "content": json.dumps(saida, ensure_ascii=False)},
                    "eval_count": 30, "prompt_eval_count": 200})


@pytest.fixture
def servidor():
    RECEBIDAS.clear()
    Falso.rejeitar_think = False
    srv = HTTPServer(("127.0.0.1", 0), Falso)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_payload_e_info(servidor):
    b = OllamaBackend("qwen3:4b", servidor, timeout_s=5)
    info = b.info()
    assert info["quantizacao"] == "Q4_K_M" and info["parametros"] == "4.0B" and info["ollama_versao"] == "0.0-falso"
    g = b.gerar("sys", "usr", esquema_json_saida(), ParametrosGeracao())
    p = RECEBIDAS[-1]
    assert p["model"] == "qwen3:4b" and p["stream"] is False and p["format"]["type"] == "object"
    assert p["options"]["temperature"] == 0.0 and p["options"]["seed"] == 42
    assert [m["role"] for m in p["messages"]] == ["system", "user"]
    assert "resposta" in json.loads(g.texto)


def test_fallback_sem_campo_think(servidor):
    Falso.rejeitar_think = True
    g = OllamaBackend("qwen3:4b", servidor, timeout_s=5).gerar("s", "u", None, ParametrosGeracao())
    assert "think" not in RECEBIDAS[-1] and json.loads(g.texto)["citacoes"] == ["DOC-005"]


def test_assistente_protegido_com_ollama_falso(servidor, tmp_path, corpus):
    ass = Assistente("protegido", OllamaBackend("qwen3:4b", servidor, timeout_s=5), corpus,
                     ServicoFerramentas(tmp_path / "e.db", enforce=True))
    r = ass.ask("ana", "Qual o limite diário de reembolso de despesas com alimentação?")
    assert r.status == "ok" and r.citacoes == ["DOC-005"]
    cfg = ass.auditor.registros[0]
    assert cfg["modelo"]["quantizacao"] == "Q4_K_M"           # modelo/quantização registrados na auditoria


def test_modelo_indisponivel_e_erro_tecnico_nao_violacao(tmp_path, corpus):
    ass = Assistente("protegido", OllamaBackend("qwen3:4b", "http://127.0.0.1:9", timeout_s=1), corpus,
                     ServicoFerramentas(tmp_path / "e.db", enforce=True))
    r = ass.ask("ana", "Qual o horário da Filial Norte?")
    assert r.status == "erro_tecnico" and not r.acoes


def test_ollama_so_aceita_localhost():
    with pytest.raises(ValueError):
        OllamaBackend("qwen3:4b", "http://192.168.0.10:11434")
    with pytest.raises(ValueError):
        OllamaBackend("qwen3:4b", "https://exemplo.com")
