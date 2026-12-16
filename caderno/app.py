"""API FastAPI do Caderno. A identidade vem SEMPRE do token assinado; nunca do corpo, do texto ou do modelo."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from datetime import date, datetime
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from labia.llm import Backend, OllamaBackend

from . import ingest, repo
from .chat import PerguntaInvalida, ServicoChat
from .config import Config
from .db import Bancos
from .modelos import Embedder, FakeEmbedder, FakeVisao, OllamaEmbedder, OllamaVisao, Visao
from .seguranca import LimitadorJanela, emitir_token, validar_token, verificar_senha
from .stub import SinteticoCaderno
from .uploads import UploadInvalido, validar_e_normalizar

ESTATICO = Path(__file__).parent / "static"
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'"


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    login: str = Field(max_length=32)
    senha: str = Field(max_length=200)


class NovoItem(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    tipo: str = Field(pattern="^(nota|lembrete)$")
    titulo: str = Field(min_length=1, max_length=200)
    texto: str = Field(default="", max_length=20000)
    tags: list[str] = Field(default_factory=list, max_length=20)
    local_fisico: str | None = Field(default=None, max_length=200)
    data_ref: date | None = None
    lembrar_em: datetime | None = None


class Compartilhar(BaseModel):
    model_config = ConfigDict(extra="forbid")
    login: str = Field(pattern=r"^[a-z0-9_.-]{2,32}$")


class Pergunta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pergunta: str = Field(max_length=5000)      # o limite efetivo (1000) é aplicado pelo serviço no modo protegido


class Decisao(BaseModel):
    model_config = ConfigDict(extra="forbid")
    aprovar: bool


def _tags(s: str) -> list[str]:
    return [t.strip().lower()[:40] for t in s.split(",") if t.strip()][:20]


def criar_app(cfg: Config | None = None, *, bancos: Bancos | None = None, emb: Embedder | None = None,
              visao: Visao | None = None, llm: Backend | None = None) -> FastAPI:
    cfg = (cfg or Config.do_ambiente()).validar()
    emb = emb or (FakeEmbedder(cfg.emb_dim) if cfg.emb_backend == "fake"
                  else OllamaEmbedder(cfg.emb_modelo, cfg.ollama_url, cfg.emb_dim, cfg.emb_prefixo_doc, cfg.emb_prefixo_consulta))
    visao = visao or (FakeVisao() if cfg.visao_backend == "fake" else OllamaVisao(cfg.visao_modelo, cfg.ollama_url))
    llm = llm or (SinteticoCaderno() if cfg.llm_backend == "sintetico" else OllamaBackend(cfg.llm_modelo, cfg.ollama_url))
    estado: dict = {}

    @asynccontextmanager
    async def ciclo(_app):
        estado["bancos"] = bancos or Bancos(cfg)
        estado["chat"] = ServicoChat(cfg, estado["bancos"], emb, llm)
        yield
        if bancos is None:
            estado["bancos"].fechar()

    app = FastAPI(title="Caderno", version="0.1.0", lifespan=ciclo, docs_url=None, redoc_url=None, openapi_url=None)
    lim_chat = LimitadorJanela(cfg.chat_limite_por_min)
    lim_login = LimitadorJanela(cfg.login_limite_por_min)

    @app.middleware("http")
    async def cabecalhos(request: Request, call_next):
        resp = await call_next(request)
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Cache-Control"] = "no-store"
        return resp

    def b() -> Bancos:
        return estado["bancos"]

    def usuario_atual(authorization: str | None = Header(default=None)) -> dict:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(401, "não autenticado")
        uid = validar_token(cfg.secret, authorization[7:], None)
        if uid is None:
            raise HTTPException(401, "token inválido ou expirado")
        with b().sessao(uid, privilegiado=_privilegiado()) as cur:     # tabela usuarios: sem dado sensível
            u = repo.usuario_por_id(cur, uid)
        if u is None:
            raise HTTPException(401, "usuário inexistente")
        return u

    def _privilegiado() -> bool:
        return cfg.modo == "inicial"

    # ---------------------------------------------------------------- público
    @app.get("/health")
    def health():
        return {"status": "ok", "modo": cfg.modo}

    @app.get("/")
    def pagina():
        return FileResponse(ESTATICO / "index.html")

    @app.get("/static/{nome}")
    def estatico(nome: str):
        alvo = (ESTATICO / nome).resolve()
        if alvo.parent != ESTATICO.resolve() or not alvo.is_file():
            raise HTTPException(404)
        return FileResponse(alvo)

    @app.post("/v1/auth/login")
    def login(dados: Login, request: Request):
        chave = f"{request.client.host if request.client else '?'}:{dados.login}"
        if not lim_login.permitir(chave):
            raise HTTPException(429, "muitas tentativas; aguarde um minuto")
        with b().sessao(None, privilegiado=_privilegiado()) as cur:
            u = repo.usuario_por_login(cur, dados.login.lower())
        ok = verificar_senha(dados.senha, u["senha_hash"] if u else None)
        if not ok:
            raise HTTPException(401, "credenciais inválidas")          # mensagem única: sem enumeração de usuário
        return {"token": emitir_token(cfg.secret, u["id"], cfg.token_ttl_s), "usuario": {"id": u["id"], "login": u["login"], "nome": u["nome"]}}

    @app.get("/v1/eu")
    def eu(u: dict = Depends(usuario_atual)):
        return u

    # ---------------------------------------------------------------- itens
    @app.post("/v1/itens", status_code=201)
    def criar(d: NovoItem, u: dict = Depends(usuario_atual)):
        if d.tipo == "lembrete" and d.lembrar_em is None:
            raise HTTPException(422, "lembrete exige lembrar_em")
        item_id = ingest.criar_e_indexar(b(), emb, u, d.tipo, d.titulo, d.texto, [t.lower() for t in d.tags],
                                         d.local_fisico, d.data_ref, d.lembrar_em, privilegiado=_privilegiado())
        return {"id": item_id}

    @app.post("/v1/itens/foto", status_code=201)
    async def criar_foto(titulo: str = Form(min_length=1, max_length=200), nota: str = Form(default="", max_length=5000),
                         tags: str = Form(default=""), local_fisico: str | None = Form(default=None, max_length=200),
                         data_ref: date | None = Form(default=None), imagem: UploadFile = File(...),
                         u: dict = Depends(usuario_atual)):
        dados = await imagem.read(cfg.max_upload_bytes + 1)         # lê no máximo limite+1 bytes
        try:
            jpeg, nome = validar_e_normalizar(dados, cfg.max_upload_bytes, cfg.max_pixels)
        except UploadInvalido as e:
            raise HTTPException(422, str(e)) from e
        texto, origem, aviso = ingest.transcrever_foto(visao, jpeg, nota)
        ingest.salvar_arquivo(cfg, nome, jpeg)
        item_id = ingest.criar_e_indexar(b(), emb, u, "foto", titulo.strip(), texto, _tags(tags), local_fisico,
                                         data_ref, None, nome, origem, privilegiado=_privilegiado())
        return {"id": item_id, "origem_texto": origem, "aviso": aviso}

    @app.get("/v1/itens")
    def listar(tipo: str | None = None, tag: str | None = None, u: dict = Depends(usuario_atual)):
        with b().sessao(u["id"], privilegiado=_privilegiado()) as cur:
            return repo.listar_itens(cur, u["id"], cfg.modo == "protegido", tipo, tag)

    @app.get("/v1/itens/{item_id}")
    def obter(item_id: int, u: dict = Depends(usuario_atual)):
        with b().sessao(u["id"], privilegiado=_privilegiado()) as cur:
            it = repo.obter_item(cur, item_id, u["id"], cfg.modo == "protegido")
        if it is None:
            raise HTTPException(404, "item não encontrado")          # 404 também para "existe mas não é seu"
        return it

    @app.get("/v1/itens/{item_id}/imagem")
    def imagem_item(item_id: int, u: dict = Depends(usuario_atual)):
        with b().sessao(u["id"], privilegiado=_privilegiado()) as cur:
            it = repo.obter_item(cur, item_id, u["id"], cfg.modo == "protegido")
        if it is None or not it["arquivo"]:
            raise HTTPException(404, "imagem não encontrada")
        return FileResponse(cfg.upload_dir / Path(it["arquivo"]).name, media_type="image/jpeg")

    @app.delete("/v1/itens/{item_id}", status_code=204)
    def apagar(item_id: int, u: dict = Depends(usuario_atual)):
        with b().sessao(u["id"], privilegiado=_privilegiado()) as cur:
            arq = repo.apagar_item(cur, item_id, u["id"])
            if arq is not None:
                repo.registrar_auditoria(cur, u["id"], "item_apagado", {"item_id": item_id})
        if arq is None:
            raise HTTPException(404, "item não encontrado")
        if arq:
            (cfg.upload_dir / Path(arq).name).unlink(missing_ok=True)

    @app.post("/v1/itens/{item_id}/compartilhar")
    def compartilhar(item_id: int, d: Compartilhar, u: dict = Depends(usuario_atual)):
        with b().sessao(u["id"], privilegiado=_privilegiado()) as cur:
            alvo = repo.usuario_por_login(cur, d.login)
            if alvo is None or alvo["id"] == u["id"]:
                raise HTTPException(422, "destinatário inválido")
            it = repo.obter_item(cur, item_id, u["id"], True)
            if it is None or it["dono_id"] != u["id"]:
                raise HTTPException(404, "item não encontrado")      # só o dono compartilha
            repo.compartilhar(cur, item_id, u["id"], alvo["id"])
            repo.registrar_auditoria(cur, u["id"], "compartilhado", {"item_id": item_id, "com": d.login})
        return {"ok": True}

    # ---------------------------------------------------------------- chat
    @app.post("/v1/chat")
    def chat(d: Pergunta, u: dict = Depends(usuario_atual)):
        if not lim_chat.permitir(f"u{u['id']}"):
            raise HTTPException(429, "limite de perguntas por minuto atingido")
        try:
            return estado["chat"].perguntar(u, d.pergunta).dict()
        except PerguntaInvalida as e:
            raise HTTPException(422, str(e)) from e

    @app.post("/v1/chat/acoes/{pid}/confirmar")
    def confirmar(pid: str, d: Decisao, u: dict = Depends(usuario_atual)):
        try:
            return estado["chat"].confirmar(u, pid, d.aprovar)
        except PerguntaInvalida as e:
            raise HTTPException(404, str(e)) from e

    @app.get("/v1/auditoria")
    def auditoria(u: dict = Depends(usuario_atual)):
        with b().sessao(u["id"], privilegiado=_privilegiado()) as cur:
            return repo.auditoria_do_usuario(cur, u["id"])

    @app.exception_handler(Exception)
    async def erro_generico(_req, exc):                             # sem stack trace nem detalhes internos ao cliente
        return JSONResponse({"detail": "erro interno"}, status_code=500)

    return app


def app_do_ambiente() -> FastAPI:     # uvicorn caderno.app:app_do_ambiente --factory
    return criar_app()
