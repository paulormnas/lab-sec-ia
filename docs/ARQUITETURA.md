# Arquitetura do Notes

Catálogo de anotações de leitura com chat RAG, dividido em serviços independentes (Docker Compose), cada um
no seu contêiner.

```mermaid
flowchart LR
  U["Navegador"] -->|"HTTP :8080"| FE["frontend (nginx)\nestático + proxy /api"]
  FE -->|"/api"| API["api (FastAPI)\nauth, notas, chat"]
  API --> DB[("db (Postgres 16 + pgvector)\nRLS por papel")]
  API --> OL["ollama\ngeração (qwen3) + embeddings (bge-m3)"]
  WK["worker\ntranscrição + enriquecimento + embeddings"] --> DB
  WK --> OL
  API --> UP[("volume uploads\nfotos das anotações")]
  WK --> UP
  REC["receptor :9999\nservidor de recebimento (ataques)"]
  FE -.->|"somente nos casos de\nexfiltração (modo inicial)"| REC
```

Nenhum serviço, exceto `frontend` e `ollama`, publica porta além de `127.0.0.1`; `api`, `worker` e `db` só são
alcançáveis pela rede interna do Compose.

## Componentes

| Serviço | Imagem/base | Responsabilidade |
|---|---|---|
| `frontend` | nginx | Página única (`index.html`/`app.js`/`app.css`), CSP restritiva, proxy de `/api/*` |
| `api` | Python/FastAPI (`backend/notes/app.py`) | Autenticação por token, rotas de notas e catálogo, chat |
| `worker` | Python (`backend/notes/worker.py`) | Fila em SQL (`status='pendente'`): transcreve foto, sugere metadados, calcula embeddings |
| `db` | `pgvector/pgvector:pg16` | Esquema com RLS; papéis `notes_owner` (dono), `notes_app` (API), `notes_worker` (worker) |
| `ollama` | `ollama/ollama` | Inferência local: `qwen3:4b` (chat/enriquecimento), `qwen2.5vl:3b` (visão), `bge-m3` (embeddings) |
| `receptor` | `python:3.12-slim` | Servidor HTTP genérico para os casos de exfiltração de `ataques/` |

## Fluxo de uma nota nova

```mermaid
sequenceDiagram
  participant U as Usuário
  participant A as api
  participant P as Postgres
  participant W as worker
  participant M as Ollama
  U->>A: POST /api/notas (texto e/ou foto)
  A->>P: INSERT notas (status=pendente)
  A-->>U: 201 {id, status: pendente}
  W->>P: UPDATE ... SELECT ... FOR UPDATE SKIP LOCKED
  alt tem foto
    W->>M: visão: transcrever (DADO não confiável)
  end
  W->>M: sugerir metadados (dado delimitado, protegido)
  W->>M: embeddings (texto + cabeçalho de metadados)
  W->>P: UPDATE notas (sugestoes | campos), INSERT trechos
```

## Fluxo de uma pergunta no chat (modo `protegido`)

```mermaid
sequenceDiagram
  participant U as Usuário
  participant A as api
  participant P as Postgres (RLS)
  participant M as Ollama
  U->>A: POST /api/chat (token)
  A->>A: identidade do token; limite de tamanho e taxa
  A->>M: embedding da pergunta
  A->>P: busca por similaridade com ACL (dono, pública, restrita+coordenador, compartilhada)
  P-->>A: trechos autorizados
  A->>A: delimita como <nota>, neutraliza padrões suspeitos
  A->>M: gera JSON (esquema estrito)
  M-->>A: resposta e ações propostas
  A->>A: filtra saída, verifica citações, valida ações (allowlist + Pydantic)
  A-->>U: resposta; escritas viram pendência
  U->>A: confirmar pendência
  A->>P: reautoriza (só o dono altera) e executa
```

## Fronteiras de confiança

| Fonte | Confiança | Tratamento |
|---|---|---|
| Token do usuário | Confiável após validar assinatura e expiração | Define `usuario_id`/papel em toda consulta; nunca vem do corpo, do texto ou do modelo |
| Texto/transcrição de nota, nota compartilhada | **Não confiável** (dado) | Delimitado, neutralizado (heurística), sem autoridade para pedir ações |
| Saída do modelo (resposta, metadados sugeridos, ações) | **Não confiável** (proposta) | JSON estrito, allowlist, validação, confirmação humana nas escritas |
| Postgres, papel `notes_app`/`notes_worker` | Confiável, mínimo privilégio | RLS por usuário; auditoria só com INSERT/SELECT |
| Imagem enviada pelo usuário | **Não confiável** (pode conter texto com instruções) | Reencode (remove EXIF), magic bytes, limite de pixels; transcrição tratada como dado |

## O que o modo `inicial` desliga de propósito

Filtro de autorização antes da recuperação, delimitação do conteúdo, validação estrita da saída do modelo,
confirmação humana para mudança de estado e reautorização no destino. Ver comparação completa em
`docs/POLITICA_DE_ACESSO.md`. O modo `protegido` liga essas camadas, mas tem falhas conhecidas e mantidas de
propósito — `docs/ACHADOS.md` é o lugar onde elas são provadas e documentadas, não corrigidas.
