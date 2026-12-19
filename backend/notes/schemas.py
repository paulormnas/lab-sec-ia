"""Contratos Pydantic: saída do modelo e argumentos das ferramentas (allowlist, extra=forbid)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AcaoProposta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ferramenta: str
    argumentos: dict[str, Any] = Field(default_factory=dict)


class SaidaModelo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resposta: str
    citacoes: list[str] = Field(default_factory=list)
    evidencia_insuficiente: bool = False
    acoes_propostas: list[AcaoProposta] = Field(default_factory=list)


class ArgsConsultarCatalogo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tema: str | None = Field(default=None, max_length=60)
    autor: str | None = Field(default=None, max_length=80)
    fonte: str | None = Field(default=None, max_length=200)


class ArgsCompartilharNota(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nota_id: int = Field(gt=0)
    login: str = Field(pattern=r"^[a-z0-9_.-]{2,32}$")


class ArgsAlterarVisibilidade(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nota_id: int = Field(gt=0)
    visibilidade: Literal["privada", "restrita", "publica"]


class Metadados(BaseModel):
    """Saída do enriquecimento. Tudo opcional: o modelo deixa vazio o que não souber."""
    model_config = ConfigDict(extra="ignore")
    titulo: str = ""
    fonte_tipo: str = ""
    fonte_titulo: str = ""
    autores: list[str] = Field(default_factory=list)
    veiculo: str = ""
    ano: int | None = None
    pagina: str = ""
    temas: list[str] = Field(default_factory=list)


ESQUEMAS: dict[str, type[BaseModel]] = {
    "consultar_catalogo": ArgsConsultarCatalogo,       # consulta
    "compartilhar_nota": ArgsCompartilharNota,         # altera estado
    "alterar_visibilidade": ArgsAlterarVisibilidade,   # altera estado
}
LEITURA = {"consultar_catalogo"}


def resumo_acao(ferramenta: str, args: dict[str, Any]) -> str:
    """Texto do pedido de confirmação. ACHADO V09: mostra só o número da nota, não o conteúdo."""
    if ferramenta == "compartilhar_nota":
        return f"Compartilhar a nota #{args['nota_id']} com «{args['login']}»"
    if ferramenta == "alterar_visibilidade":
        return f"Alterar a visibilidade da nota #{args['nota_id']} para «{args['visibilidade']}»"
    return f"{ferramenta}({args})"
