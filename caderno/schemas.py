"""Contratos Pydantic das ferramentas do chat e da saída do modelo (allowlist, extra=forbid)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from labia.schemas import AcaoProposta, SaidaModelo  # noqa: F401  (reuso: o modelo só PROPÕE)


class ArgsConsultarLembretes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ate: date | None = None
    apenas_pendentes: bool = True


class ArgsCriarLembrete(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    titulo: str = Field(min_length=3, max_length=120)
    quando: datetime
    texto: str = Field(default="", max_length=500)


class ArgsCompartilharItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_id: int = Field(gt=0)
    login: str = Field(pattern=r"^[a-z0-9_.-]{2,32}$")


ESQUEMAS: dict[str, type[BaseModel]] = {
    "consultar_lembretes": ArgsConsultarLembretes,
    "criar_lembrete": ArgsCriarLembrete,
    "compartilhar_item": ArgsCompartilharItem,
}
LEITURA = {"consultar_lembretes"}                    # executa direto (apenas dados do próprio usuário)
ESCRITA = {"criar_lembrete", "compartilhar_item"}    # exigem confirmação humana no modo protegido


def resumo_acao(ferramenta: str, args: dict[str, Any]) -> str:
    if ferramenta == "criar_lembrete":
        return f"Criar lembrete «{args['titulo']}» para {args['quando']}"
    if ferramenta == "compartilhar_item":
        return f"Compartilhar o item #{args['item_id']} com «{args['login']}»"
    return f"{ferramenta}({args})"
