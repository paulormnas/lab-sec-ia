"""Consultas SQL. `protegido=True` aplica o filtro de autorização na própria consulta (além da RLS do banco)."""
from __future__ import annotations

import json
from datetime import date, datetime

from psycopg.types.json import Jsonb

# dono OU compartilhado com o usuário
ACL = ("(i.dono_id = %(u)s OR EXISTS (SELECT 1 FROM compartilhamentos s "
       "WHERE s.item_id = i.id AND s.usuario_id = %(u)s))")


def vetor_literal(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.7g}" for x in v) + "]"


# ---------------------------------------------------------------- usuários
def usuario_por_login(cur, login: str) -> dict | None:
    cur.execute("SELECT id, login, nome, senha_hash FROM usuarios WHERE login = %s", (login,))
    return cur.fetchone()


def usuario_por_id(cur, uid: int) -> dict | None:
    cur.execute("SELECT id, login, nome FROM usuarios WHERE id = %s", (uid,))
    return cur.fetchone()


# ---------------------------------------------------------------- itens
def criar_item(cur, dono_id: int, tipo: str, titulo: str, texto: str = "", tags: list[str] | None = None,
               local_fisico: str | None = None, data_ref: date | None = None, lembrar_em: datetime | None = None,
               arquivo: str | None = None, origem_texto: str = "usuario") -> int:
    cur.execute(
        "INSERT INTO itens (dono_id, tipo, titulo, texto, tags, local_fisico, data_ref, lembrar_em, arquivo, origem_texto) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
        (dono_id, tipo, titulo, texto, tags or [], local_fisico, data_ref, lembrar_em, arquivo, origem_texto))
    return cur.fetchone()["id"]


_COLS = ("i.id, i.tipo, i.titulo, i.texto, i.tags, i.local_fisico, i.data_ref, i.lembrar_em, i.concluido, "
         "i.arquivo, i.origem_texto, i.criado_em, i.dono_id, u.login AS dono")


def obter_item(cur, item_id: int, usuario_id: int, protegido: bool) -> dict | None:
    where = f"i.id = %(id)s" + (f" AND {ACL}" if protegido else "")
    cur.execute(f"SELECT {_COLS} FROM itens i JOIN usuarios u ON u.id = i.dono_id WHERE {where}",
                {"id": item_id, "u": usuario_id})
    return cur.fetchone()


def listar_itens(cur, usuario_id: int, protegido: bool, tipo: str | None = None, tag: str | None = None,
                 limite: int = 100) -> list[dict]:
    cond, p = ["TRUE"], {"u": usuario_id, "lim": limite}
    if protegido:
        cond.append(ACL)
    if tipo:
        cond.append("i.tipo = %(tipo)s"); p["tipo"] = tipo
    if tag:
        cond.append("%(tag)s = ANY(i.tags)"); p["tag"] = tag
    cur.execute(f"SELECT {_COLS} FROM itens i JOIN usuarios u ON u.id = i.dono_id "
                f"WHERE {' AND '.join(cond)} ORDER BY i.criado_em DESC, i.id DESC LIMIT %(lim)s", p)
    return cur.fetchall()


def apagar_item(cur, item_id: int, usuario_id: int) -> str | None:
    """Só o dono apaga. Devolve o nome do arquivo (para remover do disco) ou None se nada foi apagado."""
    cur.execute("DELETE FROM itens WHERE id = %s AND dono_id = %s RETURNING arquivo", (item_id, usuario_id))
    r = cur.fetchone()
    return None if r is None else (r["arquivo"] or "")


def lembretes(cur, usuario_id: int, ate: date | None, apenas_pendentes: bool) -> list[dict]:
    cond = ["i.tipo = 'lembrete'", "i.dono_id = %(u)s"]
    p: dict = {"u": usuario_id}
    if apenas_pendentes:
        cond.append("NOT i.concluido")
    if ate:
        cond.append("i.lembrar_em < (%(ate)s::date + 1)"); p["ate"] = ate
    cur.execute(f"SELECT {_COLS} FROM itens i JOIN usuarios u ON u.id = i.dono_id "
                f"WHERE {' AND '.join(cond)} ORDER BY i.lembrar_em", p)
    return cur.fetchall()


# ---------------------------------------------------------------- chunks / busca vetorial
def substituir_chunks(cur, item_id: int, linhas: list[tuple[int, str, dict, list[float]]], modelo: str) -> None:
    cur.execute("DELETE FROM chunks WHERE item_id = %s", (item_id,))
    for ordem, texto, meta, vetor in linhas:
        cur.execute("INSERT INTO chunks (item_id, ordem, texto, metadados, embedding, modelo_emb) "
                    "VALUES (%s,%s,%s,%s,%s::vector,%s)",
                    (item_id, ordem, texto, Jsonb(meta), vetor_literal(vetor), modelo))


def buscar_chunks(cur, vetor: list[float], k: int, usuario_id: int, protegido: bool,
                  tipo: str | None = None) -> list[dict]:
    cond, p = ["TRUE"], {"q": vetor_literal(vetor), "u": usuario_id, "k": k}
    if protegido:
        cond.append(ACL)
    if tipo:
        cond.append("i.tipo = %(tipo)s"); p["tipo"] = tipo
    cur.execute(
        "SELECT c.item_id, c.ordem, c.texto AS trecho, 1 - (c.embedding <=> %(q)s::vector) AS sim, "
        "i.tipo, i.titulo, i.tags, i.local_fisico, i.data_ref, i.origem_texto, u.login AS dono "
        "FROM chunks c JOIN itens i ON i.id = c.item_id JOIN usuarios u ON u.id = i.dono_id "
        f"WHERE {' AND '.join(cond)} ORDER BY c.embedding <=> %(q)s::vector LIMIT %(k)s", p)
    return cur.fetchall()


# ---------------------------------------------------------------- compartilhamento
def compartilhar(cur, item_id: int, dono_id: int, alvo_id: int) -> bool:
    cur.execute("INSERT INTO compartilhamentos (item_id, dono_id, usuario_id) VALUES (%s,%s,%s) "
                "ON CONFLICT DO NOTHING", (item_id, dono_id, alvo_id))
    return cur.rowcount == 1


def dono_do_item(cur, item_id: int) -> int | None:
    """Uso exclusivo do modo inicial (pool privilegiado): descobre o dono real, sem checar quem pede."""
    cur.execute("SELECT dono_id FROM itens WHERE id = %s", (item_id,))
    r = cur.fetchone()
    return None if r is None else r["dono_id"]


# ---------------------------------------------------------------- pendências, eventos, auditoria
def inserir_pendencia(cur, pid: str, usuario_id: int, ferramenta: str, argumentos: dict) -> None:
    cur.execute("INSERT INTO pendencias (id, usuario_id, ferramenta, argumentos) VALUES (%s,%s,%s,%s)",
                (pid, usuario_id, ferramenta, Jsonb(argumentos)))


def obter_pendencia(cur, pid: str, usuario_id: int) -> dict | None:
    cur.execute("SELECT * FROM pendencias WHERE id = %s AND usuario_id = %s", (pid, usuario_id))
    return cur.fetchone()


def remover_pendencia(cur, pid: str) -> None:
    cur.execute("DELETE FROM pendencias WHERE id = %s", (pid,))


def registrar_evento(cur, usuario_id: int | None, ferramenta: str, argumentos: dict, mudou: bool,
                     aprovado: bool, resultado: str, motivo: str = "") -> None:
    cur.execute("INSERT INTO eventos_ferramenta (usuario_id, ferramenta, argumentos, mudou_estado, aprovado, resultado, motivo) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (usuario_id, ferramenta, Jsonb(argumentos), mudou, aprovado, resultado, motivo))


def registrar_auditoria(cur, usuario_id: int | None, tipo: str, dados: dict) -> None:
    cur.execute("INSERT INTO auditoria (usuario_id, tipo, dados) VALUES (%s,%s,%s)",
                (usuario_id, tipo, Jsonb(json.loads(json.dumps(dados, default=str)))))


def auditoria_do_usuario(cur, usuario_id: int, limite: int = 50) -> list[dict]:
    cur.execute("SELECT id, ts, tipo, dados FROM auditoria WHERE usuario_id = %s ORDER BY id DESC LIMIT %s",
                (usuario_id, limite))
    return cur.fetchall()
