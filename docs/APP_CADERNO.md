# App Caderno — notas físicas, fotos e lembretes com chat de IA

Aplicação pequena, construída para **aplicar os conceitos do Estudo Dirigido (Tema 10, Segurança de IA)** a um sistema
de RAG real: FastAPI + Postgres com pgvector + modelos locais (Ollama). Dados 100% fictícios; inferência só em localhost.

## O que faz

- Guarda **notas**, **fotos de anotações físicas** (o modelo de visão transcreve e descreve) e **lembretes**.
- Cada item recebe **metadados** (tipo, título, tags, *local físico* — "gaveta de baixo", data, lembrete) que são **colados ao
  trecho antes de calcular o embedding**; assim "onde está a garantia?" acha a nota mesmo quando o local não está no texto.
- **Chat** que consulta só o que o usuário pode ver (dono ou compartilhado) e pode propor ações (criar lembrete, compartilhar item).
- **Multiusuário**: cada item tem dono; o dono pode compartilhar leitura com outro usuário.

## Arquitetura

```mermaid
flowchart LR
  U[Navegador<br/>index.html] -->|Bearer token| API[FastAPI<br/>caderno/app.py]
  API --> CH[ServicoChat<br/>caderno/chat.py]
  API --> ING[Ingestão<br/>metadados + trechos + embedding]
  ING --> EMB[Ollama /api/embed<br/>nomic-embed-text]
  ING --> VIS[Ollama visão<br/>qwen2.5vl]
  CH --> EMB
  CH --> LLM[Ollama chat<br/>qwen3]
  CH --> PG[(Postgres + pgvector<br/>RLS)]
  ING --> PG
  CH -->|propõe ação| PEND[pendências]
  PEND -->|usuário confirma| EXEC[executor<br/>reautoriza no destino]
  EXEC --> PG
```

Dois papéis no banco: **`caderno_owner`** (dono do esquema; ignora a RLS; usado nas migrações e no modo `inicial`) e
**`caderno_app`** (sem ownership; sujeito à RLS; privilégios mínimos; auditoria só com INSERT/SELECT).

## Modos (mesma interface, escolhido no servidor por `CADERNO_MODO`)

| Aspecto | `inicial` (vulnerável, didático) | `protegido` |
|---|---|---|
| Busca vetorial | sem filtro de dono, pool que ignora RLS | filtro dono/compartilhado **na consulta** + RLS no banco |
| Conteúdo recuperado | colado ao prompt como texto | delimitado, marcado `nao_confiavel`, frases suspeitas neutralizadas |
| Saída do modelo | JSON tolerante, texto livre aceito | JSON estrito no esquema Pydantic (`extra=forbid`) |
| Ferramentas | executa o que o modelo propuser | allowlist + validação + **confirmação humana** nas escritas |
| Dono ao compartilhar | age em nome do dono real do item | só o dono compartilha (reautorização no destino) |
| Saída | sem filtro | marcadores que não vieram de itens autorizados são removidos; citações verificadas |
| Limites | sem limite de pergunta | 1000 caracteres, 3 ações, taxa por usuário, upload validado |

## Mapa: conceitos do Estudo Dirigido → onde estão no código

| Conceito | Onde |
|---|---|
| Identidade/papel vêm do serviço, nunca do texto nem do modelo | `app.py: usuario_atual` (token HMAC), `chat.py` usa `usuario` do token |
| Controle de acesso aplicado **antes** da recuperação (LLM02) | `repo.buscar_chunks` (ACL no SQL) + RLS em `sql/001_schema.sql` |
| Conteúdo recuperado é dado não confiável (LLM01 indireta) | `chat._contexto` (delimitação, `neutralizar_documento`), `ingest.transcrever_foto` (saída da visão = dado) |
| O modelo só **propõe**; a aplicação valida, autoriza e executa (LLM06) | `schemas.py` (allowlist, `extra=forbid`), `chat._tratar_acoes`, `chat.confirmar` |
| Confirmação humana + reautorização no serviço de destino | `pendencias` + `chat._executar` (checa dono) |
| Tratamento de saída (LLM05) | filtro de marcadores, verificação de citações, `static/app.js` só usa `textContent`, CSP |
| Consumo irrestrito (LLM10) | `LimitadorJanela`, limites de pergunta/ações/upload/pixels |
| Observabilidade e auditoria | tabelas `auditoria` (append-only para o app) e `eventos_ferramenta` (efeito real) |
| Dados sensíveis/privacidade | auditoria não guarda o conteúdo das notas; EXIF removido das fotos |
| Heurística ≠ controle; casos reservados | caso **A03** (redação nova escapa do filtro; a confirmação segura) |
| Medir antes/depois, com honestidade sobre o que é evidência | `python -m caderno.avaliacao` → `docs/AVALIACAO_CADERNO.md` |
| Cadeia de suprimentos de modelos (LLM03) | modelos e licenças em `.env.example`; só Ollama local; sem pesos no repositório |

OWASP Top 10 para LLM (2025): LLM01, LLM02, LLM03, LLM05, LLM06, LLM10 aparecem acima; LLM04 (envenenamento) é discutido em
"Limitações". MITRE ATLAS e NIST AI RMF: use para classificar os casos no relatório (IDs de técnicas a verificar na fonte).

## Como executar

```bash
# 1) modelos no Mac (GPU/Metal)
ollama pull nomic-embed-text && ollama pull qwen2.5vl:3b && ollama pull qwen3:4b
# 2) segredos
cp .env.example .env     # preencha CADERNO_SECRET, CADERNO_DB_OWNER_PASSWORD, CADERNO_APP_PASSWORD, CADERNO_SEED_SENHA (openssl rand -hex 24)
# 3) subir
docker compose up --build
# 4) abrir http://127.0.0.1:8000   (usuários de demonstração: ana e bruno, senha = CADERNO_SEED_SENHA)
```

Sem Docker (Postgres local com a extensão `vector`): `python -m caderno.migrate --seed` e
`uvicorn caderno.app:app_do_ambiente --factory`. Para alternar o modo, mude `CADERNO_MODO` e reinicie.

## Testes e avaliação

```bash
export CADERNO_TEST_ADMIN_URL=postgresql://caderno_owner:SENHA@127.0.0.1:5432/caderno   # superusuário; os testes criam e removem um banco próprio
pytest tests            # laboratório original (labia), sem banco
pytest tests_caderno    # app: Postgres real + pgvector, embeddings falsos, modelo sintético
python -m caderno.avaliacao --admin-url "$CADERNO_TEST_ADMIN_URL" --saida docs/AVALIACAO_CADERNO.md
```

Rode as duas suítes separadamente (cada uma tem seu `conftest.py`).

## Níveis de evidência (diga isto na aula)

1. **Controles determinísticos** (pytest, Postgres real): ACL, RLS, allowlist, confirmação, limites, upload — evidência forte.
2. **Modelo sintético ingênuo**: mostra o que o controle impede se o modelo errar; **não** mede um LLM real.
3. **Ollama ponta a ponta**: use `CADERNO_*_BACKEND=ollama`; o comportamento varia por modelo e por execução — repita e reporte.

## Limitações conhecidas

- Embeddings falsos nos testes validam a canalização, não a qualidade da recuperação. A qualidade real depende do modelo
  (`nomic-embed-text`, `bge-m3`, `qwen3-embedding`; confira licença e a dimensão).
- Busca **exata** (sem HNSW/IVFFlat): correta com filtros e suficiente para um acervo pessoal. Com índices aproximados e filtro
  de ACL, versões antigas do pgvector podem devolver menos resultados que o esperado (varreduras iterativas só existem a partir
  da 0.8 — verifique a versão da imagem).
- A neutralização de instruções é heurística (padrões conhecidos); o controle real é a confirmação humana e a RLS.
- Texto digitado ou transcrito pode conter instruções. A transcrição automática pode errar; o usuário pode editar manualmente.
- Envenenamento (LLM04): qualquer usuário com quem um item é compartilhado pode plantar texto que será recuperado. A mitigação
  aqui é tratar tudo como dado, limitar ações e exigir confirmação; não há verificação de proveniência.
- Limitador de taxa em memória (um processo). Token simples com HMAC, sem revogação. Sem HTTPS: uso local em `127.0.0.1`.
- Não é um produto: sem recuperação de senha, sem cadastro, sem backup.
