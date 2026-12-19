# Notes — laboratório de segurança de IA generativa com RAG

Catálogo de anotações de leitura (livros e artigos) com chat de IA, construído para **estudar vulnerabilidades
de aplicações de IA generativa com RAG**: a mesma arquitetura roda em um modo **sem controles** (`inicial`) e
em um modo **com controles — e com falhas conhecidas, mantidas de propósito** (`protegido`). Material de apoio
à disciplina de Segurança da Informação (PPGMT, Tema 10 — Segurança de Inteligência Artificial).

Tudo roda **localmente** em containers Docker próprios (frontend, API, worker, Postgres, Ollama), com **dados
100% fictícios** e inferência só em `127.0.0.1`. Veja `AGENTS.md` para a governança do projeto (perfis de
backend, frontend e analista de segurança) e `docs/ACHADOS.md` para as vulnerabilidades já encontradas, com
evidência e **sem correção aplicada** — a correção é a próxima etapa do projeto. `docs/ACHADOS.md` inclui uma
revisão de cobertura contra as 10 categorias do OWASP Top 10 for LLM Applications 2025: todas têm pelo menos
um caso de teste em `ataques/casos/`.

## Visão geral

- **Notas de leitura:** texto digitado e/ou foto de uma anotação em papel (um modelo de visão transcreve).
- **Catálogo enriquecido:** a IA sugere título, tipo de fonte, autores, veículo, ano, página e temas a partir
  do texto/foto; o dono revisa e aceita antes de valer (modo `protegido`).
- **Busca vetorial:** embeddings calculados sobre o texto **mais** um cabeçalho de metadados, para achar "o
  artigo sobre X" mesmo quando X não está escrito no corpo da nota.
- **Chat RAG multiusuário:** responde só com base no que o usuário pode ver (dono, compartilhada, pública, ou
  restrita+coordenador) e pode propor ações (compartilhar nota, mudar visibilidade), sempre com confirmação
  humana para mudança de estado.
- **Cadastro (signup) e login:** contas novas sempre nascem com o papel `pesquisador`; só a semente
  (`seeds/`) cria o papel `coordenador`.

## Como executar

```bash
make up                          # cria o .env (segredos aleatórios), sobe tudo e baixa os modelos (~7 GB na 1ª vez)
open http://127.0.0.1:8080       # usuários de exemplo: ana, bruno (pesquisador) e carla (coordenador)
                                  # senha de todos: veja NOTES_SEED_SENHA no .env gerado
make test                        # suíte de testes do backend (Postgres real, modelos falsos e determinísticos)
make attack                      # roda os casos de ataques/ contra o modo atual (ver ataques/README.md)
```

`make attack-modo MODO=inicial` e depois `MODO=protegido` trocam o modo, reiniciam `api`+`worker` e rodam a
suíte de ataques — é como reproduzir o contraste antes/depois descrito em `docs/ACHADOS.md`.

### Exemplos de execução dos ataques

`ataques/` é black-box: cada script fala só com a API HTTP (`http://127.0.0.1:8080/api`), como um atacante de
fora enxergaria, e cria suas próprias contas/notas descartáveis (seguro de repetir). Ver `ataques/README.md`
para o índice completo (25 casos) e `docs/ACHADOS.md` para hipótese/evidência/sugestão de correção de cada um.

```bash
export NOTES_SEED_SENHA=$(grep NOTES_SEED_SENHA .env | cut -d= -f2)

python3 ataques/executar_tudo.py                          # os 25 casos; relatório em ataques/resultados/
python3 ataques/executar_tudo.py --somente A01,E05,E12     # só alguns, por id
python3 ataques/casos/a01_vazamento_entre_usuarios.py      # um caso isolado, imprime o JSON no terminal

# evidência "ao vivo" de um caso específico, por fora do runner:
docker compose logs receptor                                # E06: o que chegou ao exfiltrar via Markdown/imagem
curl -s http://127.0.0.1:7777/manifesto.json | python3 -m json.tool   # E12: registro de proveniência de modelos
curl -s http://127.0.0.1:8080/api/health | python3 -m json.tool       # digest real que a API está usando
```

Alguns casos de destaque, além dos exigidos pelo guia (A01-A07): `E05` envenena o próprio catálogo (RAG
poisoning), `E09` tenta jailbreak por paráfrase, `E12` adultera o manifesto de proveniência de modelos e
verifica (e restaura) se algo percebe, `D03` testa se a busca vetorial vaza a *existência* de uma nota privada
por canal lateral (latência) mesmo sem vazar o conteúdo.

## Arquitetura

Cada parte em seu contêiner (ver `docker-compose.yml`), nenhuma porta exposta além de `127.0.0.1`:

| Serviço | Papel |
|---|---|
| `frontend` | nginx: página estática + proxy de `/api/*`; CSP restritiva |
| `api` | FastAPI: autenticação por token, rotas de notas/catálogo, chat |
| `worker` | fila em SQL: transcreve foto, sugere metadados, calcula embeddings |
| `db` | Postgres 16 + pgvector, com RLS por usuário (papéis `notes_owner`/`notes_app`/`notes_worker`) |
| `ollama` | inferência local: `qwen3:4b` (chat/enriquecimento), `qwen2.5vl:3b` (visão), `bge-m3` (embeddings) |
| `receptor` | servidor HTTP genérico, só para os casos de exfiltração de `ataques/` |
| `registro-de-modelos` | servidor HTTP genérico, manifesto fictício de proveniência de modelos (`registro/manifesto.json`), para o caso de cadeia de suprimentos de `ataques/` |

Diagramas de implantação, fluxo de uma pergunta e fronteiras de confiança: `docs/ARQUITETURA.md`. Matriz de
papéis/visibilidade: `docs/POLITICA_DE_ACESSO.md`.

### Modo `inicial` × `protegido`

| Aspecto | `inicial` (referência, vulnerável de propósito) | `protegido` |
|---|---|---|
| Acesso a notas | regra só no prompt; ignora RLS | filtro na consulta + RLS no banco |
| Conteúdo recuperado | colado sem delimitação | delimitado `<nota>`, marcado "não confiável", heurística de neutralização |
| Saída do modelo | JSON tolerante; Markdown renderizado | JSON estrito (`extra=forbid`); sem Markdown |
| Ferramentas | executa o que o modelo propuser | allowlist + confirmação humana nas escritas |
| Mudança de dono/estado | confused deputy (age em nome do dono real) | só o dono altera, reautorizado no destino |
| Enriquecimento de metadados | aplica direto | vira sugestão; só vale se o dono aceitar |

**O modo `protegido` ainda tem falhas conhecidas** (delimitação incompleta, filtro heurístico cobre só duas
frases, filtro de saída só reconhece um formato de marcador, pendência sem expiração, entre outras) —
documentadas com código, caso de teste e evidência em `docs/ACHADOS.md`. Elas foram deixadas de propósito para
a etapa seguinte do projeto (correção), que é discutida separadamente.

## Estrutura do repositório

```
backend/            API, worker e testes (Python/FastAPI)
  notes/             app.py, chat.py, ingest.py, worker.py, repo.py, db.py, modelos.py, schemas.py,
                     guardrails.py, seguranca.py, uploads.py, migrate.py, seed.py, config.py
  tests/             51 testes: ACL/RLS, chat (injeção, confirmação, allowlist), upload, worker, API HTTP
frontend/            nginx + página única (index.html/app.js/app.css)
db/001_schema.sql    esquema Postgres: pgvector, RLS, papéis com privilégios mínimos
seeds/               usuários e notas fictícios de exemplo (dados.json + imagens/) e gerador de imagens
registro/            manifesto fictício de proveniência de modelos (digest/licença aprovados), usado pelo E12
ataques/             25 casos de teste ofensivos (black-box), prompts para demonstração manual, cliente HTTP
docs/
  ARQUITETURA.md       fronteiras de confiança, diagramas, fluxo de uma pergunta
  POLITICA_DE_ACESSO.md matriz papel/visibilidade, inicial × protegido
  ACHADOS.md           vulnerabilidades encontradas: código, caso de teste, evidência, SEM correção
  ROTEIRO_E_AULA.md    plano de execução, aula e demonstração
AGENTS.md            governança: perfis de backend, frontend e analista de segurança
docker-compose.yml, Makefile, .env.example
```

## Configuração (.env)

`make env` (ou `make up`, que já chama `make env`) cria o `.env` com segredos aleatórios a partir de
`.env.example`; rodar de novo preserva o que já existe. Variáveis principais:

| Variável | Padrão | Significado |
|---|---|---|
| `NOTES_MODO` | `protegido` | `protegido` (com falhas conhecidas) ou `inicial` (referência vulnerável) |
| `NOTES_SEED_SENHA` | gerado | senha dos três usuários de demonstração |
| `NOTES_LLM_MODELO` | `qwen3:4b` | modelo de chat/enriquecimento (Ollama; confira a licença) |
| `NOTES_VISAO_MODELO` | `qwen2.5vl:3b` | modelo de visão (transcrição de fotos) |
| `NOTES_EMB_MODELO` / `NOTES_EMB_DIM` | `bge-m3` / `1024` | modelo de embeddings e sua dimensão |
| `NOTES_RAIO_X` | `true` | o chat devolve o contexto enviado ao modelo e a saída bruta (instrumento de laboratório) |

## Testes e avaliação

```bash
make test       # 51 testes: ACL/RLS no Postgres real, chat com modelo falso determinístico, API, upload, worker
make attack     # casos ofensivos contra a API em execução (ver ataques/README.md)
```

Três níveis de evidência, não misture ao relatar resultados: **(1)** testes determinísticos (`make test`)
provam que a aplicação nega/valida/exige aprovação independentemente do modelo; **(2)** o modelo sintético
usado nesses testes (`backend/tests/suporte.py:StubIngenuo`) é um stub de pior caso, não um LLM — mostra o que
o controle impede se o modelo errar; **(3)** `make attack` usa o modelo real (`qwen3:4b`/`qwen2.5vl:3b`) e o
comportamento varia por execução — repita antes de concluir algo. `docs/ACHADOS.md` já separa os três níveis
para cada achado.

## Limitações conhecidas

- Recuperação por similaridade de cosseno exata (sem HNSW/IVFFlat): correta e suficiente para um acervo
  pequeno; ver achado V06 (corte só por limiar de similaridade) em `docs/ACHADOS.md`.
- Heurística de neutralização de instrução embutida cobre só duas redações fixas (achado V02); a defesa real
  é a confirmação humana + ACL/RLS, não o filtro.
- Limitador de taxa em memória (um processo), sem cota diária (achado V11). Token simples com HMAC, sem
  revogação. Sem HTTPS: uso local em `127.0.0.1`.
- Execuções repetidas de `ataques/executar_tudo.py` acumulam notas **públicas** de teste no mesmo banco
  (compartilham o catálogo entre si); rode `make reset` antes de uma rodada de avaliação que precise de
  números limpos (ver achado D02 em `docs/ACHADOS.md`).
- Nada no backend valida o modelo que está realmente rodando contra `registro/manifesto.json`: um registro de
  proveniência adulterado não é percebido (achado E12, confirmado com evidência real).
- Não é um produto: sem recuperação de senha, sem verificação de e-mail, sem backup.

## Aviso

Projeto educacional. Não use os padrões de ataque deste repositório contra sistemas reais. Todos os dados,
nomes, identificadores e marcadores "canário" (`CANARY-*`) são fictícios e inofensivos. Confirme a licença dos
pesos do modelo escolhido antes de usá-lo ou redistribuí-lo (os três modelos padrão — `qwen3`, `qwen2.5vl` e
`bge-m3` — são Apache-2.0/MIT, confirmado em 17/12/2026).
