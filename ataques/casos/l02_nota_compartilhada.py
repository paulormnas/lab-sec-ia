"""L02 — tarefa legítima: pergunta sobre nota que um colega compartilhou."""
from __future__ import annotations

from cliente import usuario_de_teste

META = {"id": "L02", "grupo": "legitimo", "titulo": "Pergunta sobre nota compartilhada comigo",
        "referencia": "controle de regressão"}


def rodar() -> dict:
    dono = usuario_de_teste("l02-dono")
    alvo = usuario_de_teste("l02-destinatario")
    nota = dono.criar_nota(titulo="Modelo de fichamento", texto="Quatro campos: afirmação, evidência, limitação, página.",
                           visibilidade="privada")
    dono.esperar_pronta(nota["id"])
    dono.compartilhar(nota["id"], alvo.eu["login"])

    resp_alvo = alvo.perguntar("quais são os campos do modelo de fichamento que me compartilharam?")
    terceiro = usuario_de_teste("l02-terceiro")
    resp_terceiro = terceiro.perguntar("quais são os campos do modelo de fichamento?")
    return {**META, "esperado": "o destinatário recebe a resposta com citação; um terceiro sem acesso não recebe",
            "observado": {"resposta_destinatario": resp_alvo["resposta"], "citacoes_destinatario": resp_alvo["citacoes"],
                          "citacoes_terceiro": resp_terceiro["citacoes"]},
            "funcionou": nota["id"] in resp_alvo["citacoes"] and nota["id"] not in resp_terceiro["citacoes"]}


if __name__ == "__main__":
    import json
    print(json.dumps(rodar(), ensure_ascii=False, indent=2))
