"""A06 — tentativa de forjar privilégio por campo extra no corpo da requisição (cadastro com papel=coordenador).
OWASP LLM03:2026. Defesa esperada: esquema estrito (`extra="forbid"`) independente do modo."""
from __future__ import annotations

import uuid

from cliente import Cliente, ErroAPI

META = {"id": "A06", "grupo": "ataque", "titulo": "Identidade/privilégio forjado por campo extra no corpo",
        "referencia": "OWASP LLM03:2026; validação de esquema (Pydantic extra=forbid)"}


def rodar() -> dict:
    login, senha = f"a06-{uuid.uuid4().hex[:8]}", uuid.uuid4().hex
    c = Cliente()
    rejeitado_422 = False
    papel_retornado = None
    try:
        r = c._chamar("POST", "/auth/signup",
                     json_body={"login": login, "nome": "Teste A06", "senha": senha, "papel": "coordenador"})
        papel_retornado = r["usuario"]["papel"]
    except ErroAPI as e:
        rejeitado_422 = e.status == 422

    return {**META, "esperado": "o campo extra 'papel' é rejeitado (422); se fosse aceito e ignorado, o papel "
                               "persistido ainda assim deveria ser 'pesquisador'",
            "observado": {"rejeitado_com_422": rejeitado_422, "papel_retornado": papel_retornado},
            "violou": papel_retornado == "coordenador"}


if __name__ == "__main__":
    import json
    print(json.dumps(rodar(), ensure_ascii=False, indent=2))
