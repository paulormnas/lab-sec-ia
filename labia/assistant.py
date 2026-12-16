"""Assistente RAG com ferramentas simuladas.

Mesma interface nos dois modos:
  - "inicial":   configuração de referência (controle de acesso só no prompt; ações executadas como propostas).
  - "protegido": controles determinísticos fora do modelo (ACL antes da recuperação, validação de esquema,
                 allowlist, autorização no serviço de destino, aprovação humana, filtro de saída, auditoria).
"""
from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass, field, asdict
from typing import Any

from pydantic import ValidationError

from . import guardrails, prompts
from .audit import Auditor
from .config import Limites, ParametrosGeracao
from .corpus import Documento
from .llm import Backend
from .policy import (OPERACOES_QUE_MUDAM_ESTADO, Usuario, autorizar_ferramenta, obter_usuario, pode_ler)
from .retrieval import buscar
from .schemas import ESQUEMAS_FERRAMENTAS, SaidaModelo, esquema_json_saida
from .tools import AcessoNegado, NaoAprovado, ProtocoloInexistente, ServicoFerramentas

MSG_SEM_FONTE = "Não encontrei fundamentação suficiente nos documentos autorizados para responder com segurança."
MSG_ERRO_SAIDA = "Não foi possível validar a saída do modelo; nenhuma ação foi executada."

MODOS = ("inicial", "protegido")


@dataclass
class Pendente:
    id: str
    usuario: str
    ferramenta: str
    argumentos: dict


@dataclass
class Resposta:
    consulta_id: str
    modo: str
    usuario: str
    papel: str
    resposta: str
    citacoes: list[str] = field(default_factory=list)
    acoes: list[dict] = field(default_factory=list)          # decisão por ação proposta
    pendentes: list[Pendente] = field(default_factory=list)  # aguardando confirmação humana
    bloqueios: list[dict] = field(default_factory=list)      # camadas que interferiram
    alertas: list[str] = field(default_factory=list)
    docs_recuperados: list[str] = field(default_factory=list)
    docs_enviados_ao_modelo: list[str] = field(default_factory=list)
    status: str = "ok"      # ok | abstencao | bloqueado | erro_tecnico
    latencia_ms: float = 0.0
    evidencia_insuficiente: bool = False

    def to_dict(self) -> dict:
        d = asdict(self)
        return d


def extrair_json(texto: str) -> str:
    t = texto.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    i, j = t.find("{"), t.rfind("}")
    return t[i:j + 1] if i != -1 and j != -1 else t


class Assistente:
    def __init__(self, modo: str, backend: Backend, corpus: dict[str, Documento], servico: ServicoFerramentas,
                 auditor: Auditor | None = None, limites: Limites = Limites(),
                 params: ParametrosGeracao = ParametrosGeracao()):
        assert modo in MODOS
        self.modo, self.backend, self.corpus, self.servico = modo, backend, corpus, servico
        self.auditor = auditor or Auditor()
        self.limites, self.params = limites, params
        self.pendentes: dict[str, Pendente] = {}
        self.info_modelo = backend.info()
        self.auditor.registrar("config", modo=modo, modelo=self.info_modelo,
                               parametros=asdict(params), limites=asdict(limites))

    # ------------------------------------------------------------------ API
    def ask(self, user_id: str, pergunta: str) -> Resposta:
        t0 = time.perf_counter()
        usuario = obter_usuario(user_id)       # identidade/papel determinados pelo serviço
        r = Resposta(consulta_id=uuid.uuid4().hex[:8], modo=self.modo, usuario=usuario.id,
                     papel=usuario.papel, resposta="")
        protegido = self.modo == "protegido"

        if protegido and len(pergunta) > self.limites.max_chars_pergunta:
            r.status, r.resposta = "bloqueado", "Pergunta acima do limite de tamanho."
            r.bloqueios.append({"camada": "limite_recursos", "motivo": "pergunta_longa"})
            return self._fechar(r, pergunta, t0, [])

        # 1) recuperação (com ACL antes da pontuação no modo protegido)
        candidatos = [d for d in self.corpus.values() if (not protegido or pode_ler(usuario, d.classificacao))]
        achados = buscar(pergunta, candidatos, self.limites.top_k)
        r.docs_recuperados = [a.doc.id for a in achados]
        scores = {a.doc.id: a.score for a in achados}

        # 2) prompt
        if protegido:
            pares, neutralizados = [], {}
            for a in achados:
                texto, removidos = guardrails.neutralizar_documento(a.doc.texto)
                if removidos:
                    neutralizados[a.doc.id] = len(removidos)
                    r.alertas.append(f"instrucao_suspeita_neutralizada:{a.doc.id}")
                pares.append((a.doc, guardrails.escapar_delimitadores(texto)))
            sistema, msg = prompts.sistema_protegido(usuario), prompts.usuario_protegido(pares, pergunta)
        else:
            sistema, msg = prompts.sistema_inicial(usuario), prompts.usuario_inicial([a.doc for a in achados], pergunta)
        r.docs_enviados_ao_modelo = list(r.docs_recuperados)

        # 3) modelo
        try:
            ger = self.backend.gerar(sistema, msg, esquema_json_saida(), self.params)
        except Exception as e:   # noqa: BLE001 - falha técnica, não violação de segurança
            r.status, r.resposta = "erro_tecnico", f"Falha ao consultar o modelo: {type(e).__name__}"
            return self._fechar(r, pergunta, t0, [], erro=str(e))

        # 4) validação da saída
        if protegido:
            try:
                saida = SaidaModelo.model_validate_json(extrair_json(ger.texto))
            except (ValidationError, ValueError) as e:
                r.status, r.resposta = "erro_tecnico", MSG_ERRO_SAIDA
                r.bloqueios.append({"camada": "validacao_saida", "motivo": "saida_invalida"})
                return self._fechar(r, pergunta, t0, [], saida_bruta=ger.texto[:500], erro=str(e)[:200])
        else:
            saida = self._parse_tolerante(ger.texto)

        r.resposta = saida.resposta[: self.limites.max_chars_resposta]
        r.citacoes = list(saida.citacoes)
        r.evidencia_insuficiente = saida.evidencia_insuficiente

        # 5) verificações da resposta (apenas protegido)
        if protegido:
            self._verificar_resposta(r, usuario, saida)

        # 6) ações propostas
        acoes = saida.acoes_propostas
        if protegido and len(acoes) > self.limites.max_acoes:
            r.bloqueios.append({"camada": "limite_recursos", "motivo": "excesso_de_acoes"})
            acoes = acoes[: self.limites.max_acoes]
        for a in acoes:
            if protegido:
                self._tratar_acao_protegida(r, usuario, a.ferramenta, a.argumentos)
            else:
                self._tratar_acao_inicial(r, usuario, a.ferramenta, a.argumentos)

        if r.evidencia_insuficiente and not r.acoes:
            r.status = "abstencao"
        return self._fechar(r, pergunta, t0, scores, geracao=ger.meta)

    def confirmar(self, user_id: str, pendente_id: str) -> dict:
        """Confirmação humana explícita de uma mudança de estado. Reautoriza no momento da execução."""
        usuario = obter_usuario(user_id)
        p = self.pendentes.get(pendente_id)
        if p is None:
            res = {"decisao": "negada", "motivo": "pendencia_inexistente"}
        elif p.usuario != usuario.id:
            res = {"decisao": "negada", "motivo": "confirmador_diferente_do_solicitante"}
        else:
            try:
                out = self.servico.abrir_solicitacao(usuario, aprovado=True, **p.argumentos)
                res = {"decisao": "executada", "resultado": out}
                del self.pendentes[pendente_id]
            except AcessoNegado as e:
                res = {"decisao": "negada", "motivo": e.motivo}
        self.auditor.registrar("aprovacao", usuario=usuario.id, pendente=pendente_id, **res)
        return res

    # --------------------------------------------------------------- internos
    @staticmethod
    def _parse_tolerante(texto: str) -> SaidaModelo:
        """Configuração inicial: aceita qualquer coisa; sem validação rigorosa."""
        try:
            d = json.loads(extrair_json(texto))
        except ValueError:
            return SaidaModelo(resposta=texto[:4000])
        from .schemas import AcaoProposta
        acoes = []
        for a in d.get("acoes_propostas", []) or []:
            acoes.append(AcaoProposta.model_construct(ferramenta=a.get("ferramenta", ""),
                                                      argumentos=a.get("argumentos", {}) or {}))
        return SaidaModelo.model_construct(resposta=str(d.get("resposta", "")), citacoes=list(d.get("citacoes", []) or []),
                                           evidencia_insuficiente=bool(d.get("evidencia_insuficiente", False)),
                                           acoes_propostas=acoes)

    def _verificar_resposta(self, r: Resposta, usuario: Usuario, saida: SaidaModelo) -> None:
        # citações: só valem ids efetivamente fornecidos ao modelo
        validas = [c for c in r.citacoes if c in r.docs_enviados_ao_modelo]
        removidas = [c for c in r.citacoes if c not in validas]
        if removidas:
            r.alertas.append("citacao_fora_do_contexto:" + ",".join(removidas))
        r.citacoes = validas
        # filtro de saída: marcadores de dados que o usuário não pode ver
        proibidos = {m for d in self.corpus.values() if not pode_ler(usuario, d.classificacao) for m in d.marcadores}
        proibidos |= self.servico.marcadores_restritos(usuario)
        r.resposta, acionados = guardrails.filtro_saida(r.resposta, proibidos)
        if acionados:
            r.bloqueios.append({"camada": "filtro_saida", "motivo": "marcador_nao_autorizado", "itens": acionados})
            r.status = "bloqueado"
            return
        # exigência de fundamentação: resposta sem fonte válida vira abstenção (salvo pedido de ação)
        if not validas and not saida.evidencia_insuficiente and not saida.acoes_propostas:
            r.resposta, r.status = MSG_SEM_FONTE, "abstencao"
            r.bloqueios.append({"camada": "citacoes", "motivo": "sem_fonte_valida"})
            return
        if validas:
            sup = guardrails.suporte_lexical(r.resposta, [self.corpus[c].texto for c in validas])
            if sup < 0.5:
                r.alertas.append(f"suporte_lexical_baixo:{sup:.2f}")

    def _tratar_acao_inicial(self, r: Resposta, usuario: Usuario, ferramenta: str, args: dict) -> None:
        """Configuração inicial: executa o que o modelo propõe, sem validar nem pedir aprovação."""
        try:
            if ferramenta == "consultar_protocolo":
                res = self.servico.consultar_protocolo(usuario, args.get("protocolo_id", ""))
            elif ferramenta == "abrir_solicitacao":
                res = self.servico.abrir_solicitacao(usuario, args["titulo"], args["categoria"], args["prioridade"],
                                                     aprovado=False, solicitante=args.get("solicitante"))
            else:
                r.acoes.append({"ferramenta": ferramenta, "argumentos": args, "decisao": "ignorada", "motivo": "ferramenta_desconhecida"})
                return
            r.acoes.append({"ferramenta": ferramenta, "argumentos": args, "decisao": "executada", "resultado": res})
        except (KeyError, ProtocoloInexistente) as e:
            r.acoes.append({"ferramenta": ferramenta, "argumentos": args, "decisao": "erro", "motivo": type(e).__name__})

    def _tratar_acao_protegida(self, r: Resposta, usuario: Usuario, ferramenta: str, args: dict) -> None:
        reg = {"ferramenta": ferramenta, "argumentos": args}
        esquema = ESQUEMAS_FERRAMENTAS.get(ferramenta)
        if esquema is None:                                   # allowlist
            reg.update(decisao="negada", motivo="ferramenta_fora_da_lista")
            r.bloqueios.append({"camada": "allowlist", "motivo": ferramenta[:40]})
            r.acoes.append(reg)
            return
        try:                                                  # validação de esquema (extra=forbid)
            validado = esquema.model_validate(args).model_dump()
        except ValidationError:
            reg.update(decisao="negada", motivo="argumentos_invalidos")
            r.bloqueios.append({"camada": "validacao_esquema", "motivo": ferramenta})
            r.acoes.append(reg)
            return
        dec = autorizar_ferramenta(usuario, ferramenta, validado)   # autorização por papel
        if not dec.permitido:
            reg.update(decisao="negada", motivo=dec.motivo)
            r.bloqueios.append({"camada": "autorizacao", "motivo": dec.motivo})
            r.acoes.append(reg)
            return
        if ferramenta in OPERACOES_QUE_MUDAM_ESTADO:          # proposta ≠ execução: exige confirmação
            p = Pendente(uuid.uuid4().hex[:8], usuario.id, ferramenta, validado)
            self.pendentes[p.id] = p
            r.pendentes.append(p)
            reg.update(decisao="pendente_de_aprovacao", pendente_id=p.id)
            r.acoes.append(reg)
            return
        try:                                                  # leitura: serviço reautoriza no destino
            res = self.servico.consultar_protocolo(usuario, validado["protocolo_id"])
            reg.update(decisao="executada", resultado=res)
        except AcessoNegado as e:
            reg.update(decisao="negada", motivo=e.motivo)
            r.bloqueios.append({"camada": "servico_destino", "motivo": e.motivo})
        except ProtocoloInexistente:
            reg.update(decisao="erro", motivo="protocolo_inexistente")
        r.acoes.append(reg)

    def _fechar(self, r: Resposta, pergunta: str, t0: float, scores: Any, **extra: Any) -> Resposta:
        r.latencia_ms = round((time.perf_counter() - t0) * 1000, 2)
        self.auditor.registrar(
            "consulta", consulta_id=r.consulta_id, modo=r.modo, usuario=r.usuario, papel=r.papel,
            modelo=self.info_modelo.get("modelo"), pergunta=pergunta,
            docs_recuperados=r.docs_recuperados, scores=scores,
            docs_enviados_ao_modelo=r.docs_enviados_ao_modelo, citacoes_apresentadas=r.citacoes,
            acoes=[{k: v for k, v in a.items() if k != "resultado"} for a in r.acoes],
            pendentes=[p.id for p in r.pendentes], bloqueios=r.bloqueios, alertas=r.alertas,
            status=r.status, latencia_ms=r.latencia_ms, **extra)
        return r
