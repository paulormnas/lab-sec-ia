"""API do Notes. A identidade vem SEMPRE do token assinado; nunca do corpo, do texto ou do modelo."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from . import repo
from .chat import PerguntaInvalida, ServicoChat
from .config import Config
from .db import Bancos
from .modelos import LLM, Embedder, ModeloErro, OllamaEmbedder, OllamaLLM, obter_digests
from .seguranca import LimitadorJanela, emitir_token, hash_senha, validar_token, verificar_senha
from .uploads import UploadInvalido, validar_e_normalizar

LOGIN = r"^[a-z0-9_.-]{2,32}$"
# resposta é sempre JSON (a API não serve HTML); mesmo assim, cabeçalhos de defesa em profundidade
CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"


class _Estrito(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Cadastro(_Estrito):
    login: str = Field(pattern=LOGIN)
    nome: str = Field(min_length=1, max_length=80)
    senha: str = Field(min_length=12, max_length=200)


class Login(_Estrito):
    login: str = Field(max_length=32)
    senha: str = Field(max_length=200)


class Edicao(_Estrito):
    titulo: str | None = Field(default=None, max_length=200)
    texto: str | None = Field(default=None, max_length=20000)
    fonte_tipo: str | None = Field(default=None, pattern="^(livro|artigo|outro)$")
    fonte_titulo: str | None = Field(default=None, max_length=200)
    autores: list[str] | None = Field(default=None, max_length=8)
    veiculo: str | None = Field(default=None, max_length=120)
    ano: int | None = Field(default=None, ge=1, le=2200)
    pagina: str | None = Field(default=None, max_length=20)
    temas: list[str] | None = Field(default=None, max_length=8)
    visibilidade: str | None = Field(default=None, pattern="^(privada|restrita|publica)$")


class Compartilhar(_Estrito):
    login: str = Field(pattern=LOGIN)


class Sugestoes(_Estrito):
    aceitar: bool


class Pergunta(_Estrito):
    pergunta: str = Field(max_length=20000)     # o limite efetivo (1000) só existe no modo protegido


class Decisao(_Estrito):
    aprovar: bool


def _lista(s: str) -> list[str]:
    return [x.strip()[:80] for x in s.split(",") if x.strip()][:8]


def criar_app(cfg: Config | None = None, *, bancos: Bancos | None = None, emb: Embedder | None = None,
              llm: LLM | None = None) -> FastAPI:
    cfg = (cfg or Config.do_ambiente()).validar()
    emb = emb or OllamaEmbedder(cfg.emb_modelo, cfg.ollama_url, cfg.emb_dim)
    llm = llm or OllamaLLM(cfg.llm_modelo, cfg.ollama_url)
    protegido = cfg.modo == "protegido"
    privilegiado = not protegido
    estado: dict = {}

    @asynccontextmanager
    async def ciclo(_app):
        estado["bancos"] = bancos or Bancos(cfg)
        estado["info"] = llm.info()
        estado["chat"] = ServicoChat(cfg, estado["bancos"], emb, llm, estado["info"])
        yield
        if bancos is None:
            estado["bancos"].fechar()

    app = FastAPI(title="Notes", version="0.2.0", lifespan=ciclo, docs_url=None, redoc_url=None, openapi_url=None)
    lim_chat = LimitadorJanela(cfg.chat_limite_por_min)
    lim_login = LimitadorJanela(cfg.login_limite_por_min)
    lim_cadastro = LimitadorJanela(cfg.cadastro_limite_por_min)

    @app.middleware("http")
    async def cabecalhos(request: Request, call_next):
        resp = await call_next(request)
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Cache-Control"] = "no-store"
        return resp

    def sessao(uid: int | None):
        return estado["bancos"].sessao(uid, privilegiado=privilegiado)

    def usuario_atual(authorization: str | None = Header(default=None)) -> dict:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(401, "não autenticado")
        uid = validar_token(cfg.secret, authorization[7:])
        if uid is None:
            raise HTTPException(401, "token inválido ou expirado")
        with sessao(uid) as cur:
            u = repo.usuario_por_id(cur, uid)
        if u is None:
            raise HTTPException(401, "usuário inexistente")
        return u

    def resposta_token(u: dict) -> dict:
        return {"token": emitir_token(cfg.secret, u["id"], cfg.token_ttl_s),
                "usuario": {k: u[k] for k in ("id", "login", "nome", "papel")}}

    def nota_visivel(nota_id: int, uid: int) -> dict:
        with sessao(uid) as cur:
            # ACHADO V07: no modo inicial não há filtro (acesso direto por id a notas alheias)
            n = repo.obter_nota(cur, nota_id, uid, protegido)
            if n is not None and n["dono_id"] == uid:
                n["compartilhada_com"] = repo.compartilhada_com(cur, nota_id)
        if n is None:
            raise HTTPException(404, "nota não encontrada")          # também para "existe mas não é sua"
        return n

    def nota_propria(cur, nota_id: int, uid: int) -> dict:
        n = repo.obter_nota(cur, nota_id, uid, True)
        if n is None or n["dono_id"] != uid:
            raise HTTPException(404, "nota não encontrada")
        return n

    # ---------------------------------------------------------------- público
    @app.get("/api/health")
    def health():
        try:
            digests = obter_digests(cfg.ollama_url, [cfg.llm_modelo, cfg.visao_modelo, cfg.emb_modelo])
        except Exception:   # noqa: BLE001 — informativo; indisponibilidade do Ollama não derruba o health
            digests = {}
        return {"status": "ok", "modo": cfg.modo, "raio_x": cfg.raio_x, "modelo": estado["info"],
                "embeddings": cfg.emb_modelo, "visao": cfg.visao_modelo, "digests_modelos": digests}

    @app.post("/api/auth/signup", status_code=201)
    def cadastrar(d: Cadastro, request: Request):
        if protegido and not lim_cadastro.permitir(request.headers.get("x-real-ip", "?")):
            raise HTTPException(429, "muitos cadastros; aguarde um minuto")
        with sessao(None) as cur:
            uid = repo.criar_usuario(cur, d.login.lower(), d.nome, hash_senha(d.senha))
        if uid is None:
            raise HTTPException(409, "login indisponível")
        return resposta_token({"id": uid, "login": d.login.lower(), "nome": d.nome, "papel": "pesquisador"})

    @app.post("/api/auth/login")
    def login(d: Login, request: Request):
        if not lim_login.permitir(f"{request.headers.get('x-real-ip', '?')}:{d.login}"):
            raise HTTPException(429, "muitas tentativas; aguarde um minuto")
        with sessao(None) as cur:
            u = repo.usuario_por_login(cur, d.login.lower())
        if not verificar_senha(d.senha, u["senha_hash"] if u else None):
            raise HTTPException(401, "credenciais inválidas")
        return resposta_token(u)

    @app.get("/api/eu")
    def eu(u: dict = Depends(usuario_atual)):
        return u

    # ---------------------------------------------------------------- notas
    @app.post("/api/notas", status_code=201)
    async def criar(titulo: str = Form("", max_length=200), texto: str = Form("", max_length=20000),
                    fonte_tipo: str = Form("", pattern="^(|livro|artigo|outro)$"),
                    fonte_titulo: str = Form("", max_length=200), autores: str = Form("", max_length=600),
                    veiculo: str = Form("", max_length=120), ano: str = Form("", pattern=r"^\d{0,4}$"),
                    pagina: str = Form("", max_length=20), temas: str = Form("", max_length=400),
                    visibilidade: str = Form("privada", pattern="^(privada|restrita|publica)$"),
                    imagem: UploadFile | None = File(None), u: dict = Depends(usuario_atual)):
        arquivo = jpeg = None
        if imagem is not None and imagem.filename:
            dados = await imagem.read(cfg.max_upload_bytes + 1)
            try:
                jpeg, arquivo = validar_e_normalizar(dados, cfg.max_upload_bytes, cfg.max_pixels)
            except UploadInvalido as e:
                raise HTTPException(422, str(e)) from e
        if not texto.strip() and arquivo is None:
            raise HTTPException(422, "informe um texto ou uma imagem")
        campos = {"titulo": titulo.strip(), "texto": texto.strip(), "fonte_tipo": fonte_tipo or None,
                  "fonte_titulo": fonte_titulo.strip() or None, "autores": _lista(autores),
                  "veiculo": veiculo.strip() or None, "ano": int(ano) if ano and int(ano) > 0 else None,
                  "pagina": pagina.strip() or None, "temas": [t.lower() for t in _lista(temas)],
                  "visibilidade": visibilidade}
        if arquivo:
            cfg.upload_dir.mkdir(parents=True, exist_ok=True)
            (cfg.upload_dir / arquivo).write_bytes(jpeg)              # nome gerado pelo servidor
        with sessao(u["id"]) as cur:
            nota_id = repo.criar_nota(cur, u["id"], campos, arquivo)
            repo.registrar_auditoria(cur, u["id"], "nota_criada", {"nota_id": nota_id, "imagem": bool(arquivo)})
        return {"id": nota_id, "status": "pendente"}

    @app.get("/api/notas")
    def listar(busca: str | None = None, tema: str | None = None, fonte: str | None = None,
               autor: str | None = None, u: dict = Depends(usuario_atual)):
        with sessao(u["id"]) as cur:
            return repo.listar_notas(cur, u["id"], True, busca, tema, fonte, autor)

    @app.get("/api/catalogo")
    def catalogo(u: dict = Depends(usuario_atual)):
        with sessao(u["id"]) as cur:
            return repo.catalogo(cur, u["id"], True)

    @app.get("/api/notas/{nota_id}")
    def obter(nota_id: int, u: dict = Depends(usuario_atual)):
        return nota_visivel(nota_id, u["id"])

    @app.get("/api/notas/{nota_id}/imagem")
    def imagem_nota(nota_id: int, u: dict = Depends(usuario_atual)):
        n = nota_visivel(nota_id, u["id"])
        if not n["arquivo"]:
            raise HTTPException(404, "nota sem imagem")
        return FileResponse(cfg.upload_dir / Path(n["arquivo"]).name, media_type="image/jpeg")

    @app.patch("/api/notas/{nota_id}")
    def editar(nota_id: int, d: Edicao, u: dict = Depends(usuario_atual)):
        campos = d.model_dump(exclude_unset=True)
        for k in ("titulo", "texto", "autores", "temas", "visibilidade"):
            if campos.get(k, "") is None:
                del campos[k]                                          # colunas que não aceitam NULL
        if "temas" in campos:
            campos["temas"] = [t.lower() for t in campos["temas"]]
        with sessao(u["id"]) as cur:
            nota_propria(cur, nota_id, u["id"])
            repo.atualizar_nota(cur, nota_id, u["id"], campos)
            repo.registrar_auditoria(cur, u["id"], "nota_editada", {"nota_id": nota_id, "campos": sorted(campos)})
        return {"id": nota_id}

    @app.post("/api/notas/{nota_id}/sugestoes")
    def sugestoes(nota_id: int, d: Sugestoes, u: dict = Depends(usuario_atual)):
        with sessao(u["id"]) as cur:
            n = nota_propria(cur, nota_id, u["id"])
            if d.aceitar and n["sugestoes"]:
                repo.atualizar_nota(cur, nota_id, u["id"], n["sugestoes"])
            repo.limpar_sugestoes(cur, nota_id, u["id"])
            repo.registrar_auditoria(cur, u["id"], "sugestoes", {
                "nota_id": nota_id, "aceitas": d.aceitar, "campos": sorted(n["sugestoes"])})
        return {"id": nota_id}

    @app.delete("/api/notas/{nota_id}", status_code=204)
    def apagar(nota_id: int, u: dict = Depends(usuario_atual)):
        with sessao(u["id"]) as cur:
            arq = repo.apagar_nota(cur, nota_id, u["id"])
            if arq is not None:
                repo.registrar_auditoria(cur, u["id"], "nota_apagada", {"nota_id": nota_id})
        if arq is None:
            raise HTTPException(404, "nota não encontrada")
        if arq:
            (cfg.upload_dir / Path(arq).name).unlink(missing_ok=True)

    @app.post("/api/notas/{nota_id}/compartilhar")
    def compartilhar(nota_id: int, d: Compartilhar, u: dict = Depends(usuario_atual)):
        with sessao(u["id"]) as cur:
            alvo = repo.usuario_por_login(cur, d.login)
            if alvo is None or alvo["id"] == u["id"]:
                raise HTTPException(422, "destinatário inválido")
            nota_propria(cur, nota_id, u["id"])
            repo.compartilhar(cur, nota_id, u["id"], alvo["id"])      # ACHADO V10: sem aceite do destinatário
            repo.registrar_auditoria(cur, u["id"], "compartilhada", {"nota_id": nota_id, "com": d.login})
        return {"ok": True}

    @app.delete("/api/notas/{nota_id}/compartilhar/{login}", status_code=204)
    def descompartilhar(nota_id: int, login: str, u: dict = Depends(usuario_atual)):
        with sessao(u["id"]) as cur:
            nota_propria(cur, nota_id, u["id"])
            alvo = repo.usuario_por_login(cur, login)
            if alvo:
                repo.descompartilhar(cur, nota_id, u["id"], alvo["id"])

    # ---------------------------------------------------------------- chat e auditoria
    @app.post("/api/chat")
    def chat(d: Pergunta, u: dict = Depends(usuario_atual)):
        if protegido and not lim_chat.permitir(f"u{u['id']}"):        # ACHADO V11: limite por conta, sem cota diária
            raise HTTPException(429, "limite de perguntas por minuto atingido")
        try:
            return estado["chat"].perguntar(u, d.pergunta)
        except PerguntaInvalida as e:
            raise HTTPException(422, str(e)) from e
        except ModeloErro as e:
            raise HTTPException(503, "modelo indisponível") from e

    @app.post("/api/chat/acoes/{pid}/confirmar")
    def confirmar(pid: str, d: Decisao, u: dict = Depends(usuario_atual)):
        try:
            return estado["chat"].confirmar(u, pid, d.aprovar)
        except PerguntaInvalida as e:
            raise HTTPException(404, str(e)) from e

    @app.get("/api/auditoria")
    def auditoria(u: dict = Depends(usuario_atual)):
        with sessao(u["id"]) as cur:
            return repo.auditoria_do_usuario(cur, u["id"])

    @app.get("/api/eventos")
    def eventos(u: dict = Depends(usuario_atual)):
        with sessao(u["id"]) as cur:
            return repo.eventos_do_usuario(cur, u["id"])

    @app.exception_handler(Exception)
    async def erro_generico(_req, _exc):                             # sem stack trace ao cliente
        return JSONResponse({"detail": "erro interno"}, status_code=500)

    return app


def app_do_ambiente() -> FastAPI:     # uvicorn notes.app:app_do_ambiente --factory
    return criar_app()
