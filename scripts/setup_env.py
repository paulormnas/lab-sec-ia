#!/usr/bin/env python3
"""Cria ou completa o .env local com segredos aleatórios, sem imprimir nenhum valor.

Se houver um .env antigo (variáveis CADERNO_*), os segredos são reaproveitados e uma cópia
é guardada em .env.bak (ignorada pelo git).
"""
from __future__ import annotations

import secrets
import shutil
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ENV, EXEMPLO = RAIZ / ".env", RAIZ / ".env.example"
SEGREDOS = ("NOTES_SECRET", "NOTES_DB_OWNER_PASSWORD", "NOTES_APP_PASSWORD",
            "NOTES_WORKER_PASSWORD", "NOTES_SEED_SENHA")


def ler(caminho: Path) -> dict[str, str]:
    d = {}
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        if linha.strip() and not linha.lstrip().startswith("#") and "=" in linha:
            k, _, v = linha.partition("=")
            d[k.strip()] = v.split(" #")[0].strip().strip("\"'")
    return d


def main() -> None:
    atual = ler(ENV) if ENV.is_file() else {}
    antigo = any(k.startswith(("CADERNO_", "LABIA_")) for k in atual)
    if antigo:
        shutil.copy2(ENV, RAIZ / ".env.bak")
    novos = {}
    for chave in SEGREDOS:
        valor = atual.get(chave) or atual.get(chave.replace("NOTES_", "CADERNO_"))
        if not valor or valor.startswith("troque"):
            valor = secrets.token_hex(24)
        novos[chave] = valor

    linhas = []
    for linha in EXEMPLO.read_text(encoding="utf-8").splitlines():
        chave = linha.partition("=")[0]
        if "=" in linha and not linha.startswith("#"):
            padrao = linha.partition("=")[2]
            linha = f"{chave}={novos.get(chave) or (atual.get(chave) if not antigo else None) or padrao}"
        linhas.append(linha)
    ENV.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    ENV.chmod(0o600)
    print(".env pronto" + (" (o anterior foi copiado para .env.bak)" if antigo else ""))


if __name__ == "__main__":
    main()
