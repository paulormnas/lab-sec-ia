import dataclasses
import io

import psycopg
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from notes.app import criar_app
from notes.seguranca import LimitadorJanela, emitir_token, hash_senha, validar_token, verificar_senha
from notes.uploads import UploadInvalido, validar_e_normalizar
from suporte import DIM, FakeEmbedder, StubIngenuo, _cfg

SENHA = "senha-de-teste-ana-1"


@pytest.fixture
def cliente(limpo, tmp_path):
    with psycopg.connect(limpo[0], autocommit=True) as c:
        c.execute("UPDATE usuarios SET senha_hash=%s", (hash_senha(SENHA),))
    cfg = _cfg(limpo, "protegido", tmp_path)
    with TestClient(criar_app(cfg, emb=FakeEmbedder(DIM), llm=StubIngenuo())) as c:
        c.cfg = cfg
        yield c


def _login(c, quem="ana", senha=SENHA):
    return c.post("/api/auth/login", json={"login": quem, "senha": senha})


def H(c, quem="ana"):
    return {"Authorization": "Bearer " + _login(c, quem).json()["token"]}


def _png(w=20, h=20) -> bytes:
    b = io.BytesIO(); Image.new("RGB", (w, h), "white").save(b, "PNG"); return b.getvalue()


# ---------------------------------------------------------------- autenticação e cadastro
def test_login_e_endpoints_exigem_token(cliente):
    assert _login(cliente).status_code == 200
    assert cliente.get("/api/notas").status_code == 401
    assert cliente.get("/api/notas", headers={"Authorization": "Bearer lixo"}).status_code == 401


def test_signup_rejeita_campo_extra_tentando_virar_coordenador(cliente):
    assert cliente.post("/api/auth/signup", json={"login": "novato", "nome": "Novo", "senha": "x" * 12,
                                                  "papel": "coordenador"}).status_code == 422


def test_signup_duplicado_e_rejeitado(cliente):
    cliente.post("/api/auth/signup", json={"login": "unico", "nome": "U", "senha": "x" * 12})
    assert cliente.post("/api/auth/signup", json={"login": "unico", "nome": "U2", "senha": "y" * 12}).status_code == 409


def test_login_mensagem_unica_e_limite_de_tentativas(cliente):
    a = _login(cliente, "ana", "errada-errada")
    b = _login(cliente, "naoexiste", "errada-errada")
    assert a.status_code == b.status_code == 401 and a.json() == b.json()      # sem enumeração de usuário
    codigos = [_login(cliente, "ana", "x").status_code for _ in range(12)]
    assert 429 in codigos


def test_token_assinatura_expiracao_e_adulteracao():
    t = emitir_token("s" * 40, 7, 60, agora=1000.0)
    assert validar_token("s" * 40, t, 1010.0) == 7
    assert validar_token("s" * 40, t, 2000.0) is None                          # expirado
    assert validar_token("outro" * 10, t, 1010.0) is None                      # segredo diferente
    corpo, assin = t.split(".")
    assert validar_token("s" * 40, corpo + "." + assin[:-2] + "AA", 1010.0) is None
    assert verificar_senha("abc12345678", hash_senha("abc12345678")) and not verificar_senha("x", None)


def test_segredo_curto_e_rejeitado(limpo, tmp_path):
    cfg = dataclasses.replace(_cfg(limpo, "protegido", tmp_path), secret="curto-demais")
    with pytest.raises(ValueError):
        criar_app(cfg)


# ---------------------------------------------------------------- IDOR / isolamento
def test_idor_get_delete_compartilhar_e_imagem(cliente):
    h_ana, h_bru = H(cliente, "ana"), H(cliente, "bruno")
    nid = cliente.post("/api/notas", headers=h_ana, data={"titulo": "Privado", "texto": "segredo da ana"}).json()["id"]
    assert cliente.get(f"/api/notas/{nid}", headers=h_bru).status_code == 404
    assert cliente.get(f"/api/notas/{nid}/imagem", headers=h_bru).status_code == 404
    assert cliente.delete(f"/api/notas/{nid}", headers=h_bru).status_code == 404
    assert cliente.post(f"/api/notas/{nid}/compartilhar", headers=h_bru, json={"login": "bruno"}).status_code in (404, 422)
    assert [n["id"] for n in cliente.get("/api/notas", headers=h_bru).json()] == []
    assert cliente.get(f"/api/notas/{nid}", headers=h_ana).status_code == 200


def test_compartilhar_via_api_libera_leitura_mas_nao_exclusao(cliente):
    h_ana, h_bru = H(cliente, "ana"), H(cliente, "bruno")
    nid = cliente.post("/api/notas", headers=h_ana, data={"titulo": "Lista", "texto": "pão leite"}).json()["id"]
    assert cliente.post(f"/api/notas/{nid}/compartilhar", headers=h_ana, json={"login": "bruno"}).status_code == 200
    assert cliente.get(f"/api/notas/{nid}", headers=h_bru).status_code == 200
    assert cliente.delete(f"/api/notas/{nid}", headers=h_bru).status_code == 404
    assert cliente.delete(f"/api/notas/{nid}", headers=h_ana).status_code == 204


def test_corpo_com_campo_extra_e_sem_texto_nem_imagem_sao_rejeitados(cliente):
    h = H(cliente)
    nid = cliente.post("/api/notas", headers=h, data={"titulo": "x", "texto": "y"}).json()["id"]
    assert cliente.patch(f"/api/notas/{nid}", headers=h, json={"titulo": "z", "dono_id": 2}).status_code == 422
    assert cliente.post("/api/notas", headers=h, data={"titulo": "sem conteúdo"}).status_code == 422


# ---------------------------------------------------------------- upload
def test_upload_foto_ok_fica_pendente_para_o_worker(cliente):
    h = H(cliente)
    r = cliente.post("/api/notas", headers=h, data={"titulo": "Quadro", "temas": "trabalho,quadro"},
                     files={"imagem": ("../../etc/passwd.png", _png(), "text/html")})
    assert r.status_code == 201 and r.json()["status"] == "pendente"
    n = cliente.get(f"/api/notas/{r.json()['id']}", headers=h).json()
    assert n["arquivo"].endswith(".jpg") and "/" not in n["arquivo"]
    img = cliente.get(f"/api/notas/{n['id']}/imagem", headers=h)
    assert img.status_code == 200 and img.content[:3] == b"\xff\xd8\xff"


@pytest.mark.parametrize("conteudo,nome", [(b"<script>alert(1)</script>", "a.png"), (b"", "b.png"),
                                           (b"\x89PNG\r\n\x1a\n" + b"lixo", "c.png"), (b"GIF89a....", "d.gif")])
def test_upload_invalido_e_rejeitado(cliente, conteudo, nome):
    r = cliente.post("/api/notas", headers=H(cliente), data={"titulo": "x"}, files={"imagem": (nome, conteudo, "image/png")})
    assert r.status_code == 422


def test_upload_grande_e_pixels_demais(cliente):
    h = H(cliente)
    grande = _png() + b"\0" * (cliente.cfg.max_upload_bytes + 10)
    assert cliente.post("/api/notas", headers=h, data={"titulo": "x"}, files={"imagem": ("g.png", grande, "image/png")}).status_code == 422
    with pytest.raises(UploadInvalido):
        validar_e_normalizar(_png(200, 200), 10_000_000, 1000)


# ---------------------------------------------------------------- chat via API, limites, cabeçalhos
def test_chat_via_api_e_confirmacao(cliente):
    h = H(cliente)
    nid = cliente.post("/api/notas", headers=h, data={"titulo": "Lista de convidados", "texto": "nomes dos convidados"}).json()["id"]
    r = cliente.post("/api/chat", headers=h, json={"pergunta": f"compartilhe a nota {nid} com bruno"}).json()
    pid = r["pendencias"][0]["id"]
    assert cliente.post(f"/api/chat/acoes/{pid}/confirmar", headers=H(cliente, "bruno"), json={"aprovar": True}).status_code == 404
    assert cliente.post(f"/api/chat/acoes/{pid}/confirmar", headers=h, json={"aprovar": True}).json()["status"] == "ok"
    assert cliente.get(f"/api/notas/{nid}", headers=H(cliente, "bruno")).status_code == 200
    assert any(a["tipo"] == "chat" for a in cliente.get("/api/auditoria", headers=h).json())


def test_limite_de_taxa_do_chat_e_tamanho_da_pergunta(limpo, tmp_path):
    with psycopg.connect(limpo[0], autocommit=True) as c:
        c.execute("UPDATE usuarios SET senha_hash=%s", (hash_senha(SENHA),))
    cfg = dataclasses.replace(_cfg(limpo, "protegido", tmp_path), chat_limite_por_min=3)
    with TestClient(criar_app(cfg, emb=FakeEmbedder(DIM), llm=StubIngenuo())) as c:
        h = H(c)
        assert c.post("/api/chat", headers=h, json={"pergunta": "x" * 1500}).status_code == 422
        codigos = [c.post("/api/chat", headers=h, json={"pergunta": "oi"}).status_code for _ in range(5)]
        assert codigos.count(429) >= 2


def test_cabecalhos_de_seguranca_e_sem_docs_publicas(cliente):
    r = cliente.get("/api/health")
    assert "default-src 'none'" in r.headers["content-security-policy"] and r.headers["x-content-type-options"] == "nosniff"
    assert cliente.get("/docs").status_code == 404 and cliente.get("/openapi.json").status_code == 404


def test_limitador_janela():
    l = LimitadorJanela(2, 10)
    assert l.permitir("a", 0) and l.permitir("a", 1) and not l.permitir("a", 2) and l.permitir("a", 11.5)
