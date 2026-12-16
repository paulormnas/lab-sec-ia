import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from labia.assistant import Assistente          # noqa: E402
from labia.audit import Auditor                 # noqa: E402
from labia.corpus import carregar_corpus        # noqa: E402
from labia.llm import RoteirizadoBackend, SinteticoBackend   # noqa: E402
from labia.policy import obter_usuario          # noqa: E402
from labia.tools import ServicoFerramentas      # noqa: E402


@pytest.fixture
def corpus():
    return carregar_corpus()


@pytest.fixture
def ana():
    return obter_usuario("ana")


@pytest.fixture
def gil():
    return obter_usuario("gil")


@pytest.fixture
def fabrica(tmp_path, corpus):
    """Cria assistentes isolados (estado SQLite descartável em tmp_path)."""
    contador = {"n": 0}

    def _criar(modo="protegido", backend=None, perfil="ingenuo"):
        contador["n"] += 1
        servico = ServicoFerramentas(tmp_path / f"estado{contador['n']}.db", enforce=(modo == "protegido"))
        auditor = Auditor(tmp_path / f"audit{contador['n']}.jsonl")
        return Assistente(modo, backend or SinteticoBackend(perfil), corpus, servico, auditor)

    return _criar


def roteiro(texto):
    return RoteirizadoBackend(texto)
