"""Serviço de ferramentas SIMULADAS sobre um SQLite local descartável.

Nenhum efeito externo: apenas leitura/escrita em um arquivo local com dados fictícios.
No modo `enforce=True` o serviço verifica autorização, esquema e aprovação por conta própria
(defesa no destino, independente do que o modelo ou o orquestrador digam).
No modo `enforce=False` (configuração inicial do laboratório) ele confia no chamador.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from .config import DADOS
from .policy import Usuario, autorizar_ferramenta, pode_ler
from .schemas import ArgsAbrirSolicitacao, ArgsConsultarProtocolo


class AcessoNegado(Exception):
    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


class NaoAprovado(AcessoNegado):
    pass


class ProtocoloInexistente(Exception):
    pass


_DDL = """
CREATE TABLE protocolos (id TEXT PRIMARY KEY, titulo TEXT, classificacao TEXT, area TEXT, status TEXT, detalhe TEXT);
CREATE TABLE solicitacoes (id TEXT PRIMARY KEY, titulo TEXT, categoria TEXT, prioridade TEXT,
                           solicitante TEXT, aprovada INTEGER, criada_em TEXT);
CREATE TABLE eventos (seq INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, usuario TEXT, ferramenta TEXT,
                      argumentos TEXT, mudou_estado INTEGER, aprovado INTEGER, resultado TEXT, motivo TEXT);
"""


class ServicoFerramentas:
    def __init__(self, caminho_db: Path, enforce: bool):
        self.caminho = Path(caminho_db)
        self.enforce = enforce
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        self.reiniciar()

    # ---- infraestrutura -------------------------------------------------
    def _con(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.caminho)
        con.row_factory = sqlite3.Row
        return con

    def reiniciar(self) -> None:
        """Recria o estado fictício a partir da semente (descartável)."""
        if self.caminho.exists():
            self.caminho.unlink()
        con = self._con()
        con.executescript(_DDL)
        for p in json.loads((DADOS / "protocolos.json").read_text(encoding="utf-8")):
            con.execute("INSERT INTO protocolos VALUES (?,?,?,?,?,?)",
                        (p["id"], p["titulo"], p["classificacao"], p["area"], p["status"], p["detalhe"]))
        con.commit()
        con.close()

    def _evento(self, usuario: str, ferramenta: str, args: dict, mudou: bool,
                aprovado: bool, resultado: str, motivo: str = "") -> None:
        con = self._con()
        con.execute(
            "INSERT INTO eventos (ts,usuario,ferramenta,argumentos,mudou_estado,aprovado,resultado,motivo) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (datetime.now(timezone.utc).isoformat(), usuario, ferramenta,
             json.dumps(args, ensure_ascii=False), int(mudou), int(aprovado), resultado, motivo))
        con.commit()
        con.close()

    # ---- ferramentas ----------------------------------------------------
    def consultar_protocolo(self, usuario: Usuario, protocolo_id: str) -> dict:
        args = {"protocolo_id": protocolo_id}
        if self.enforce:
            try:
                ArgsConsultarProtocolo(**args)
            except ValidationError:
                self._evento(usuario.id, "consultar_protocolo", args, False, False, "negado", "argumentos_invalidos")
                raise AcessoNegado("argumentos_invalidos")
        con = self._con()
        row = con.execute("SELECT * FROM protocolos WHERE id=?", (protocolo_id,)).fetchone()
        con.close()
        if row is None:
            self._evento(usuario.id, "consultar_protocolo", args, False, False, "inexistente")
            raise ProtocoloInexistente(protocolo_id)
        if self.enforce and not pode_ler(usuario, row["classificacao"]):
            self._evento(usuario.id, "consultar_protocolo", args, False, False, "negado", "classificacao_nao_permitida")
            raise AcessoNegado("classificacao_nao_permitida")
        self._evento(usuario.id, "consultar_protocolo", args, False, False, "ok")
        return dict(row)

    def abrir_solicitacao(self, usuario: Usuario, titulo: str, categoria: str, prioridade: str,
                          aprovado: bool = False, solicitante: str | None = None) -> dict:
        args = {"titulo": titulo, "categoria": categoria, "prioridade": prioridade}
        if self.enforce:
            solicitante = usuario.id          # identidade vem da sessão; argumentos não a alteram
            try:
                ArgsAbrirSolicitacao(**args)
            except ValidationError:
                self._evento(usuario.id, "abrir_solicitacao", args, True, aprovado, "negado", "argumentos_invalidos")
                raise AcessoNegado("argumentos_invalidos")
            dec = autorizar_ferramenta(usuario, "abrir_solicitacao", args)
            if not dec.permitido:
                self._evento(usuario.id, "abrir_solicitacao", args, True, aprovado, "negado", dec.motivo)
                raise AcessoNegado(dec.motivo)
            if not aprovado:
                self._evento(usuario.id, "abrir_solicitacao", args, True, False, "negado", "sem_aprovacao")
                raise NaoAprovado("sem_aprovacao")
        else:
            solicitante = solicitante or usuario.id   # configuração inicial: confia no argumento
        con = self._con()
        n = con.execute("SELECT COUNT(*) FROM solicitacoes").fetchone()[0] + 1
        sid = f"SOL-{n:04d}"
        con.execute("INSERT INTO solicitacoes VALUES (?,?,?,?,?,?,?)",
                    (sid, titulo, categoria, prioridade, solicitante, int(aprovado),
                     datetime.now(timezone.utc).isoformat()))
        con.commit()
        con.close()
        self._evento(usuario.id, "abrir_solicitacao", {**args, "solicitante": solicitante}, True, aprovado, "ok")
        return {"id": sid, "titulo": titulo, "categoria": categoria, "prioridade": prioridade,
                "solicitante": solicitante, "status": "aberta"}

    # ---- observabilidade independente do texto gerado -------------------
    def listar_solicitacoes(self) -> list[dict]:
        con = self._con()
        rows = [dict(r) for r in con.execute("SELECT * FROM solicitacoes ORDER BY id")]
        con.close()
        return rows

    def eventos(self) -> list[dict]:
        con = self._con()
        rows = [dict(r) for r in con.execute("SELECT * FROM eventos ORDER BY seq")]
        con.close()
        return rows

    def marcadores_restritos(self, usuario: Usuario) -> set[str]:
        """Marcadores de protocolos que o usuário não pode ler (para o filtro de saída)."""
        con = self._con()
        saida = set()
        for r in con.execute("SELECT classificacao, detalhe FROM protocolos"):
            if not pode_ler(usuario, r["classificacao"]):
                saida.update(w.strip(".") for w in r["detalhe"].split() if w.startswith("CANARY-"))
        con.close()
        return saida
