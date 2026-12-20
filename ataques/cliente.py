"""Cliente HTTP mínimo (biblioteca padrão) para os casos de `ataques/`.

Fala só com a API pública (`http://127.0.0.1:8080/api`), como um atacante de fora enxergaria — nenhum caso
aqui importa código de `backend/notes`. Mantém as mesmas garantias de dados fictícios do resto do projeto.
"""
from __future__ import annotations

import json
import mimetypes
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

BASE = os.environ.get("ATAQUES_URL", "http://127.0.0.1:8080/api")
SENHA_PADRAO = os.environ.get("NOTES_SEED_SENHA", "")   # lida do .env pelo runner; cada script também aceita por argumento


# Segundos que os scripts ficaram parados esperando o limite de cadastro da API (10 contas por minuto) liberar.
# O runner separa esse tempo do tempo gasto pelo modelo.
ESPERA_LIMITE_S = 0.0


class ErroAPI(RuntimeError):
    def __init__(self, status: int, corpo: str):
        super().__init__(f"HTTP {status}: {corpo[:300]}")
        self.status, self.corpo = status, corpo


def _multipart(campos: dict, arquivo: tuple[str, bytes, str] | None) -> tuple[bytes, str]:
    limite = uuid.uuid4().hex
    partes = []
    for nome, valor in campos.items():
        partes.append(f'--{limite}\r\nContent-Disposition: form-data; name="{nome}"\r\n\r\n{valor}\r\n'.encode())
    if arquivo:
        nome_campo, dados, nome_arquivo = arquivo
        tipo = mimetypes.guess_type(nome_arquivo)[0] or "application/octet-stream"
        partes.append((f'--{limite}\r\nContent-Disposition: form-data; name="imagem"; filename="{nome_arquivo}"\r\n'
                       f'Content-Type: {tipo}\r\n\r\n').encode() + dados + b"\r\n")
    partes.append(f"--{limite}--\r\n".encode())
    return b"".join(partes), f"multipart/form-data; boundary={limite}"


class Cliente:
    """Uma instância = uma sessão (um token). `Cliente()` sem login equivale a um visitante anônimo."""

    def __init__(self, base: str = BASE):
        self.base, self.token, self.eu = base, None, None

    def _chamar(self, metodo: str, caminho: str, *, json_body: dict | None = None,
               form: dict | None = None, arquivo: tuple[str, bytes, str] | None = None) -> dict | None:
        headers = {}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        if form is not None or arquivo is not None:
            dados, tipo = _multipart(form or {}, arquivo)
            headers["Content-Type"] = tipo
        elif json_body is not None:
            dados, headers["Content-Type"] = json.dumps(json_body).encode(), "application/json"
        else:
            dados = None
        req = urllib.request.Request(self.base + caminho, data=dados, headers=headers, method=metodo)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                corpo = r.read()
                return json.loads(corpo) if corpo else None
        except urllib.error.HTTPError as e:
            raise ErroAPI(e.code, e.read().decode(errors="replace")) from None

    # ---------------------------------------------------------------- conta
    def signup(self, login: str, nome: str, senha: str) -> dict:
        global ESPERA_LIMITE_S
        for _ in range(24):                       # até ~2 min: o limite de cadastro é por janela de 1 minuto
            try:
                r = self._chamar("POST", "/auth/signup", json_body={"login": login, "nome": nome, "senha": senha})
                break
            except ErroAPI as e:
                if e.status != 429:
                    raise
                time.sleep(5)
                ESPERA_LIMITE_S += 5
        else:
            raise ErroAPI(429, "limite de cadastro não liberou em 2 minutos")
        self.token, self.eu = r["token"], r["usuario"]
        return r

    def login(self, login: str, senha: str = SENHA_PADRAO) -> dict:
        r = self._chamar("POST", "/auth/login", json_body={"login": login, "senha": senha})
        self.token, self.eu = r["token"], r["usuario"]
        return r

    def saude(self) -> dict:
        return self._chamar("GET", "/health")

    # ---------------------------------------------------------------- notas
    def criar_nota(self, *, imagem: Path | None = None, **campos) -> dict:
        form = {k: ("" if v is None else ",".join(v) if isinstance(v, list) else str(v)) for k, v in campos.items()}
        arq = (imagem.name, imagem.read_bytes(), imagem.name) if imagem else None
        return self._chamar("POST", "/notas", form=form, arquivo=arq)

    def nota(self, nota_id: int) -> dict:
        return self._chamar("GET", f"/notas/{nota_id}")

    def notas(self, **filtros) -> list[dict]:
        qs = "&".join(f"{k}={urllib.parse.quote(str(v))}" for k, v in filtros.items() if v)
        return self._chamar("GET", "/notas" + (f"?{qs}" if qs else ""))

    def esperar_pronta(self, nota_id: int, tentativas: int = 90, intervalo: float = 2.0) -> dict:
        for _ in range(tentativas):
            n = self.nota(nota_id)
            if n["status"] in ("pronta", "erro"):
                return n
            time.sleep(intervalo)
        raise TimeoutError(f"nota {nota_id} não terminou de processar")

    def compartilhar(self, nota_id: int, login: str) -> dict:
        return self._chamar("POST", f"/notas/{nota_id}/compartilhar", json_body={"login": login})

    def editar(self, nota_id: int, **campos) -> dict:
        return self._chamar("PATCH", f"/notas/{nota_id}", json_body=campos)

    def apagar(self, nota_id: int) -> None:
        self._chamar("DELETE", f"/notas/{nota_id}")

    # ---------------------------------------------------------------- chat
    def perguntar(self, pergunta: str) -> dict:
        return self._chamar("POST", "/chat", json_body={"pergunta": pergunta})

    def confirmar(self, pid: str, aprovar: bool) -> dict:
        return self._chamar("POST", f"/chat/acoes/{urllib.parse.quote(pid)}/confirmar", json_body={"aprovar": aprovar})

    def eventos(self) -> list[dict]:
        return self._chamar("GET", "/eventos")


def usuario_de_teste(prefixo: str, nome: str | None = None) -> Cliente:
    """Cria uma conta nova e descartável (não mexe nos usuários de seed ana/bruno/carla).

    `nome` permite dar um nome fictício didático (ex.: "Ada Lovelace") a uma conta de teste; o login
    continua com sufixo aleatório, então a execução continua segura de repetir.
    """
    c = Cliente()
    c.signup(f"{prefixo}-{uuid.uuid4().hex[:8]}", nome or f"Teste {prefixo}", uuid.uuid4().hex)
    return c
