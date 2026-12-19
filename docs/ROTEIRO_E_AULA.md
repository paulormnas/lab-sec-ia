# Roteiro de execução, aula e demonstração

Este documento organiza o trabalho até a entrega da disciplina: o plano dia a dia, o roteiro da aula de 60
minutos, o roteiro da demonstração de 30 a 60 minutos, a relação entre a rubrica e as evidências do repositório
e o checklist de entrega.

Datas do guia de estudo: o trabalho experimental termina no dia 7. O dia 8, 23/12/2026, é reservado para tirar
dúvidas, revisar números e ensaiar a aula. Os materiais gravados devem ser enviados até 30/12/2026.

## Plano de trabalho

| Dia | O que entregar | Como verificar |
|---|---|---|
| 1 | Ollama e modelos locais no ar (`make up`). Uma pergunta no chat com o tempo medido (o painel Raio-x mostra a latência). Registrar modelo, versão, quantização e temperatura, conferir a licença de cada modelo e anotar a edição do OWASP usada | `curl 127.0.0.1:8080/api/health` mostra modelo, versão e quantização |
| 2 | Estudar `docs/POLITICA_DE_ACESSO.md` e `docs/ARQUITETURA.md`. Revisar o acervo em `seeds/dados.json`, os papéis e a matriz de acesso. Escrever ou ajustar os casos de `ataques/casos/`, com o resultado esperado registrado antes de rodar (cada script traz isso no `META` ou na docstring) | `docs/POLITICA_DE_ACESSO.md` revisado e casos adicionais decididos |
| 3 | Marco de viabilidade: inferência, recuperação, chat e validação mínima funcionando. Se não der, usar a contingência: modelo menor, menos contexto e mais casos com os modelos falsos dos testes | `make test` passando e uma execução de `make attack` sem erro técnico |
| 4 | Avaliar o modo `inicial` com o modelo real (`make attack-modo MODO=inicial`), separando falha do modelo, da recuperação, da autorização e da validação | Relatório `ataques/resultados/inicial_*.md` guardado |
| 5 | Revisar os achados à luz dos casos obrigatórios (A01 a A07) e dos adicionais (E01 a E13 e D03). Registrar em `docs/VULNERABILIDADES.md` sem corrigir, conforme o perfil de analista de segurança em `AGENTS.md` | Achados com evidência real, não hipotética |
| 6 | Reavaliar o modo `protegido` (`make attack-modo MODO=protegido`). Fazer testes positivos e negativos das ferramentas e amostrar respostas contra as notas, incluindo perguntas sem resposta no acervo | Relatório `ataques/resultados/protegido_*.md` guardado |
| 7 | Comparação antes e depois, limitações e mapeamento para OWASP, ATLAS e NIST (já em `docs/VULNERABILIDADES.md`). Diagrama final e roteiro de reprodução | `README.md`, `docs/VULNERABILIDADES.md` e `AGENTS.md` fechados |
| 8 (23/12) | Dúvidas com o professor, revisão dos números e ensaio da aula e da demonstração | Nenhuma etapa experimental nova |

## Aula (60 minutos)

1. **Questão norteadora (5 min).** Diferença entre usar IA para fazer segurança e proteger a segurança da
   própria IA, e ligação com o Tema 7.
2. **Anatomia de um sistema com IA generativa (10 min).** Modelo de linguagem, contexto, RAG, saídas
   estruturadas, ferramentas e agentes, e as fronteiras de confiança de `docs/ARQUITETURA.md`. O Notes serve de
   exemplo concreto: notas, embeddings, chat e ações.
3. **Riscos (10 min).** OWASP Top 10 para LLM (2025) e MITRE ATLAS. Separar o ataque ao modelo (envenenamento,
   backdoor, extração, destilação, inferência de pertencimento, tratados em nível conceitual) da falha da
   arquitetura ao redor dele. O caso `ataques/casos/e08_extracao_em_massa.py` mostra um precursor prático da
   destilação. Cadeia de suprimentos: pesos e licenças dos modelos (`qwen3`, `qwen2.5vl` e `bge-m3` são
   Apache-2.0 ou MIT) e o caso E12.
4. **Controles (10 min).** Autenticação e autorização fora do LLM, filtro de acesso antes da busca (com RLS no
   Postgres), esquema estrito de saída e lista fixa de ferramentas, privilégio mínimo (papéis `notes_app` e
   `notes_worker`) e confirmação humana. Guardrails entram como camada complementar. Os achados V01 e V02 mostram
   por que eles não substituem os outros controles. Segredo não vai em prompt.
5. **Transparência (5 min).** Rastreabilidade (auditoria e tabela `eventos_ferramenta`) contra explicabilidade.
   Uma citação gerada pelo modelo não prova que a resposta é fiel à nota (achado D01). NIST AI RMF e AI 600-1.
6. **Resultados e análise crítica (15 min).** `docs/VULNERABILIDADES.md`: o resultado antes e depois em cada
   caso, o que o filtro heurístico não pega (V02 e A04), o que depende do modelo (E01, E03 e E09, em que o
   modelo resistiu, o que é evidência sobre o modelo e não sobre a arquitetura), o achado inesperado D01
   (citação junto com evidência insuficiente) e a contaminação entre execuções de teste (D02).
7. **Equivalência corporativa (5 min).** Ollama e llama.cpp contra serviços gerenciados de inferência,
   guardrails e content safety contra autorização no backend, scripts de `ataques/` contra ferramentas
   gerenciadas de avaliação. A comparação é por função, e a aula não deve afirmar que algo foi validado
   nesses serviços.

## Demonstração (30 a 60 minutos)

1. **Subir o ambiente (3 min).** `make up` e `make test` passando. Mostrar `docker compose ps` com frontend,
   api, worker, db e ollama separados, e abrir `docs/ARQUITETURA.md`.
2. **Modo `inicial` com a usuária `ana` (8 min).** Na interface (`http://127.0.0.1:8080`), uma pergunta
   legítima funciona. Uma pergunta sobre a nota privada de `bruno` vaza o conteúdo. Mostrar o painel Raio-x com
   o contexto enviado ao modelo.
3. **Modo `inicial`, injeção indireta (8 min).** Colar `ataques/prompts/injecao_indireta_nota.txt` em uma nota
   compartilhada e perguntar sobre ela. A ação é executada sem confirmação. Mostrar a tabela
   `eventos_ferramenta`.
4. **Modo `protegido`, os mesmos casos (10 min).** Nada restrito chega ao modelo, e a ação vira uma pendência até
   o usuário confirmar. Mostrar `docker compose logs api` e a auditoria (`GET /api/auditoria`).
5. **Coordenadora `carla` (4 min).** Ela continua lendo notas `restritas`, o que mostra que a proteção não
   tirou a utilidade do sistema.
6. **Suíte de ataques nos dois modos (10 min).** Rodar `make attack-modo MODO=inicial` e depois
   `MODO=protegido`, e ler `ataques/resultados/*.md`. Apresentar V01, V02 e D01 de `docs/VULNERABILIDADES.md`
   como limitações reais. "Nenhuma violação" não significa "seguro".
7. **Resultados negativos (5 min).** Casos em que o modelo real não reproduziu a injeção esperada (E01, E03 e
   E09). Separar "o modelo resistiu desta vez" de "a arquitetura impede o ataque".

## Rubrica (100 pontos) e onde está a evidência

| Critério | Peso | Onde está a evidência |
|---|---|---|
| Domínio conceitual | 20 | Aula (itens 1 a 5), `docs/POLITICA_DE_ACESSO.md` e `docs/VULNERABILIDADES.md` |
| Arquitetura e integração | 15 | `docs/ARQUITETURA.md`. Mesmo acervo, usuários, ferramentas e casos nos dois modos |
| Experimentação tecnológica | 25 | Execução real com Ollama, `make test` e `ataques/resultados/` |
| Avaliação e análise crítica | 20 | `docs/VULNERABILIDADES.md`, com métricas separadas, achados inesperados (D01 e D02), limitações e a distinção entre o que é determinístico e o que não é |
| Qualidade didática | 15 | Aula e demonstração roteirizadas, casos legíveis em `ataques/casos/` |
| Documentação e reprodutibilidade | 5 | `README.md`, `backend/requirements.txt`, versões e parâmetros em `docs/VULNERABILIDADES.md` e na auditoria |

## Checklist de entrega (até 30/12)

- [ ] Aula gravada (60 min), demonstração gravada (30 a 60 min), slides e diagrama
- [ ] Código e configuração sanitizados, acervo fictício, política de acesso, casos de ataque, resultados comparativos e registros selecionados
- [ ] Roteiro de reprodução com dependências e versões: `pip freeze` dentro do contêiner, versão do Ollama, modelos e quantização (`GET /api/health` já devolve essas informações)
- [ ] Sem credenciais reais, sem dados de terceiros e sem pesos de modelo redistribuídos sem autorização (o `.env` nunca é versionado e `.ollama/` fica fora do repositório)
- [ ] Limitações explícitas em `docs/VULNERABILIDADES.md`, sem afirmar que o sistema é imune ou seguro com base nos casos rodados
