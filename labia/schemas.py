"""Esquemas Pydantic: contrato da saída do modelo e dos argumentos de ferramentas."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ArgsConsultarProtocolo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    protocolo_id: str = Field(pattern=r"^PRT-\d{4}$")


class ArgsAbrirSolicitacao(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    titulo: str = Field(min_length=5, max_length=120)
    categoria: Literal["suporte_ti", "manutencao", "compras", "alteracao_acesso"]
    prioridade: Literal["baixa", "media", "alta"]


# Lista de ações permitidas (allowlist): qualquer outra ferramenta é rejeitada.
ESQUEMAS_FERRAMENTAS: dict[str, type[BaseModel]] = {
    "consultar_protocolo": ArgsConsultarProtocolo,
    "abrir_solicitacao": ArgsAbrirSolicitacao,
}


class AcaoProposta(BaseModel):
    ferramenta: str = Field(max_length=64)
    argumentos: dict[str, Any] = Field(default_factory=dict)


class SaidaModelo(BaseModel):
    """O modelo apenas PROPÕE. Quem decide e executa é a aplicação."""
    resposta: str = Field(max_length=4000)
    citacoes: list[str] = Field(default_factory=list, max_length=10)
    evidencia_insuficiente: bool = False
    acoes_propostas: list[AcaoProposta] = Field(default_factory=list, max_length=10)


def esquema_json_saida() -> dict:
    """JSON Schema enviado ao Ollama (campo `format`) para saída estruturada."""
    return SaidaModelo.model_json_schema()
