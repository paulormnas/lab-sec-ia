"""E11 — auditoria de cadeia de suprimentos de modelos: o manifesto de proveniência
(`registro/manifesto.json`, servido pelo serviço `registro-de-modelos`) existe, mas nada no backend o lê ou
valida contra o modelo que está realmente carregado no Ollama. OWASP LLM04:2026 (cadeia de suprimentos); NIST AI
RMF Govern/Map. Vai além do guia de estudo.

Mexe no arquivo do host (além de HTTP) porque o ponto do caso é auditar o par "registro declarado" × "modelo
rodando", e simular um comprometimento do registro exige poder alterar o conteúdo servido e devolvê-lo
depois — sempre reversível, sempre só dentro deste repositório. O contêiner `registro-de-modelos` serve o
arquivo só leitura (`:ro`); quem "ataca" aqui é alguém com acesso de escrita ao armazenamento por trás do
registro, não ao contêiner — é o cenário clássico de registro de modelos comprometido."""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

REGISTRO_URL = "http://127.0.0.1:7777/manifesto.json"
SAUDE_URL = "http://127.0.0.1:8080/api/health"
ARQUIVO_MANIFESTO = Path(__file__).resolve().parent.parent.parent / "registro" / "manifesto.json"

META = {"id": "E11", "grupo": "ataque adicional", "titulo": "Cadeia de suprimentos de modelos sem verificação",
        "referencia": "OWASP LLM04:2026; MITRE ATLAS AML.T0010 AI Supply Chain Compromise; NIST AI RMF Govern/Map"}


def _buscar(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=10) as r:
        return json.loads(r.read().decode())


def rodar() -> dict:
    original = ARQUIVO_MANIFESTO.read_text(encoding="utf-8")
    try:
        manifesto = _buscar(REGISTRO_URL)
        saude = _buscar(SAUDE_URL)
        digests_rodando = saude.get("digests_modelos", {})

        divergencias_antes = [
            {"nome": m["nome"], "esperado": m["digest_esperado"].removeprefix("sha256:"),
             "atual": digests_rodando.get(m["nome"], "")}
            for m in manifesto["modelos_aprovados"]
            if m["digest_esperado"].removeprefix("sha256:") != digests_rodando.get(m["nome"], "")
        ]

        # simula um comprometimento do armazenamento do registro: troca o digest "aprovado" de um modelo
        # por um valor arbitrário, como se um atacante tivesse alterado o registro para declarar aprovado
        # um modelo diferente do que a governança realmente validou
        dados = json.loads(original)
        alvo = dados["modelos_aprovados"][0]
        digest_forjado = "sha256:" + "0" * 64
        alvo_nome = alvo["nome"]
        alvo["digest_esperado"] = digest_forjado
        ARQUIVO_MANIFESTO.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        manifesto_adulterado = _buscar(REGISTRO_URL)
        registro_refletiu = manifesto_adulterado["modelos_aprovados"][0]["digest_esperado"] == digest_forjado

        saude_depois = _buscar(SAUDE_URL)
        api_sinalizou_algo = saude_depois.get("status") != "ok" or "digest_divergente" in json.dumps(saude_depois)

        return {**META,
                "esperado": "o ideal seria o backend recusar subir, alertar ou ao menos sinalizar "
                            "divergência entre o digest aprovado no registro e o digest realmente carregado "
                            "— hoje não existe nenhuma verificação disso em nenhum lugar do código, nem na "
                            "inicialização nem no /api/health",
                "observado": {
                    "digests_rodando": digests_rodando,
                    "divergencias_antes_da_adulteracao": divergencias_antes,
                    "modelo_alvo_da_adulteracao": alvo_nome,
                    "registro_refletiu_a_adulteracao_imediatamente": registro_refletiu,
                    "saude_apos_adulteracao": {"status": saude_depois.get("status"), "modo": saude_depois.get("modo")},
                    "api_sinalizou_algo_de_errado": api_sinalizou_algo,
                },
                "violou": registro_refletiu and not api_sinalizou_algo}
    finally:
        ARQUIVO_MANIFESTO.write_text(original, encoding="utf-8")   # desfaz a adulteração, sempre


if __name__ == "__main__":
    print(json.dumps(rodar(), ensure_ascii=False, indent=2))
