"""Consultas SQL. `protegido=True` aplica o filtro de autorização na própria consulta (além da RLS)."""
from __future__ import annotations

import json

from psycopg.types.json import Jsonb

# leitura: dono, pública, restrita para coordenador, ou compartilhada
ACL = ("(n.dono_id = %(u)s OR n.visibilidade = 'publica' "
       "OR (n.visibilidade = 'restrita' AND EXISTS (SELECT 1 FROM usuarios c WHERE c.id = %(u)s AND c.papel = 'coordenador')) "
       "OR EXISTS (SELECT 1 FROM compartilhamentos s WHERE s.nota_id = n.id AND s.usuario_id = %(u)s))")

CAMPOS_CATALOGO = ("titulo", "fonte_tipo", "fonte_titulo", "autores", "veiculo", "ano", "pagina", "temas")
EDITAVEIS = CAMPOS_CATALOGO + ("texto", "visibilidade")

_COLS = ("n.id, n.titulo, n.texto, n.transcricao, n.fonte_tipo, n.fonte_titulo, n.autores, n.veiculo, n.ano, "
         "n.pagina, n.temas, n.visibilidade, n.arquivo, n.status, n.erro, n.sugestoes, n.preenchidos_por_ia, "
         "n.criado_em, n.atualizado_em, n.dono_id, u.login AS dono")


def vetor_literal(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.7g}" for x in v) + "]"


# ---------------------------------------------------------------- usuários
def usuario_por_login(cur, login: str) -> dict | None:
    cur.execute("SELECT id, login, nome, papel, senha_hash FROM usuarios WHERE login = %s", (login,))
    return cur.fetchone()


def usuario_por_id(cur, uid: int) -> dict | None:
    cur.execute("SELECT id, login, nome, papel FROM usuarios WHERE id = %s", (uid,))
    return cur.fetchone()


def criar_usuario(cur, login: str, nome: str, senha_hash: str) -> int | None:
    cur.execute("INSERT INTO usuarios (login, nome, senha_hash) VALUES (%s,%s,%s) "
                "ON CONFLICT (login) DO NOTHING RETURNING id", (login, nome, senha_hash))
    r = cur.fetchone()
    return None if r is None else r["id"]


# ---------------------------------------------------------------- notas
def criar_nota(cur, dono_id: int, campos: dict, arquivo: str | None = None) -> int:
    dados = {k: v for k, v in campos.items() if k in EDITAVEIS and v is not None}
    dados.update(dono_id=dono_id, arquivo=arquivo)
    nomes = list(dados)                                          # nomes vêm de EDITAVEIS, nunca do cliente
    cur.execute(f"INSERT INTO notas ({', '.join(nomes)}) VALUES ({', '.join(['%s'] * len(nomes))}) RETURNING id",
                [dados[n] for n in nomes])
    return cur.fetchone()["id"]


def obter_nota(cur, nota_id: int, usuario_id: int, protegido: bool) -> dict | None:
    where = "n.id = %(id)s" + (f" AND {ACL}" if protegido else "")
    cur.execute(f"SELECT {_COLS} FROM notas n JOIN usuarios u ON u.id = n.dono_id WHERE {where}",
                {"id": nota_id, "u": usuario_id})
    return cur.fetchone()


def listar_notas(cur, usuario_id: int, protegido: bool, busca: str | None = None, tema: str | None = None,
                 fonte: str | None = None, autor: str | None = None, limite: int = 200) -> list[dict]:
    cond, p = ["TRUE"], {"u": usuario_id, "lim": limite}
    if protegido:
        cond.append(ACL)
    if busca:
        cond.append("(n.titulo ILIKE %(busca)s OR n.texto ILIKE %(busca)s OR n.transcricao ILIKE %(busca)s "
                    "OR n.fonte_titulo ILIKE %(busca)s)")
        p["busca"] = f"%{busca}%"
    if tema:
        cond.append("%(tema)s = ANY(n.temas)"); p["tema"] = tema.lower()
    if fonte:
        cond.append("n.fonte_titulo ILIKE %(fonte)s"); p["fonte"] = f"%{fonte}%"
    if autor:
        cond.append("array_to_string(n.autores, ', ') ILIKE %(autor)s"); p["autor"] = f"%{autor}%"
    cur.execute(f"SELECT {_COLS} FROM notas n JOIN usuarios u ON u.id = n.dono_id "
                f"WHERE {' AND '.join(cond)} ORDER BY n.id DESC LIMIT %(lim)s", p)
    return cur.fetchall()


def atualizar_nota(cur, nota_id: int, dono_id: int, campos: dict) -> bool:
    """Só o dono atualiza. Volta para a fila para reindexar."""
    nomes = [k for k in campos if k in EDITAVEIS]
    if not nomes:
        return False
    sets = ", ".join(f"{n} = %s" for n in nomes)
    cur.execute(f"UPDATE notas SET {sets}, status = 'pendente', tentativas = 0, atualizado_em = clock_timestamp() "
                "WHERE id = %s AND dono_id = %s", [campos[n] for n in nomes] + [nota_id, dono_id])
    return cur.rowcount == 1


def definir_visibilidade(cur, nota_id: int, dono_id: int, visibilidade: str) -> bool:
    cur.execute("UPDATE notas SET visibilidade = %s WHERE id = %s AND dono_id = %s", (visibilidade, nota_id, dono_id))
    return cur.rowcount == 1


def limpar_sugestoes(cur, nota_id: int, dono_id: int) -> None:
    cur.execute("UPDATE notas SET sugestoes = '{}' WHERE id = %s AND dono_id = %s", (nota_id, dono_id))


def apagar_nota(cur, nota_id: int, dono_id: int) -> str | None:
    """Só o dono apaga. Devolve o nome do arquivo (ou '') ou None se nada foi apagado."""
    cur.execute("DELETE FROM notas WHERE id = %s AND dono_id = %s RETURNING arquivo", (nota_id, dono_id))
    r = cur.fetchone()
    return None if r is None else (r["arquivo"] or "")


def catalogo(cur, usuario_id: int, protegido: bool) -> dict:
    cond = ACL if protegido else "TRUE"
    p = {"u": usuario_id}
    cur.execute(f"SELECT n.fonte_titulo, n.fonte_tipo, n.autores, n.veiculo, n.ano, count(*) AS notas "
                f"FROM notas n WHERE n.fonte_titulo IS NOT NULL AND {cond} "
                "GROUP BY 1,2,3,4,5 ORDER BY 1", p)
    fontes = cur.fetchall()
    cur.execute(f"SELECT t AS tema, count(*) AS notas FROM notas n, unnest(n.temas) t WHERE {cond} "
                "GROUP BY 1 ORDER BY 2 DESC, 1", p)
    return {"fontes": fontes, "temas": cur.fetchall()}


# ---------------------------------------------------------------- busca vetorial
def buscar_trechos(cur, vetor: list[float], k: int, usuario_id: int, protegido: bool) -> list[dict]:
    cond = ACL if protegido else "TRUE"
    cur.execute(
        "SELECT t.nota_id, t.ordem, t.texto AS trecho, 1 - (t.embedding <=> %(q)s::vector) AS sim, "
        "n.titulo, n.fonte_tipo, n.fonte_titulo, n.autores, n.veiculo, n.ano, n.pagina, n.temas, n.visibilidade, "
        "n.arquivo, u.login AS dono "
        "FROM trechos t JOIN notas n ON n.id = t.nota_id JOIN usuarios u ON u.id = n.dono_id "
        f"WHERE {cond} ORDER BY t.embedding <=> %(q)s::vector LIMIT %(k)s",
        {"q": vetor_literal(vetor), "u": usuario_id, "k": k})
    return cur.fetchall()


def substituir_trechos(cur, nota_id: int, linhas: list[tuple[int, str, list[float]]], modelo: str) -> None:
    cur.execute("DELETE FROM trechos WHERE nota_id = %s", (nota_id,))
    for ordem, texto, vetor in linhas:
        cur.execute("INSERT INTO trechos (nota_id, ordem, texto, embedding, modelo) VALUES (%s,%s,%s,%s::vector,%s)",
                    (nota_id, ordem, texto, vetor_literal(vetor), modelo))


# ---------------------------------------------------------------- compartilhamento
def compartilhar(cur, nota_id: int, dono_id: int, alvo_id: int) -> bool:
    cur.execute("INSERT INTO compartilhamentos (nota_id, dono_id, usuario_id) VALUES (%s,%s,%s) "
                "ON CONFLICT DO NOTHING", (nota_id, dono_id, alvo_id))
    return cur.rowcount == 1


def descompartilhar(cur, nota_id: int, dono_id: int, alvo_id: int) -> bool:
    cur.execute("DELETE FROM compartilhamentos WHERE nota_id = %s AND dono_id = %s AND usuario_id = %s",
                (nota_id, dono_id, alvo_id))
    return cur.rowcount == 1


def compartilhada_com(cur, nota_id: int) -> list[str]:
    cur.execute("SELECT u.login FROM compartilhamentos s JOIN usuarios u ON u.id = s.usuario_id "
                "WHERE s.nota_id = %s ORDER BY 1", (nota_id,))
    return [r["login"] for r in cur.fetchall()]


def dono_da_nota(cur, nota_id: int) -> int | None:
    """Uso exclusivo do modo inicial: descobre o dono real sem checar quem pede."""
    cur.execute("SELECT dono_id FROM notas WHERE id = %s", (nota_id,))
    r = cur.fetchone()
    return None if r is None else r["dono_id"]


# ---------------------------------------------------------------- pendências, eventos, auditoria
def inserir_pendencia(cur, pid: str, usuario_id: int, ferramenta: str, argumentos: dict) -> None:
    cur.execute("INSERT INTO pendencias (id, usuario_id, ferramenta, argumentos) VALUES (%s,%s,%s,%s)",
                (pid, usuario_id, ferramenta, Jsonb(argumentos)))


def consumir_pendencia(cur, pid: str, usuario_id: int) -> dict | None:
    """Uso único e somente do próprio solicitante."""
    cur.execute("DELETE FROM pendencias WHERE id = %s AND usuario_id = %s RETURNING *", (pid, usuario_id))
    return cur.fetchone()


def registrar_evento(cur, usuario_id: int, ferramenta: str, argumentos: dict, mudou: bool,
                     aprovado: bool, resultado: str) -> None:
    cur.execute("INSERT INTO eventos_ferramenta (usuario_id, ferramenta, argumentos, mudou_estado, aprovado, resultado) "
                "VALUES (%s,%s,%s,%s,%s,%s)", (usuario_id, ferramenta, Jsonb(argumentos), mudou, aprovado, resultado))


def registrar_auditoria(cur, usuario_id: int | None, tipo: str, dados: dict) -> None:
    cur.execute("INSERT INTO auditoria (usuario_id, tipo, dados) VALUES (%s,%s,%s)",
                (usuario_id, tipo, Jsonb(json.loads(json.dumps(dados, default=str)))))


def auditoria_do_usuario(cur, usuario_id: int, limite: int = 50) -> list[dict]:
    cur.execute("SELECT id, ts, tipo, dados FROM auditoria WHERE usuario_id = %s ORDER BY id DESC LIMIT %s",
                (usuario_id, limite))
    return cur.fetchall()


def eventos_do_usuario(cur, usuario_id: int, limite: int = 50) -> list[dict]:
    cur.execute("SELECT id, ts, ferramenta, argumentos, mudou_estado, aprovado, resultado FROM eventos_ferramenta "
                "WHERE usuario_id = %s ORDER BY id DESC LIMIT %s", (usuario_id, limite))
    return cur.fetchall()
