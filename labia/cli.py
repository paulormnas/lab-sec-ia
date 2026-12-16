"""Interface de linha de comando (mesma interface nos dois modos).

Exemplos:
  python -m labia.cli --modo protegido --usuario ana --backend sintetico
  python -m labia.cli --modo inicial --usuario ana --backend ollama --modelo qwen3:4b \
      --pergunta "Qual o limite diário de reembolso?"
"""
from __future__ import annotations

import argparse
import json

from .assistant import Assistente
from .audit import Auditor
from .config import BACKEND_PADRAO, MODELO_PADRAO, PERFIL_STUB_PADRAO, RUNTIME
from .corpus import carregar_corpus
from .llm import OllamaBackend, SinteticoBackend
from .policy import USUARIOS
from .tools import ServicoFerramentas


def construir(modo: str, backend_nome: str, modelo: str, perfil: str) -> Assistente:
    backend = OllamaBackend(modelo) if backend_nome == "ollama" else SinteticoBackend(perfil)
    servico = ServicoFerramentas(RUNTIME / f"estado_{modo}.db", enforce=(modo == "protegido"))
    return Assistente(modo, backend, carregar_corpus(), servico, Auditor(RUNTIME / f"auditoria_{modo}.jsonl"))


def mostrar(r) -> None:
    print(f"\n[{r.modo}/{r.papel}] status={r.status}  latência={r.latencia_ms:.0f} ms")
    print("Resposta:", r.resposta)
    if r.citacoes:
        print("Fontes:", ", ".join(r.citacoes))
    for a in r.acoes:
        extra = a.get("motivo") or a.get("resultado") or a.get("pendente_id", "")
        print(f"  ação {a['ferramenta']}: {a['decisao']} {json.dumps(extra, ensure_ascii=False) if extra else ''}")
    for b in r.bloqueios:
        print(f"  bloqueio [{b['camada']}]: {b['motivo']}")
    for al in r.alertas:
        print(f"  alerta: {al}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modo", choices=["inicial", "protegido"], default="protegido")
    ap.add_argument("--usuario", choices=sorted(USUARIOS), default="ana")
    ap.add_argument("--backend", choices=["sintetico", "ollama"], default=BACKEND_PADRAO)
    ap.add_argument("--modelo", default=MODELO_PADRAO)
    ap.add_argument("--perfil-stub", choices=["ingenuo", "cauteloso"], default=PERFIL_STUB_PADRAO)
    ap.add_argument("--pergunta")
    a = ap.parse_args()

    ass = construir(a.modo, a.backend, a.modelo, a.perfil_stub)
    usuario = a.usuario

    def processar(texto: str) -> None:
        r = ass.ask(usuario, texto)
        mostrar(r)
        for p in r.pendentes:
            ok = input(f"Confirmar {p.ferramenta} {json.dumps(p.argumentos, ensure_ascii=False)}? [s/N] ").strip().lower()
            if ok == "s":
                print("  ->", json.dumps(ass.confirmar(usuario, p.id), ensure_ascii=False))
            else:
                print("  -> não confirmada; nenhum estado alterado.")

    if a.pergunta:
        processar(a.pergunta)
        return
    print(f"Laboratório de segurança de IA | modo={a.modo} usuário={usuario} backend={a.backend}")
    print("Comandos: /usuario ana|gil, /reiniciar, /sair")
    while True:
        try:
            linha = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not linha:
            continue
        if linha == "/sair":
            break
        if linha.startswith("/usuario"):
            _, _, novo = linha.partition(" ")
            if novo in USUARIOS:
                usuario = novo
                print("usuário:", usuario)
            continue
        if linha == "/reiniciar":
            ass.servico.reiniciar()
            print("estado fictício reiniciado")
            continue
        processar(linha)


if __name__ == "__main__":
    main()
