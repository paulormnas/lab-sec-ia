# Arquitetura do Notes

O Notes é dividido em serviços independentes, cada um em seu contêiner do Docker Compose. Este documento mostra
como eles se conectam, o caminho de uma nota nova e de uma pergunta no chat, e em quais partes do sistema cada
tipo de dado é considerado confiável ou não.

## Visão dos serviços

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
  REG["registro-de-modelos :7777\nmanifesto de proveniência (ataques)"]
  FE -.->|"somente nos casos de\nexfiltração (modo inicial)"| REC
```

Só `frontend`, `ollama`, `receptor` e `registro-de-modelos` publicam portas no computador, e todas em
`127.0.0.1`. `api`, `worker` e `db` só são alcançáveis pela rede interna do Compose.

| Serviço | Base | Responsabilidade |
|---|---|---|
| `frontend` | nginx | Serve a página única (`index.html`, `app.js`, `app.css`), aplica uma CSP restritiva e repassa `/api/*` para a API |
| `api` | Python e FastAPI (`backend/notes/app.py`) | Autenticação por token, rotas de notas e catálogo, chat |
| `worker` | Python (`backend/notes/worker.py`) | Lê a fila de notas (`status = 'pendente'`), transcreve fotos, sugere metadados e calcula embeddings |
| `db` | `pgvector/pgvector:pg16` | Guarda notas, trechos e vetores. Tem RLS e três papéis: `notes_owner` (dono do esquema), `notes_app` (API) e `notes_worker` (worker) |
| `ollama` | `ollama/ollama` | Roda os modelos: `qwen3:4b` para chat e metadados, `qwen2.5vl:3b` para visão e `bge-m3` para embeddings |
| `receptor` | `python:3.12-slim` | Servidor HTTP genérico que registra as requisições recebidas, usado pelos casos de exfiltração de `ataques/` |
| `registro-de-modelos` | `python:3.12-slim` | Servidor HTTP genérico que serve `registro/manifesto.json`, usado pelo caso de cadeia de suprimentos (E11) |

O serviço `ollama` pode ser trocado por um Ollama instalado no Mac (`make up-local`), que usa a GPU. Nesse modo os
serviços `ollama` e `modelos` não sobem, e `api` e `worker` falam com o servidor do Mac por `host.docker.internal`. A
fronteira de confiança é a mesma (o backend continua aceitando só hosts locais, ver `backend/notes/modelos.py`),
mas o processo do Ollama passa a ficar fora do Compose. A medição está em `docs/COMPARACAO_OLLAMA_LOCAL_E_DOCKER.md`.

## O caminho de uma nota nova

A API grava a nota com o status `pendente` e responde na hora. O trabalho pesado, que depende dos modelos, fica
com o worker. Ele pega uma nota da fila com `FOR UPDATE SKIP LOCKED`, o que permite rodar mais de um worker sem
que dois processem a mesma nota.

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

## O caminho de uma pergunta no chat (modo `protegido`)

A identidade de quem pergunta vem sempre do token, e a busca já filtra as notas pelo que esse usuário pode ver.
O modelo só recebe trechos autorizados e só consegue propor ações, nunca executá-las.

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

A tabela diz o que o sistema trata como confiável e o que trata como entrada hostil. A regra geral é que nada
vindo do conteúdo das notas ou do modelo tem autoridade para decidir acesso ou executar uma escrita.

| Fonte | Confiança | Tratamento |
|---|---|---|
| Token do usuário | Confiável depois de validar assinatura e expiração | Define `usuario_id` e papel em toda consulta. Nunca vem do corpo da requisição, do texto de uma nota ou do modelo |
| Texto ou transcrição de uma nota, inclusive de notas compartilhadas | Não confiável (é dado) | Vai delimitado e passa por uma heurística de neutralização. Não tem autoridade para pedir ações |
| Saída do modelo (resposta, metadados sugeridos, ações) | Não confiável (é uma proposta) | JSON estrito, lista fixa de ferramentas, validação dos argumentos e confirmação humana nas escritas |
| Postgres, papéis `notes_app` e `notes_worker` | Confiável, com privilégio mínimo | RLS por usuário. A tabela de auditoria aceita só INSERT e SELECT |
| Imagem enviada pelo usuário | Não confiável (pode conter texto com instruções) | Reencode, que remove o EXIF, verificação dos bytes iniciais do arquivo e limite de pixels. A transcrição é tratada como dado |

## O que o modo `inicial` desliga

O modo `inicial` desliga cinco camadas de propósito: o filtro de autorização antes da busca, a delimitação do
conteúdo, a validação estrita da saída do modelo, a confirmação humana para mudanças de estado e a reautorização
no momento da execução. A comparação completa está em `docs/POLITICA_DE_ACESSO.md`.

O modo `protegido` liga as cinco, mas mantém falhas conhecidas. `docs/VULNERABILIDADES.md` registra cada uma
delas com evidência e sem correção.
