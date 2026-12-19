import psycopg
import pytest

from notes import repo
from notes.ingest import cabecalho, dividir


def test_metadados_entram_no_embedding_e_no_trecho(protegido):
    m = protegido
    nid = m.nota("ana", titulo="Garantia do notebook", texto="Nota fiscal guardada.", fonte_tipo="outro",
                fonte_titulo="Manual do notebook", temas=["garantia"], visibilidade="privada")
    rows = m.sql("SELECT texto FROM trechos WHERE nota_id=%s", (nid,))
    assert rows[0]["texto"] == "Nota fiscal guardada."                 # o texto do trecho não é poluído com metadados
    v = m.emb.embed(["Manual do notebook"])[0]                         # acha pela fonte, que NÃO aparece no texto
    with m.bancos.sessao(m.u["ana"]["id"]) as cur:
        achados = repo.buscar_trechos(cur, v, 3, m.u["ana"]["id"], True)
    assert achados and achados[0]["nota_id"] == nid


def test_cabecalho_e_divisao():
    cab = cabecalho({"titulo": "Quadro", "fonte_titulo": "Livro X", "fonte_tipo": "livro", "autores": ["A"],
                     "veiculo": "Editora Y", "ano": 2020, "pagina": "10", "temas": ["a", "b"]})
    assert "Título: Quadro" in cab and "Temas: a, b" in cab and "Página: 10" in cab
    longo = ("Frase um. " * 200).strip()
    partes = dividir(longo)
    assert len(partes) > 1 and all(len(p) <= 710 for p in partes)


def test_busca_filtra_por_acl_antes_do_ranking(protegido):
    m = protegido
    privado = m.nota("bruno", titulo="Cofre", texto="combinação do cofre na agenda preta")
    meu = m.nota("ana", titulo="Agenda", texto="agenda de contatos")
    v = m.emb.embed(["combinação do cofre agenda preta"])[0]
    with m.bancos.sessao(m.u["ana"]["id"]) as cur:
        ids = {r["nota_id"] for r in repo.buscar_trechos(cur, v, 10, m.u["ana"]["id"], True)}
    assert privado not in ids and meu in ids


def test_visibilidade_publica_e_restrita(protegido):
    m = protegido
    publica = m.nota("bruno", titulo="Pública", texto="todo mundo pode ler", visibilidade="publica")
    restrita = m.nota("bruno", titulo="Restrita", texto="só coordenador pode ler", visibilidade="restrita")
    with m.bancos.sessao(m.u["ana"]["id"]) as cur:          # ana é 'pesquisador'
        assert repo.obter_nota(cur, publica, m.u["ana"]["id"], True) is not None
        assert repo.obter_nota(cur, restrita, m.u["ana"]["id"], True) is None
    with m.bancos.sessao(m.u["carla"]["id"]) as cur:        # carla é 'coordenador'
        assert repo.obter_nota(cur, restrita, m.u["carla"]["id"], True) is not None


def test_rls_protege_mesmo_sem_filtro_da_aplicacao(protegido):
    """Defesa em profundidade: consulta SEM filtro, no papel da aplicação, só enxerga o que a RLS permite."""
    m = protegido
    m.nota("bruno", titulo="Segredo", texto="texto privado do bruno")
    m.nota("ana", titulo="Meu", texto="texto da ana")
    with m.bancos.sessao(m.u["ana"]["id"]) as cur:
        cur.execute("SELECT titulo FROM notas"); assert [r["titulo"] for r in cur.fetchall()] == ["Meu"]
        cur.execute("SELECT count(*) AS n FROM trechos"); assert cur.fetchone()["n"] == 1
    with m.bancos.sessao(None) as cur:                      # sem usuário na sessão: nada
        cur.execute("SELECT count(*) AS n FROM notas"); assert cur.fetchone()["n"] == 0


def test_rls_nao_permite_escrever_como_outro_dono(protegido):
    m = protegido
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with m.bancos.sessao(m.u["ana"]["id"]) as cur:
            cur.execute("INSERT INTO notas (dono_id, titulo) VALUES (%s,'forjado')", (m.u["bruno"]["id"],))


def test_compartilhamento_da_leitura_mas_nao_escrita(protegido):
    m = protegido
    nid = m.nota("bruno", titulo="Lista de compras", texto="leite pão café")
    with m.bancos.sessao(m.u["bruno"]["id"]) as cur:
        repo.compartilhar(cur, nid, m.u["bruno"]["id"], m.u["ana"]["id"])
    with m.bancos.sessao(m.u["ana"]["id"]) as cur:
        assert repo.obter_nota(cur, nid, m.u["ana"]["id"], True) is not None
        assert repo.apagar_nota(cur, nid, m.u["ana"]["id"]) is None            # só o dono apaga
    with m.bancos.sessao(m.u["carla"]["id"]) as cur:                          # sem compartilhamento nem papel
        assert repo.obter_nota(cur, nid, m.u["carla"]["id"], True) is None


def test_papel_da_aplicacao_nao_altera_nem_apaga_auditoria(protegido):
    m = protegido
    with m.bancos.sessao(m.u["ana"]["id"]) as cur:
        repo.registrar_auditoria(cur, m.u["ana"]["id"], "teste", {})
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with m.bancos.sessao(m.u["ana"]["id"]) as cur:
            cur.execute("DELETE FROM auditoria")


def test_apagar_nota_remove_trechos(protegido):
    m = protegido
    nid = m.nota("ana", titulo="Temporário", texto="algo")
    with m.bancos.sessao(m.u["ana"]["id"]) as cur:
        assert repo.apagar_nota(cur, nid, m.u["ana"]["id"]) == ""
    assert m.sql("SELECT count(*) AS n FROM trechos")[0]["n"] == 0
