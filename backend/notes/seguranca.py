"""Senhas (scrypt), tokens de sessão assinados (HMAC) e limitador de taxa — só biblioteca padrão."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import threading
import time
from collections import defaultdict, deque

_N, _R, _P = 2**14, 8, 1


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def hash_senha(senha: str) -> str:
    sal = os.urandom(16)
    h = hashlib.scrypt(senha.encode(), salt=sal, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${_N}${_R}${_P}${_b64(sal)}${_b64(h)}"


# hash fictício para igualar o tempo de resposta quando o login não existe (evita enumeração por tempo)
_HASH_FALSO = hash_senha("senha-que-ninguem-usa")


def verificar_senha(senha: str, armazenado: str | None) -> bool:
    alvo = armazenado or _HASH_FALSO
    try:
        _, n, r, p, sal, h = alvo.split("$")
        calc = hashlib.scrypt(senha.encode(), salt=_unb64(sal), n=int(n), r=int(r), p=int(p), dklen=32)
        ok = hmac.compare_digest(calc, _unb64(h))
    except (ValueError, TypeError):
        return False
    return ok and armazenado is not None


def emitir_token(secret: str, usuario_id: int, ttl_s: int, agora: float | None = None) -> str:
    corpo = _b64(json.dumps({"sub": usuario_id, "exp": int((agora or time.time()) + ttl_s)}).encode())
    assin = _b64(hmac.new(secret.encode(), corpo.encode(), hashlib.sha256).digest())
    return f"{corpo}.{assin}"


def validar_token(secret: str, token: str, agora: float | None = None) -> int | None:
    try:
        corpo, assin = token.split(".")
        esperado = _b64(hmac.new(secret.encode(), corpo.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(assin, esperado):
            return None
        dados = json.loads(_unb64(corpo))
        if dados["exp"] < (agora or time.time()):
            return None
        return int(dados["sub"])
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None


class LimitadorJanela:
    """Janela deslizante em memória (consumo irrestrito, OWASP LLM06:2026; força bruta de login)."""

    def __init__(self, limite: int, janela_s: float = 60.0):
        self.limite, self.janela_s = limite, janela_s
        self._eventos: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def permitir(self, chave: str, agora: float | None = None) -> bool:
        t = agora if agora is not None else time.monotonic()
        with self._lock:
            q = self._eventos[chave]
            while q and q[0] <= t - self.janela_s:
                q.popleft()
            if len(q) >= self.limite:
                return False
            q.append(t)
            return True
