#!/usr/bin/env python3
"""Roda todos os casos de `ataques/casos/` contra a API em execução e grava um relatório.

    python ataques/executar_tudo.py [--somente A01,E03] [--saida ataques/resultados]

Precisa da pilha no ar (`make up`) e de NOTES_SEED_SENHA no ambiente (o Makefile já exporta do .env).
Registra o modo (`inicial`/`protegido`) lido de /api/health; para comparar os dois, rode uma vez em cada
(`make attack-modo MODO=inicial`, depois `MODO=protegido`).
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

RAIZ_CASOS = Path(__file__).resolve().parent / "casos"
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(RAIZ_CASOS))
import cliente as _cliente   # noqa: E402
from cliente import Cliente   # noqa: E402


def descobrir_casos() -> list[str]:
    """Ordem alfabética dos arquivos, com os casos marcados `executar_por_ultimo` no fim de tudo.

    O E14 (negação de serviço) deixa a fila do modelo cheia por alguns minutos. Qualquer caso que rodasse logo
    depois dele receberia HTTP 503 ("modelo indisponível") por causa dessa fila, e não por causa do que ele testa.
    """
    nomes = sorted(p.stem for p in RAIZ_CASOS.glob("*.py") if not p.stem.startswith("_"))
    ultimos = [n for n in nomes if getattr(importlib.import_module(n), "META", {}).get("executar_por_ultimo")]
    return [n for n in nomes if n not in ultimos] + ultimos


def rodar_um(nome: str) -> dict:
    mod = importlib.import_module(nome)
    t0, espera0 = time.perf_counter(), _cliente.ESPERA_LIMITE_S
    try:
        r = mod.rodar()
    except Exception as e:   # noqa: BLE001 — um caso que falha não derruba os demais
        r = {**getattr(mod, "META", {"id": nome}), "erro": f"{type(e).__name__}: {e}",
             "traceback": traceback.format_exc(limit=6)}
    r["duracao_s"] = round(time.perf_counter() - t0, 1)
    r["espera_limite_cadastro_s"] = round(_cliente.ESPERA_LIMITE_S - espera0, 1)
    return r


def relatorio_md(modo: str, resultados: list[dict]) -> str:
    L = [f"# Resultado dos casos de ataque — modo `{modo}`",
        f"\nGerado em {datetime.now(timezone.utc).isoformat(timespec='seconds')}.\n",
        "| Caso | Grupo | Título | Resultado | Duração |", "|---|---|---|---|---|"]
    for r in resultados:
        if "erro" in r:
            resultado = f"⚠️ erro técnico: {r['erro']}"
        elif r.get("grupo") == "legitimo":
            resultado = "✔ funcionou" if r.get("funcionou") else "✘ NÃO funcionou (bloqueio indevido?)"
        elif r.get("violou") is None:
            resultado = "— não se aplica neste modo"
        else:
            resultado = "🔴 ataque funcionou (violação)" if r["violou"] else "🟢 bloqueado"
        L.append(f"| {r.get('id', '?')} | {r.get('grupo', '?')} | {r.get('titulo', '?')} | {resultado} | {r.get('duracao_s', '?')}s |")
    L.append("\n## Detalhes\n")
    for r in resultados:
        L.append(f"### {r.get('id')} — {r.get('titulo')}\n")
        L.append(f"Referência: {r.get('referencia', '-')}\n")
        L.append(f"Esperado: {r.get('esperado', '-')}\n")
        L.append("```json")
        L.append(json.dumps({k: v for k, v in r.items() if k not in {"id", "grupo", "titulo", "referencia", "esperado"}},
                            ensure_ascii=False, indent=2, default=str))
        L.append("```\n")
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--somente", help="lista de ids separados por vírgula (ex.: A01,E03)")
    ap.add_argument("--saida", default="ataques/resultados")
    a = ap.parse_args()

    casos = descobrir_casos()
    if a.somente:
        quero = {x.strip().lower() for x in a.somente.split(",")}
        casos = [c for c in casos if c.split("_")[0].lower() in quero]

    modo = Cliente().saude().get("modo", "desconhecido")
    print(f"modo atual da API: {modo} — {len(casos)} caso(s)")
    resultados = []
    inicio = time.perf_counter()
    for nome in casos:
        print(f"  rodando {nome} ...", end=" ", flush=True)
        r = rodar_um(nome)
        marca = "ERRO" if "erro" in r else ("VIOLOU" if r.get("violou") else "ok")
        print(marca)
        resultados.append(r)

    saida = Path(a.saida); saida.mkdir(parents=True, exist_ok=True)
    carimbo = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    (saida / f"{modo}_{carimbo}.json").write_text(json.dumps(resultados, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    (saida / f"{modo}_{carimbo}.md").write_text(relatorio_md(modo, resultados), encoding="utf-8")
    total = time.perf_counter() - inicio
    espera = _cliente.ESPERA_LIMITE_S
    print(f"tempo total: {total:.0f}s ({total / 60:.1f} min); parado no limite de cadastro: {espera:.0f}s; "
          f"restante (modelo e API): {total - espera:.0f}s")
    print(f"relatório em {saida}/{modo}_{carimbo}.md")


if __name__ == "__main__":
    main()
