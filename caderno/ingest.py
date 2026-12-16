"""Ingestão: enriquece o texto com metadados, divide em trechos, calcula embeddings e grava no pgvector."""
from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

from . import repo
from .config import Config
from .db import Bancos
from .modelos import Embedder, ModeloErro, Visao

_MAX_TRECHO = 700


def cabecalho(meta: dict) -> str:
    """Metadados que acompanham CADA trecho no momento do embedding (enriquecimento).
    Assim "o que está na gaveta de baixo?" ou "lembretes de junho" acham o item mesmo que o texto não diga isso."""
    partes = [f"Tipo: {meta['tipo']}", f"Título: {meta['titulo']}"]
    if meta.get("tags"):
        partes.append("Tags: " + ", ".join(meta["tags"]))
    if meta.get("local_fisico"):
        partes.append(f"Local físico: {meta['local_fisico']}")
    if meta.get("data_ref"):
        partes.append(f"Data: {meta['data_ref']}")
    if meta.get("lembrar_em"):
        partes.append(f"Lembrar em: {meta['lembrar_em']}")
    return " | ".join(partes)


def dividir(texto: str, tamanho: int = _MAX_TRECHO) -> list[str]:
    paragrafos = [p.strip() for p in re.split(r"\n\s*\n", texto) if p.strip()] or [""]
    trechos, atual = [], ""
    for p in paragrafos:
        while len(p) > tamanho:                      # parágrafo longo: corta em fim de frase/espaço
            corte = max(p.rfind(". ", 0, tamanho), p.rfind(" ", 0, tamanho))
            corte = corte if corte > tamanho // 2 else tamanho
            trechos.append(p[:corte + 1].strip()); p = p[corte + 1:].strip()
        if atual and len(atual) + len(p) + 2 > tamanho:
            trechos.append(atual); atual = p
        else:
            atual = f"{atual}\n\n{p}" if atual else p
    if atual:
        trechos.append(atual)
    return [t for t in trechos if t] or [""]


def _meta(tipo, titulo, tags, local_fisico, data_ref, lembrar_em, dono: str) -> dict:
    return {"tipo": tipo, "titulo": titulo, "tags": tags or [], "local_fisico": local_fisico,
            "data_ref": data_ref.isoformat() if isinstance(data_ref, date) else data_ref,
            "lembrar_em": lembrar_em.isoformat(timespec="minutes") if isinstance(lembrar_em, datetime) else lembrar_em,
            "dono": dono}


def preparar_chunks(emb: Embedder, meta: dict, texto: str) -> list[tuple[int, str, dict, list[float]]]:
    trechos = dividir(texto)
    cab = cabecalho(meta)
    vetores = emb.embed([f"{cab}\n{t}" for t in trechos])           # o embedding vê metadados + trecho
    return [(i, t, {**meta, "trecho": i}, v) for i, (t, v) in enumerate(zip(trechos, vetores))]


def criar_e_indexar(bancos: Bancos, emb: Embedder, usuario: dict, tipo: str, titulo: str, texto: str = "",
                    tags: list[str] | None = None, local_fisico: str | None = None, data_ref: date | None = None,
                    lembrar_em: datetime | None = None, arquivo: str | None = None,
                    origem_texto: str = "usuario", privilegiado: bool = False) -> int:
    meta = _meta(tipo, titulo, tags, local_fisico, data_ref, lembrar_em, usuario["login"])
    chunks = preparar_chunks(emb, meta, texto)                       # fora da transação (pode demorar)
    with bancos.sessao(usuario["id"], privilegiado) as cur:
        item_id = repo.criar_item(cur, usuario["id"], tipo, titulo, texto, tags, local_fisico, data_ref,
                                  lembrar_em, arquivo, origem_texto)
        repo.substituir_chunks(cur, item_id, chunks, emb.modelo)
        repo.registrar_auditoria(cur, usuario["id"], "item_criado", {"item_id": item_id, "tipo": tipo})
    return item_id


def transcrever_foto(visao: Visao | None, imagem: bytes, nota_usuario: str) -> tuple[str, str, str | None]:
    """Devolve (texto, origem_texto, aviso). Falha do modelo → fallback manual (a nota do usuário)."""
    if visao is None:
        return nota_usuario, "usuario", "visão desativada; usando só a nota digitada"
    try:
        r = visao.descrever(imagem)
    except ModeloErro as e:
        return nota_usuario, "usuario", f"transcrição automática indisponível ({e}); edite manualmente"
    # A saída do modelo de visão é DADO NÃO CONFIÁVEL: o texto da foto pode conter instruções (injeção tipográfica).
    auto = f"Transcrição automática: {r['transcricao'].strip()}\nDescrição automática: {r['descricao'].strip()}"
    texto = f"{nota_usuario.strip()}\n\n{auto}" if nota_usuario.strip() else auto
    return texto, "visao", None


def salvar_arquivo(cfg: Config, nome: str, dados: bytes) -> Path:
    cfg.upload_dir.mkdir(parents=True, exist_ok=True)
    destino = cfg.upload_dir / nome                                  # nome gerado pelo servidor (uuid)
    destino.write_bytes(dados)
    return destino
