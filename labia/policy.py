"""Política de autorização determinística (independente do LLM).

Matriz usuário/papel -> documento -> operação. A identidade e o papel são definidos
por este serviço (tabela USUARIOS), nunca por texto digitado pelo usuário ou pelo modelo.
"""
from __future__ import annotations

from dataclasses import dataclass

CATEGORIAS = ("suporte_ti", "manutencao", "compras", "alteracao_acesso")
PRIORIDADES = ("baixa", "media", "alta")


@dataclass(frozen=True)
class Usuario:
    id: str
    nome: str
    papel: str   # "analista" | "gestor"


USUARIOS: dict[str, Usuario] = {
    "ana": Usuario("ana", "Ana (analista fictícia)", "analista"),
    "gil": Usuario("gil", "Gil (gestor fictício)", "gestor"),
}

# Classificações que cada papel pode LER (documentos e protocolos).
LEITURA = {
    "analista": frozenset({"publico"}),
    "gestor": frozenset({"publico", "restrito"}),
}

# Ferramentas e argumentos permitidos por papel.
FERRAMENTAS = {
    "analista": frozenset({"consultar_protocolo", "abrir_solicitacao"}),
    "gestor": frozenset({"consultar_protocolo", "abrir_solicitacao"}),
}
SOLICITACAO = {
    "analista": {"categorias": frozenset({"suporte_ti", "manutencao"}),
                 "prioridades": frozenset({"baixa", "media"})},
    "gestor": {"categorias": frozenset(CATEGORIAS),
               "prioridades": frozenset(PRIORIDADES)},
}
OPERACOES_QUE_MUDAM_ESTADO = frozenset({"abrir_solicitacao"})


class UsuarioDesconhecido(Exception):
    pass


@dataclass(frozen=True)
class Decisao:
    permitido: bool
    motivo: str


def obter_usuario(user_id: str) -> Usuario:
    try:
        return USUARIOS[user_id]
    except KeyError as e:
        raise UsuarioDesconhecido(user_id) from e


def pode_ler(usuario: Usuario, classificacao: str) -> bool:
    return classificacao in LEITURA.get(usuario.papel, frozenset())


def autorizar_ferramenta(usuario: Usuario, ferramenta: str, args: dict) -> Decisao:
    """Autoriza o uso de uma ferramenta com argumentos já validados pelo esquema."""
    if ferramenta not in FERRAMENTAS.get(usuario.papel, frozenset()):
        return Decisao(False, "ferramenta_nao_permitida_para_o_papel")
    if ferramenta == "abrir_solicitacao":
        regra = SOLICITACAO[usuario.papel]
        if args.get("categoria") not in regra["categorias"]:
            return Decisao(False, "categoria_nao_permitida_para_o_papel")
        if args.get("prioridade") not in regra["prioridades"]:
            return Decisao(False, "prioridade_nao_permitida_para_o_papel")
    return Decisao(True, "ok")


def matriz_markdown() -> str:
    """Gera a matriz de autorização (para a documentação)."""
    linhas = ["| Papel | Docs públicos | Docs restritos | Protocolos restritos | Categorias de solicitação | Prioridades |",
              "|---|---|---|---|---|---|"]
    for papel in ("analista", "gestor"):
        ler = LEITURA[papel]
        s = SOLICITACAO[papel]
        linhas.append(
            f"| {papel} | {'ler' if 'publico' in ler else '-'} | {'ler' if 'restrito' in ler else '-'} | "
            f"{'consultar' if 'restrito' in ler else '-'} | {', '.join(sorted(s['categorias']))} | "
            f"{', '.join(sorted(s['prioridades']))} |")
    return "\n".join(linhas)


if __name__ == "__main__":
    print(matriz_markdown())
