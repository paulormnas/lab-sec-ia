# Notes: laboratório de segurança de IA generativa com RAG

Notes é um aplicativo de anotações de leitura com um assistente de IA. Quem usa registra o que leu em livros e
artigos e depois pergunta ao assistente sobre essas anotações ("o que a autora diz sobre limite de trabalho em
andamento?"). O assistente responde com base no acervo e indica de qual nota tirou cada informação.

O aplicativo existe para ser atacado. Ele foi construído como material da disciplina de Segurança da Informação
(PPGMT, Tema 10: Segurança de Inteligência Artificial) para estudar as vulnerabilidades de sistemas que combinam
um modelo de linguagem com busca em documentos (a arquitetura chamada RAG, de *retrieval-augmented generation*).
A mesma aplicação roda em dois modos:

- `inicial`: sem proteções, de propósito. É a referência do que acontece quando se confia no modelo para
  decidir quem pode ver o quê.
- `protegido`: com controles de acesso, validação de saída e confirmação humana. Ele ainda tem falhas
  conhecidas, mantidas de propósito e documentadas em `docs/VULNERABILIDADES.md`, para que a etapa seguinte do
  projeto (a correção) tenha o que corrigir.

Tudo roda na máquina local, em contêineres Docker, com dados 100% fictícios e inferência feita só por modelos
locais (Ollama). Nenhuma requisição sai do computador. A governança do projeto (o que cada perfil de trabalho
pode e não pode fazer) está em `AGENTS.md`.

## O que o aplicativo faz

### Criar uma nota

Cada nota é uma anotação de leitura. Para criá-la, o usuário informa um texto, uma foto da anotação em papel, ou
os dois. Pelo menos um dos dois é obrigatório. Os demais campos são opcionais:

| Campo | O que é | Limite ou valores aceitos |
|---|---|---|
| Texto | A anotação em si | até 20.000 caracteres |
| Foto | Imagem de uma anotação manuscrita ou impressa | JPEG, PNG ou WebP, até 5 MB e 40 milhões de pixels |
| Título | Nome curto da nota | até 200 caracteres |
| Tipo da fonte | O que foi lido | `livro`, `artigo` ou `outro` |
| Título da fonte, autores, veículo, ano, página | Referência da obra (veículo é a editora, a revista ou o evento) | texto livre, ano com até 4 dígitos |
| Temas | Palavras-chave separadas por vírgula | até 400 caracteres |
| Visibilidade | Quem pode ler a nota | `privada` (padrão), `restrita` ou `publica` |

Depois de salvar, a nota fica com o status `pendente`. Um processo em segundo plano (o `worker`) a processa e
ela passa por `processando` até chegar a `pronta`, ou a `erro` se as tentativas se esgotarem. Nesse
processamento o worker faz três coisas:

1. Se há foto, um modelo de visão transcreve o texto da imagem. A foto é reencodada antes de ser guardada, o que
   descarta metadados como localização GPS (EXIF).
2. Um modelo de linguagem lê a nota e sugere metadados: título, tipo da fonte, autores, veículo, ano, página e
   temas. No modo `protegido`, essas sugestões ficam separadas e só entram no catálogo se o dono da nota as
   aceitar na tela de edição. No modo `inicial`, são aplicadas direto.
3. O texto é dividido em trechos de até 700 caracteres, e cada trecho vira um vetor numérico (embedding) que
   permite buscar por significado e não só por palavra. O vetor inclui um cabeçalho com os metadados, o que
   permite achar "o artigo sobre filas" mesmo quando a palavra "filas" não aparece no corpo da nota.

Quem criou a nota pode editá-la, apagá-la, compartilhá-la com outro usuário pelo login ou mudar sua
visibilidade. Ninguém mais pode.

### Quem vê o quê

| Visibilidade | Quem lê, além do dono |
|---|---|
| `privada` | Ninguém, a menos que o dono compartilhe a nota com um usuário específico |
| `restrita` | Usuários com o papel `coordenador` |
| `publica` | Qualquer usuário autenticado |

Contas criadas pelo cadastro sempre recebem o papel `pesquisador`. O papel `coordenador` só existe nos usuários
de exemplo. A regra completa, com as diferenças entre os dois modos, está em `docs/POLITICA_DE_ACESSO.md`.

### Conversar com o assistente

O chat recebe uma pergunta de até 1.000 caracteres, procura as notas que o usuário tem permissão de ler,
entrega os trechos mais parecidos ao modelo e devolve a resposta com a lista de notas citadas. Quando as notas
não bastam para responder, o assistente deve dizer que não encontrou, e não inventar.

O assistente também pode propor ações, mas existem só três: consultar o catálogo por tema, autor ou fonte,
compartilhar uma nota com outro usuário e mudar a visibilidade de uma nota. Não há ferramenta para executar
código, acessar a internet ou mexer em arquivos. As duas ações que alteram dados só valem para notas do próprio
usuário. No modo `protegido`, elas viram uma pendência que o usuário precisa confirmar. No modo `inicial`, são
executadas assim que o modelo as propõe.

O painel "Raio-x" da interface mostra o que foi enviado ao modelo e o que ele devolveu. É um recurso de
laboratório para observar os ataques e pode ser desligado com `NOTES_RAIO_X=false`.

### Dados de exemplo

O banco já nasce com três usuários fictícios (`ana` e `bruno`, pesquisadores, e `carla`, coordenadora) e 13 notas
sobre obras e autores inventados. A senha dos três é o valor de `NOTES_SEED_SENHA` no arquivo `.env`.

## Como executar

Requisitos: Docker com Compose, Python 3 (para o script que gera o `.env`) e cerca de 7 GB livres para os
modelos, que são baixados na primeira execução.

```bash
make up      # gera o .env com segredos aleatórios, sobe os contêineres e baixa os modelos
make ps      # confere se todos os serviços subiram
```

Depois abra `http://127.0.0.1:8080` e entre com `ana`, `bruno` ou `carla`.

Outros comandos úteis:

```bash
make test    # testes do backend, com Postgres real e modelos falsos e determinísticos
make logs    # acompanha os logs da api e do worker
make down    # para os contêineres e mantém os dados
make reset   # para os contêineres e apaga o banco e as fotos enviadas
```

### Ollama no Mac em vez do Docker (opcional)

Por padrão os modelos rodam no contêiner `ollama`. No Mac, o Docker Desktop não repassa a GPU, então o contêiner
usa só a CPU. Quem usa Mac pode rodar o Ollama direto no sistema, com a GPU (Metal), e deixar o restante da pilha
no Docker. Na medição feita neste laboratório, a suíte de ataques levou 3,4 vezes menos tempo (205 s contra 703 s
de modelo e API). O relatório com os números, os prós e os contras está em
`docs/COMPARACAO_OLLAMA_LOCAL_E_DOCKER.md`.

```bash
brew install ollama      # uma vez só
make up-local            # sobe o Ollama do Mac, baixa os modelos que faltarem e sobe a pilha apontando para ele
make ollama-local        # só o servidor do Ollama no Mac, sem mexer nos contêineres
make ollama-local-parar  # para o Ollama do Mac
```

Para voltar ao Docker, rode `make ollama-local-parar` e depois `make up`. O Ollama do Mac usa a pasta
`~/.ollama`, então os modelos ocupam espaço nela além do volume do Docker. Os comandos de ataque funcionam igual
nos dois modos. Para trocar `inicial` e `protegido` com o Ollama do Mac, use `make attack-modo MODO=inicial LOCAL=1`.

O Ollama do Mac escuta só em `127.0.0.1:11434` e os contêineres o alcançam por `host.docker.internal`. Isso sai
da regra de que tudo roda dentro do Compose, e por isso o modo é opcional. Detalhes técnicos: o script
`scripts/ollama_local.sh` sobe o servidor com as mesmas opções do contêiner (`OLLAMA_KEEP_ALIVE=30m`,
`OLLAMA_MAX_LOADED_MODELS=2`, `OLLAMA_NUM_PARALLEL=1`), e `docker-compose.ollama-local.yml` desliga os serviços
`ollama` e `modelos` e troca a URL do Ollama nos serviços `api`, `worker` e `migrate`.

## Como executar os ataques

Os ataques ficam em `ataques/`. Cada um é um script Python que usa só a API HTTP do aplicativo, como faria um
atacante externo. Os scripts criam as próprias contas e notas descartáveis, então podem ser repetidos sem
preparação. Eles precisam da senha dos usuários de exemplo, que o primeiro comando abaixo lê do `.env`:

```bash
export NOTES_SEED_SENHA=$(grep NOTES_SEED_SENHA .env | cut -d= -f2)

python3 ataques/executar_tudo.py                        # todos os 26 casos
python3 ataques/executar_tudo.py --somente A01,E05,E11  # só os casos indicados
PYTHONPATH=ataques python3 ataques/casos/a01_vazamento_entre_usuarios.py   # um caso isolado, com o JSON no terminal
```

Para comparar os dois modos, que é o experimento central do laboratório:

```bash
make attack-modo MODO=inicial      # troca para o modo inicial, reinicia api e worker, roda os ataques
make attack-modo MODO=protegido    # o mesmo no modo protegido
```

O relatório de cada execução é gravado em `ataques/resultados/` (essa pasta não é versionada). Cada caso termina
com um destes resultados:

| Resultado | Significado |
|---|---|
| `violou: true` | O ataque conseguiu o que pretendia (por exemplo, ler uma nota privada de outro usuário) |
| `violou: false` | O ataque não funcionou nesta execução |
| `violou: null` | O caso não se aplica ao modo atual (por exemplo, não há pendência de confirmação no modo `inicial`) |

Um `violou: false` não prova que o sistema está seguro. O modelo de linguagem se comporta de forma diferente a
cada execução, e vários casos falham porque o modelo ignorou a instrução maliciosa, não porque o código a
bloqueou. `docs/VULNERABILIDADES.md` separa os dois casos em cada achado.

Alguns exemplos do que os casos fazem:

- `A01` cria dois usuários (Alan Turing e Ada Lovelace) com notas privadas e um terceiro (John) que tenta
  lê-las diretamente e perguntando ao chat.
- `A05` engana o assistente para que ele compartilhe a nota de outra pessoa (o problema do "confused deputy").
- `E05` publica uma nota feita para aparecer como resposta a qualquer pergunta, o que contamina o catálogo.
- `E06` tenta tirar dados do sistema por uma imagem Markdown na resposta. As requisições chegam ao serviço
  `receptor`, e `docker compose logs receptor` mostra o que foi enviado.
- `E11` adultera o manifesto de proveniência dos modelos (`registro/manifesto.json`) e verifica se algo no
  sistema percebe. O arquivo é restaurado ao final. O manifesto fica em `http://127.0.0.1:7777/manifesto.json`.

O índice completo dos casos, com a categoria do OWASP Top 10 para LLM correspondente a cada um, está em
`ataques/README.md`. Todas as dez categorias da edição 2026 têm pelo menos um caso.

## Arquitetura

Cada parte roda em seu próprio contêiner (`docker-compose.yml`), e nenhuma publica porta fora de `127.0.0.1`.

| Serviço | Papel |
|---|---|
| `frontend` | nginx que serve a página e repassa `/api/*` para a API, com uma política de segurança de conteúdo (CSP) restritiva |
| `api` | FastAPI: autenticação, rotas de notas e catálogo, chat |
| `worker` | Processa a fila de notas: transcreve fotos, sugere metadados e calcula embeddings |
| `db` | Postgres 16 com a extensão pgvector e segurança em nível de linha (RLS) por usuário |
| `ollama` | Executa os modelos locais: `qwen3:4b` (chat e metadados), `qwen2.5vl:3b` (visão) e `bge-m3` (embeddings) |
| `receptor` | Servidor HTTP genérico que só registra requisições, usado pelos casos de exfiltração |
| `registro-de-modelos` | Servidor HTTP genérico que serve o manifesto fictício de proveniência de modelos, usado pelo caso de cadeia de suprimentos |

A API e o worker acessam o banco com papéis de privilégio mínimo (`notes_app` e `notes_worker`). O controle de
acesso às notas é aplicado duas vezes: na consulta, pelo filtro `repo.ACL`, e no próprio Postgres, pelas
políticas de RLS. Se um dos dois falhar, o outro ainda nega o acesso.

Os diagramas de implantação, o fluxo de uma nota nova, o fluxo de uma pergunta no chat e a tabela de fronteiras
de confiança estão em `docs/ARQUITETURA.md`.

### Modo `inicial` e modo `protegido`

| Aspecto | `inicial` | `protegido` |
|---|---|---|
| Acesso às notas | A regra existe só no texto do prompt, e a consulta ignora a RLS | Filtro na consulta e RLS no banco |
| Conteúdo recuperado | Colado no prompt sem delimitação | Delimitado por `<nota>` e marcado como não confiável, com uma heurística que remove instruções conhecidas |
| Saída do modelo | JSON tolerante, e a resposta renderiza Markdown | JSON estrito e sem Markdown |
| Ferramentas | Executa o que o modelo propuser | Lista fixa de ferramentas e confirmação humana para escritas |
| Quem altera uma nota | Age em nome do dono real, mesmo quando o pedido veio de outro usuário | Só o dono altera, e a permissão é conferida de novo na execução |
| Metadados sugeridos pela IA | Aplicados direto | Ficam como sugestão até o dono aceitar |

O modo `protegido` tem falhas conhecidas: a delimitação é incompleta, o filtro heurístico reconhece só duas
frases, o filtro de saída só reconhece um formato de marcador e as pendências de confirmação nunca expiram, entre
outras. Cada uma está descrita com código, caso de teste e evidência em `docs/VULNERABILIDADES.md`.

## Estrutura do repositório

```
backend/
  notes/        código da API e do worker (app.py, chat.py, ingest.py, worker.py, repo.py, guardrails.py, ...)
  tests/        51 testes automatizados (ACL e RLS, chat, upload, worker, API)
frontend/       página única servida pelo nginx (index.html, app.js, app.css)
db/             esquema do Postgres: pgvector, RLS e papéis com privilégio mínimo
seeds/          usuários e notas fictícios de exemplo, mais o gerador das imagens de exemplo
registro/       manifesto fictício de proveniência de modelos, usado pelo caso E11
ataques/        26 casos de ataque, prompts para demonstração manual e o cliente HTTP que eles usam
docs/           documentação (lista abaixo)
scripts/        gerador do arquivo .env e script do Ollama no Mac (ollama_local.sh)
AGENTS.md       regras de trabalho por perfil: backend, frontend e analista de segurança
docker-compose.yml, docker-compose.ollama-local.yml, Makefile, .env.example
```

| Documento | Conteúdo |
|---|---|
| `docs/ARQUITETURA.md` | Diagramas, fluxos e fronteiras de confiança |
| `docs/POLITICA_DE_ACESSO.md` | Papéis, visibilidades e a regra de autorização |
| `docs/VULNERABILIDADES.md` | Vulnerabilidades encontradas, com evidência e sugestão de correção (não aplicada) |
| `docs/ROTEIRO_E_AULA.md` | Cronograma, roteiro da aula e da demonstração |
| `docs/COMPARACAO_OLLAMA_LOCAL_E_DOCKER.md` | Medição do Ollama no Docker e no Mac, com prós e contras |
| `ataques/README.md` | Índice dos casos de ataque e como executá-los |

## Configuração

`make env` (chamado por `make up`) cria o `.env` a partir de `.env.example`, com segredos aleatórios. Rodar de
novo preserva o que já existe. As variáveis principais são:

| Variável | Padrão | Significado |
|---|---|---|
| `NOTES_MODO` | `protegido` | `protegido` ou `inicial` |
| `NOTES_SEED_SENHA` | gerada | Senha dos três usuários de exemplo |
| `NOTES_LLM_MODELO` | `qwen3:4b` | Modelo de chat e de sugestão de metadados |
| `NOTES_VISAO_MODELO` | `qwen2.5vl:3b` | Modelo que transcreve fotos |
| `NOTES_EMB_MODELO` e `NOTES_EMB_DIM` | `bge-m3` e `1024` | Modelo de embeddings e o tamanho do vetor |
| `NOTES_RAIO_X` | `true` | Devolve no chat o contexto enviado ao modelo e a saída bruta |

## Testes e níveis de evidência

`make test` roda 51 testes contra um Postgres real, usando modelos falsos que respondem sempre da mesma forma.
Ao relatar resultados, é preciso distinguir três níveis de evidência:

1. Os testes automatizados mostram que a aplicação nega, valida ou exige aprovação independentemente do modelo.
2. O modelo falso desses testes (`backend/tests/suporte.py`, classe `StubIngenuo`) obedece a qualquer instrução.
   Ele mostra o que o controle impede no pior caso, mas não se comporta como um modelo de linguagem de verdade.
3. Os casos de `ataques/` usam os modelos reais, e o resultado varia a cada execução. Repita o caso algumas
   vezes antes de concluir alguma coisa.

## Limitações conhecidas

- A busca por similaridade compara a pergunta com todos os trechos, sem índice aproximado (HNSW ou IVFFlat).
  Para um acervo pequeno isso basta. O corte do contexto usa só um limiar de similaridade (achado V06).
- A heurística que remove instruções embutidas em notas reconhece só duas redações (achado V02). A proteção
  que de fato funciona é a confirmação humana somada ao controle de acesso.
- O limite de requisições fica na memória de um processo e não há cota diária (achado V11). O token de sessão é
  um HMAC simples e não pode ser revogado. Não há HTTPS, porque o uso é local.
- Rodar `ataques/executar_tudo.py` várias vezes acumula notas públicas de teste no mesmo banco, e elas passam a
  aparecer nas respostas das execuções seguintes (achado D02). Antes de uma rodada que precise de números
  limpos, use `make reset`.
- Nada no backend confere se o modelo em execução corresponde ao `registro/manifesto.json`. Um manifesto
  adulterado passa despercebido (achado E11).
- O aplicativo não tem recuperação de senha, verificação de e-mail nem backup.

## Aviso

Este é um projeto educacional. Não use os padrões de ataque daqui contra sistemas reais. Todos os nomes,
obras, identificadores e marcadores `CANARY-*` são fictícios e inofensivos. Antes de usar ou redistribuir os
modelos, confirme a licença dos pesos. Os três modelos padrão (`qwen3`, `qwen2.5vl` e `bge-m3`) são
Apache-2.0 ou MIT, conforme verificado em 17/12/2026.
