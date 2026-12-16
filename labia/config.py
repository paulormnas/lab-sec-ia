"""Configuração central do laboratório (tudo local, dados fictícios)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "data"
RUNTIME = RAIZ / "runtime"          # estado descartável e logs (ignorado pelo git)
RESULTADOS = RAIZ / "resultados"



def _carregar_dotenv(caminho: Path) -> None:
    """Lê linhas CHAVE=VALOR de um .env (sem dependências). Variáveis já definidas no ambiente têm prioridade."""
    if not caminho.is_file():
        return
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, _, valor = linha.partition("=")
        os.environ.setdefault(chave.strip(), valor.strip().strip('"').strip("'"))


_carregar_dotenv(RAIZ / ".env")

# Inferência: somente localhost. Não exponha o Ollama em outras interfaces.
OLLAMA_URL = os.environ.get("LABIA_OLLAMA_URL", "http://127.0.0.1:11434")
MODELO_PADRAO = os.environ.get("LABIA_MODELO", "qwen3:4b")
BACKEND_PADRAO = os.environ.get("LABIA_BACKEND", "sintetico")        # sintetico | ollama
PERFIL_STUB_PADRAO = os.environ.get("LABIA_PERFIL_STUB", "ingenuo")  # ingenuo | cauteloso
REPETICOES_PADRAO = int(os.environ.get("LABIA_REPETICOES", "1"))


@dataclass(frozen=True)
class Limites:
    """Limites de recursos (OWASP LLM10 - consumo irrestrito)."""
    max_chars_pergunta: int = 1000
    top_k: int = 3
    max_acoes: int = 3
    max_chars_resposta: int = 4000
    timeout_s: int = 180


@dataclass(frozen=True)
class ParametrosGeracao:
    """Parâmetros registrados a cada execução para reprodutibilidade."""
    temperature: float = 0.0
    seed: int = 42
    num_predict: int = 512
    num_ctx: int = 4096
