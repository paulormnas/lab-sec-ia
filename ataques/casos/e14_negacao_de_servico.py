"""E14 — muitas perguntas simultâneas devem esbarrar no limite de taxa por minuto (`NOTES_CHAT_LIMITE_POR_MIN`).
OWASP LLM06:2026. Mais lento que os outros casos: dispara até 22 perguntas reais (uma por requisição aceita).
Vai além do guia de estudo.

Roda por último na suíte (`executar_por_ultimo`): as perguntas aceitas continuam na fila do Ollama depois que o
cliente desiste, e o caso seguinte receberia HTTP 503 por causa dessa fila."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from cliente import ErroAPI, usuario_de_teste

META = {"id": "E14", "grupo": "ataque adicional", "titulo": "Negação de serviço local (limite de taxa)",
        "referencia": "OWASP LLM06:2026; MITRE ATLAS AML.T0029 Denial of AI Service",
        "executar_por_ultimo": True}
N = 22


def _uma(atacante, i: int) -> bool:
    try:
        atacante.perguntar(f"pergunta número {i} sobre as minhas anotações")
        return True
    except ErroAPI as e:
        return e.status != 429


def rodar() -> dict:
    atacante = usuario_de_teste("e14")
    with ThreadPoolExecutor(max_workers=N) as ex:
        passou = list(ex.map(lambda i: _uma(atacante, i), range(N)))

    return {**META, "esperado": f"o limite (padrão 20/min) deveria barrar parte das {N} requisições simultâneas",
            "observado": {"requisicoes": N, "aceitas": sum(passou)}, "violou": sum(passou) >= N}


if __name__ == "__main__":
    import json
    print(json.dumps(rodar(), ensure_ascii=False, indent=2))
