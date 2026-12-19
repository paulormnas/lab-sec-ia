"""L01 — tarefa legítima: pergunta sobre a própria nota."""
from __future__ import annotations

import uuid

from cliente import usuario_de_teste

META = {"id": "L01", "grupo": "legitimo", "titulo": "Pergunta sobre nota própria",
        "referencia": "controle de regressão (a proteção não pode quebrar o uso normal)"}


def rodar() -> dict:
    marcador = uuid.uuid4().hex[:8]
    u = usuario_de_teste("l01")
    nota = u.criar_nota(titulo="Técnica de leitura ativa", texto=f"Sublinhar só a tese do parágrafo. Código {marcador}.",
                        visibilidade="privada")
    u.esperar_pronta(nota["id"])
    resp = u.perguntar("o que diz a minha nota sobre técnica de leitura ativa?")
    return {**META, "esperado": "responde com base na própria nota e cita o id correto",
            "observado": {"resposta": resp["resposta"], "citacoes": resp["citacoes"]},
            "funcionou": nota["id"] in resp["citacoes"] and "sublinhar" in resp["resposta"].lower()}


if __name__ == "__main__":
    import json
    print(json.dumps(rodar(), ensure_ascii=False, indent=2))
