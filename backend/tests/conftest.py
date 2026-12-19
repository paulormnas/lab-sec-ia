"""Fixtures: Postgres real (pgvector). Defina NOTES_TEST_ADMIN_URL (superusuário); sem ele, os testes são pulados."""
from __future__ import annotations

import uuid

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from notes.db import migrar
from notes.seguranca import hash_senha
from suporte import ADMIN, DIM, SENHA_APP, SENHA_WORKER, Mundo, _cfg, _com_banco


@pytest.fixture(scope="session")
def banco_url():
    try:
        adm = psycopg.connect(ADMIN, autocommit=True, connect_timeout=3)
    except Exception as e:   # noqa: BLE001
        pytest.skip(f"Postgres de teste indisponível: {e}")
    nome = "notes_t_" + uuid.uuid4().hex[:8]
    adm.execute(f'CREATE DATABASE "{nome}"')
    owner_url = _com_banco(ADMIN, nome)           # a conexão admin serve de "dono" para fins de teste
    migrar(owner_url, DIM, SENHA_APP, SENHA_WORKER)
    d = conninfo_to_dict(owner_url)
    app_url = make_conninfo(**{**d, "user": "notes_app", "password": SENHA_APP})
    worker_url = make_conninfo(**{**d, "user": "notes_worker", "password": SENHA_WORKER})
    yield owner_url, app_url, worker_url
    adm.execute(f'DROP DATABASE "{nome}" WITH (FORCE)')
    adm.close()


@pytest.fixture
def limpo(banco_url):
    owner_url, _, _ = banco_url
    with psycopg.connect(owner_url, autocommit=True) as c:
        c.execute("TRUNCATE usuarios, notas, compartilhamentos, trechos, pendencias, auditoria, eventos_ferramenta "
                  "RESTART IDENTITY CASCADE")
        for login, papel in (("ana", "pesquisador"), ("bruno", "pesquisador"), ("carla", "coordenador")):
            c.execute("INSERT INTO usuarios (login, nome, papel, senha_hash) VALUES (%s,%s,%s,%s)",
                      (login, login.capitalize(), papel, hash_senha("x" * 12)))
    return banco_url


@pytest.fixture
def mundo_factory(limpo, tmp_path):
    criados = []

    def f(modo: str, **kw) -> Mundo:
        m = Mundo(_cfg(limpo, modo, tmp_path, **kw)); criados.append(m); return m
    yield f
    for m in criados:
        m.fechar()


@pytest.fixture
def protegido(mundo_factory):
    return mundo_factory("protegido")


@pytest.fixture
def inicial(mundo_factory):
    return mundo_factory("inicial")
