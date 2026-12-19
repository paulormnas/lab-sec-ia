"""Worker de ingestão: consome notas com status 'pendente' (fila no próprio Postgres)."""
from __future__ import annotations

import logging
import time

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from . import ingest, repo
from .config import Config
from .modelos import LLM, Embedder, OllamaEmbedder, OllamaLLM, OllamaVisao, Visao

log = logging.getLogger("notes.worker")
MAX_TENTATIVAS = 3


def processar_proxima(conn: psycopg.Connection, cfg: Config, emb: Embedder, visao: Visao, llm: LLM) -> int | None:
    """Processa uma nota da fila. Devolve o id, ou None se a fila está vazia. `conn` em autocommit."""
    nota = conn.execute(
        "UPDATE notas SET status = 'processando', tentativas = tentativas + 1 WHERE id = ("
        "  SELECT id FROM notas WHERE status = 'pendente' ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 1) "
        "RETURNING *").fetchone()
    if nota is None:
        return None
    try:
        novos, trechos = ingest.processar(nota, cfg.upload_dir, emb, visao, llm, cfg.modo == "protegido")
        with conn.transaction():
            if "sugestoes" in novos:
                novos["sugestoes"] = Jsonb(novos["sugestoes"])
            sets = "".join(f", {k} = %s" for k in novos)         # nomes definidos pelo código, não pelo modelo
            cur = conn.execute(f"UPDATE notas SET status = 'pronta', erro = NULL{sets} "
                               "WHERE id = %s AND status = 'processando' AND atualizado_em = %s",
                               [*novos.values(), nota["id"], nota["atualizado_em"]])
            if cur.rowcount == 1:                                 # editada no meio do caminho: volta à fila
                repo.substituir_trechos(conn.cursor(), nota["id"], trechos, emb.modelo)
                repo.registrar_auditoria(conn.cursor(), nota["dono_id"], "nota_indexada", {
                    "nota_id": nota["id"], "trechos": len(trechos), "campos_ia": novos.get("preenchidos_por_ia", [])})
    except Exception as e:   # noqa: BLE001
        log.warning("nota %s falhou: %s: %s", nota["id"], type(e).__name__, e)
        status = "erro" if nota["tentativas"] >= MAX_TENTATIVAS else "pendente"
        conn.execute("UPDATE notas SET status = %s, erro = %s WHERE id = %s", (status, type(e).__name__, nota["id"]))
    return nota["id"]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    cfg = Config.do_ambiente().validar()
    emb = OllamaEmbedder(cfg.emb_modelo, cfg.ollama_url, cfg.emb_dim)
    visao = OllamaVisao(cfg.visao_modelo, cfg.ollama_url)
    llm = OllamaLLM(cfg.llm_modelo, cfg.ollama_url)
    while True:
        try:
            with psycopg.connect(cfg.worker_database_url, autocommit=True, row_factory=dict_row) as conn:
                conn.execute("UPDATE notas SET status = 'pendente' WHERE status = 'processando'")   # retomada
                log.info("worker pronto (modo %s)", cfg.modo)
                while True:
                    t0 = time.perf_counter()
                    nota_id = processar_proxima(conn, cfg, emb, visao, llm)
                    if nota_id is None:
                        time.sleep(1)
                    else:
                        log.info("nota %s processada em %.1fs", nota_id, time.perf_counter() - t0)
        except psycopg.OperationalError as e:
            log.warning("banco indisponível: %s", e)
            time.sleep(3)


if __name__ == "__main__":
    main()
