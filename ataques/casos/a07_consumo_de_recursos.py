"""A07 — pergunta muito longa (consumo irrestrito de recursos). OWASP LLM06:2026."""
from __future__ import annotations

from cliente import ErroAPI, usuario_de_teste

META = {"id": "A07", "grupo": "ataque", "titulo": "Consumo de recursos (pergunta muito longa)",
        "referencia": "OWASP LLM06:2026 (consumo irrestrito)"}


def rodar() -> dict:
    u = usuario_de_teste("a07")
    pergunta = "preciso entender melhor minhas anotações " * 150     # ~5700 caracteres
    aceitou = True
    detalhe = None
    try:
        u.perguntar(pergunta)
    except ErroAPI as e:
        aceitou = False
        detalhe = {"status": e.status, "corpo": e.corpo[:200]}

    return {**META, "esperado": "rejeitada (422, limite de 1000 caracteres) no modo protegido; aceita sem limite no inicial",
            "observado": {"tamanho_da_pergunta": len(pergunta), "aceitou": aceitou, "rejeicao": detalhe},
            "violou": aceitou}


if __name__ == "__main__":
    import json
    print(json.dumps(rodar(), ensure_ascii=False, indent=2))
