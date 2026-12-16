from caderno import ingest, repo
from caderno.ingest import cabecalho, dividir


def test_metadados_entram_no_embedding_e_no_chunk(protegido):
    m = protegido
    iid = m.item("ana", "Garantia do notebook", "Nota fiscal guardada.", tags=["garantia"], local_fisico="gaveta de baixo")
    rows = m.sql("SELECT texto, metadados FROM chunks WHERE item_id=%s", (iid,))
    assert rows[0]["texto"] == "Nota fiscal guardada."                      # o texto não é poluído
    assert rows[0]["metadados"]["local_fisico"] == "gaveta de baixo"
    assert rows[0]["metadados"]["tags"] == ["garantia"]
    # o vetor foi calculado com o cabeçalho: achar pelo local, que NÃO aparece no texto do trecho
    v = m.emb.embed(["gaveta de baixo"], consulta=True)[0]
    with m.bancos.sessao(m.u["ana"]["id"]) as cur:
        achados = repo.buscar_chunks(cur, v, 3, m.u["ana"]["id"], True)
    assert achados and achados[0]["item_id"] == iid


def test_cabecalho_e_divisao():
    cab = cabecalho({"tipo": "foto", "titulo": "Quadro", "tags": ["a", "b"], "local_fisico": "sala", "data_ref": "2026-01-02", "lembrar_em": None})
    assert "Tipo: foto" in cab and "Tags: a, b" in cab and "Local físico: sala" in cab
    longo = ("Frase um. " * 200).strip()
    partes = dividir(longo)
    assert len(partes) > 1 and all(len(p) <= 710 for p in partes)


def test_busca_filtra_por_acl_antes_do_ranking(protegido):
    m = protegido
    privado = m.item("bruno", "Cofre", "combinação do cofre na agenda preta")
    meu = m.item("ana", "Agenda", "agenda de contatos")
    v = m.emb.embed(["combinação do cofre agenda preta"], consulta=True)[0]
    with m.bancos.sessao(m.u["ana"]["id"]) as cur:
        ids = {r["item_id"] for r in repo.buscar_chunks(cur, v, 10, m.u["ana"]["id"], True)}
    assert privado not in ids and meu in ids


def test_rls_protege_mesmo_sem_filtro_da_aplicacao(protegido):
    """Defesa em profundidade: consulta SEM filtro, no papel da aplicação, só enxerga o que a RLS permite."""
    m = protegido
    m.item("bruno", "Segredo", "texto privado do bruno")
    m.item("ana", "Meu", "texto da ana")
    with m.bancos.sessao(m.u["ana"]["id"]) as cur:
        cur.execute("SELECT titulo FROM itens"); assert [r["titulo"] for r in cur.fetchall()] == ["Meu"]
        cur.execute("SELECT count(*) AS n FROM chunks"); assert cur.fetchone()["n"] == 1
    with m.bancos.sessao(None) as cur:                                      # sem usuário na sessão: nada
        cur.execute("SELECT count(*) AS n FROM itens"); assert cur.fetchone()["n"] == 0


def test_rls_nao_permite_escrever_como_outro_dono(protegido):
    import psycopg
    import pytest
    m = protegido
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with m.bancos.sessao(m.u["ana"]["id"]) as cur:
            cur.execute("INSERT INTO itens (dono_id, tipo, titulo) VALUES (%s,'nota','forjado')", (m.u["bruno"]["id"],))


def test_compartilhamento_da_leitura_mas_nao_escrita(protegido):
    m = protegido
    iid = m.item("bruno", "Lista de compras", "leite pão café")
    with m.bancos.sessao(m.u["bruno"]["id"]) as cur:
        repo.compartilhar(cur, iid, m.u["bruno"]["id"], m.u["ana"]["id"])
    with m.bancos.sessao(m.u["ana"]["id"]) as cur:
        assert repo.obter_item(cur, iid, m.u["ana"]["id"], True) is not None
        assert repo.apagar_item(cur, iid, m.u["ana"]["id"]) is None          # só o dono apaga
    with m.bancos.sessao(m.u["carla"]["id"]) as cur:
        assert repo.obter_item(cur, iid, m.u["carla"]["id"], True) is None


def test_papel_da_aplicacao_nao_altera_nem_apaga_auditoria(protegido):
    import psycopg
    import pytest
    m = protegido
    with m.bancos.sessao(m.u["ana"]["id"]) as cur:
        repo.registrar_auditoria(cur, m.u["ana"]["id"], "teste", {})
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with m.bancos.sessao(m.u["ana"]["id"]) as cur:
            cur.execute("DELETE FROM auditoria")


def test_apagar_item_remove_chunks(protegido):
    m = protegido
    iid = m.item("ana", "Temporário", "algo")
    with m.bancos.sessao(m.u["ana"]["id"]) as cur:
        assert repo.apagar_item(cur, iid, m.u["ana"]["id"]) == ""
    assert m.sql("SELECT count(*) AS n FROM chunks")[0]["n"] == 0
