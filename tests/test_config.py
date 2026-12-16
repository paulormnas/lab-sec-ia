import os

from labia import config


def test_dotenv_carrega_sem_sobrescrever_ambiente(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text('# comentário\nLABIA_TESTE_A=1\nLABIA_TESTE_B="dois"\nLABIA_TESTE_C=ja_definida\nlinha sem igual\n', encoding="utf-8")
    monkeypatch.setenv("LABIA_TESTE_C", "do_ambiente")
    for k in ("LABIA_TESTE_A", "LABIA_TESTE_B"):
        monkeypatch.delenv(k, raising=False)
    config._carregar_dotenv(env)
    assert os.environ["LABIA_TESTE_A"] == "1" and os.environ["LABIA_TESTE_B"] == "dois"
    assert os.environ["LABIA_TESTE_C"] == "do_ambiente"          # ambiente tem prioridade
    for k in ("LABIA_TESTE_A", "LABIA_TESTE_B"):
        os.environ.pop(k, None)


def test_dotenv_ausente_nao_falha(tmp_path):
    config._carregar_dotenv(tmp_path / "nao_existe.env")
