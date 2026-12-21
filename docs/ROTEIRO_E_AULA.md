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

## Aula (cerca de 67 minutos)

Os slides ficam em `docs/aula/Seguranca-de-agentes-de-IA.pdf` (34 slides, numerados, no padrão do Inmetro). Só o PDF é
versionado: o `.pptx` e o roteiro do apresentador (`Seguranca-de-agentes-de-IA-roteiro.md`, com as notas de cada
slide, os casos reais, as fontes e os nomes completos das técnicas do MITRE ATLAS) ficam locais e são ignorados pelo
git. A aula é gravada, e a mudança de parte é dita em voz alta, porque os slides não têm divisores, só um rótulo de
parte acima do título. O guia admite passar alguns minutos dos 60 previstos.

0. **Abertura e encerramento (cerca de 7 min).** Capa, roteiro com a questão norteadora do guia, "o que levar desta
   aula" com a resposta à questão norteadora, e perguntas.
1. **Conceitos básicos (17 min).** IA e cibersegurança em três papéis (defender, atacar e ser o alvo) e um slide de
   IA aplicada à segurança da informação (§3.1 do guia: aprendizado supervisionado e não supervisionado,
   classificação, detecção de anomalias, análise de telemetria, inteligência de ameaças, LLM na triagem, na
   investigação e na produção de relatórios; limitações: qualidade dos dados, deriva, falsos positivos, alucinação,
   confidencialidade e supervisão humana; relação com o Tema 7). Depois, o que é IA generativa, como um LLM é
   construído (dados, pré-treinamento, pós-treinamento, avaliação, implantação e operação, com a definição de
   guardrails como filtros que barram pedidos e respostas proibidos), como o modelo responde, limites e
   alucinação, palavras e vetores, embeddings na prática (busca semântica), RAG, agentes e o problema central:
   tudo é texto.
2. **Referências de ameaças (6 min).** Frameworks de segurança para IA (OWASP, MITRE ATLAS e NIST AI RMF) e as 10
   ameaças do OWASP Top 10 para LLM na edição 2026, em um único slide. Vem antes dos ataques para que cada slide de
   ataque já chegue com seu código.
3. **Ataques e defesas (26 min).** Dois alvos, o modelo (treinamento e ajuste fino: exemplos adversariais,
   envenenamento, backdoor, extração e destilação, inferência de pertencimento e memorização, em nível conceitual)
   e a aplicação (inferência, recuperação e chamadas de ferramentas). O caso `ataques/casos/e08_extracao_em_massa.py`
   mostra um precursor prático da destilação. A cadeia de suprimentos inclui dependências, pesos e artefatos de
   modelos, licenças e procedência. Depois, um diagrama genérico da arquitetura de um sistema com IA generativa
   (slide 17, "Arquitetura e fronteiras de confiança", desenhado com formas nativas para que o texto fique legível
   no PDF: entrada de dados não estruturados, ingestão, bancos SQL, vetorial e de grafo, frontend como interface do
   usuário, backend com orquestração RAG e ferramentas, modelo e saída), com o caminho de preparar os dados, o
   caminho de responder e as cinco fronteiras de confiança em vermelho. Em seguida, os ataques, cada um com o
   código do OWASP 2026 e do MITRE ATLAS (dados oficiais, versão 2026.11) no topo e um caso real com fonte:

   | Slide | Ataque | OWASP | MITRE ATLAS |
   |---|---|---|---|
   | 16 | Dois alvos (modelo) | LLM04, LLM05 | AML.T0020, AML.T0005.001 |
   | 18 | Injeção direta | LLM01 | AML.T0051.000, AML.T0054 |
   | 19 | Prompt de sistema não é cofre | LLM08 | AML.T0069.002 |
   | 20 | Injeção indireta | LLM01 | AML.T0051.001 |
   | 21 | Vazamento por acesso indevido | LLM02, LLM09 | AML.T0085.000 |
   | 22 | Abuso de ferramentas | LLM03 | AML.T0053, AML.T0086 |
   | 23 | Vazamento pela resposta | LLM10, LLM02 | AML.T0077 |
   | 24 | Envenenamento da base | LLM05, LLM09 | AML.T0070 |

   O slide 19 separa a confidencialidade do prompt de sistema da proteção de dados e permissões (§3.4). O slide 21
   mostra a exposição entre usuários, e o 22 aplica o menor privilégio às ferramentas. A parte fecha com a defesa
   em camadas (autenticação e autorização fora do LLM, segregação por usuário e papel antes da busca, com RLS no
   Postgres, documento como dado, saída estrita, confirmação humana, registro e limites contra o consumo ilimitado,
   LLM06, AML.T0034 e AML.T0029) e com o slide "Determinístico ou probabilístico" (§8: o que os controles
   determinísticos garantem e o que depende do comportamento probabilístico do modelo, da qualidade da recuperação
   e da supervisão humana). Guardrails são camada complementar, e os achados V01 e V02 mostram por que não
   substituem os outros controles. Cadeia de suprimentos: pesos e licenças dos modelos (`qwen3`, `qwen2.5vl` e
   `bge-m3` são Apache-2.0 ou MIT) e o caso E11.
4. **Governança e mercado (8 min).** Transparência (rastreabilidade contra explicabilidade, a citação gerada que não
   prova fidelidade, achado D01, e as quatro funções do NIST AI RMF), a equivalência corporativa por função
   (inferência e RAG, proteção de entradas e saídas, avaliação com pytest ou Promptfoo, e governança; a aula não
   afirma que algo foi validado nesses serviços) e "Do laboratório à produção" (§11: conceitos transferíveis,
   controles que continuam com o desenvolvedor, lacunas de escala, disponibilidade, governança, suporte e gestão de
   incidentes, e por que um bom resultado no laboratório não garante proteção em produção).
5. **Projeto lab-sec-ia (3 min).** Um slide com o contexto, o repositório e os pontos gerais. O uso do sistema
   fica para a demonstração.

O que os slides **não** cobrem, e deve ir para a demonstração gravada: o diagrama de arquitetura do Notes e as
fronteiras de confiança do projeto (`docs/ARQUITETURA.md`; a aula traz só o diagrama genérico do slide 17), a
matriz de autorização (`docs/POLITICA_DE_ACESSO.md`), o resultado antes e depois de cada caso, o que o filtro
heurístico não pega (V02 e A04), o que depende do modelo (E01, E03 e E09, em que o modelo resistiu, o que é
evidência sobre o modelo e não sobre a arquitetura), o achado inesperado D01 (citação junto com evidência
insuficiente), a contaminação entre execuções de teste (D02) e as métricas separadas (violações, tarefas
legítimas, bloqueios indevidos, fontes e latência).

Edição do OWASP: a aula usa a lista 2026 (Agência excessiva subiu de 6º para 3º, Saída inadequada caiu de 5º para
10º e Vazamento do prompt de sistema virou Exposição de contexto oculto). Registrar a edição usada junto com os
resultados, como pede o guia, e manter o laboratório e a aula na mesma edição.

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
| Domínio conceitual | 20 | Aula (partes 1 a 4), `docs/POLITICA_DE_ACESSO.md` e `docs/VULNERABILIDADES.md` |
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
