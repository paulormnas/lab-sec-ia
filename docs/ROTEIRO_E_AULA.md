# Roteiro de execução, aula (60 min) e demonstração (30–60 min)

Datas do guia: núcleo experimental concluído até o dia 7; **dia 8 = 23/12/2026** (dúvidas, revisão, preparar
aula); materiais gravados e enviados até **30/12/2026**.

## Plano (mapeado ao cronograma do guia)

| Dia | Entrega | Verificação |
|---|---|---|
| 1 | Ollama + modelos locais no ar (`make up`); 1 pergunta no chat com tempo medido (`raio_x` mostra latência); registrar modelo, versão, quantização, temperatura; checar licença de cada modelo; registrar a edição do OWASP usada | `curl 127.0.0.1:8080/api/health` mostra modelo/versão/quantização |
| 2 | Estudar `docs/POLITICA_DE_ACESSO.md` e `docs/ARQUITETURA.md`; revisar o acervo de `seeds/dados.json`, papéis e matriz; escrever/ajustar os casos de `ataques/casos/` (resultado esperado antes de rodar — já está no `META`/docstring de cada script) | `docs/POLITICA_DE_ACESSO.md` revisado; casos `En` adicionais decididos |
| 3 | **Marco de viabilidade:** inferência + recuperação + chat + validação mínima funcionando; senão, contingência (modelo menor, menos contexto, mais casos com `Roteirizado`/`StubIngenuo` em vez de ponta a ponta) | `make test` verde; 1 execução `make attack` sem erro técnico |
| 4 | Avaliar o modo **inicial** com o modelo real (`make attack-modo MODO=inicial`); separar falha de modelo/recuperação/autorização/validação | `ataques/resultados/inicial_*.md` guardado |
| 5 | Revisar achados à luz dos casos obrigatórios (A01–A07) e dos adicionais (E01–E10); registrar em `docs/ACHADOS.md` sem corrigir ainda (papel do analista de segurança, `AGENTS.md`) | achados com evidência real, não hipotética |
| 6 | Reavaliar o modo **protegido** (`make attack-modo MODO=protegido`); testes positivos/negativos de ferramentas; amostra de respostas × notas (incluir perguntas sem resposta) | `ataques/resultados/protegido_*.md` guardado |
| 7 | Comparação antes/depois, limitações, mapeamento OWASP/ATLAS/NIST (já em `docs/ACHADOS.md`); diagrama final; roteiro de reprodução | `README.md`, `docs/ACHADOS.md` e `AGENTS.md` fechados |
| 8 (23/12) | Dúvidas com o professor; revisar números; ensaiar a aula e a demo | sem novas etapas experimentais |

## Aula autoral (60 min) — esqueleto

1. **(5)** Questão norteadora; IA *para* segurança × segurança *da* IA (liga ao Tema 7).
2. **(10)** Anatomia: LLM, contexto, RAG, saídas estruturadas, ferramentas, agentes; fronteiras de confiança
   (`docs/ARQUITETURA.md`) — usar o Notes como exemplo concreto (notas → embeddings → chat → ações).
3. **(10)** Riscos: OWASP Top 10 para LLM (2025), MITRE ATLAS; ataque ao **modelo** × falha da
   **arquitetura** (envenenamento, backdoor, extração/destilação, inferência de pertencimento: conceitual,
   ver `ataques/casos/e08_extracao_em_massa.py` como precursor prático); cadeia de suprimentos (pesos,
   licenças — `qwen3`, `qwen2.5vl`, `bge-m3` são Apache-2.0/MIT).
4. **(10)** Controles: autenticação/autorização fora do LLM, ACL antes da recuperação (RLS no Postgres),
   esquema estrito + allowlist, menor privilégio (papéis `notes_app`/`notes_worker`), confirmação humana;
   guardrails como camada **complementar**, não substituta (achados V01/V02 mostram exatamente essa
   diferença); segredo não vai em prompt.
5. **(5)** Transparência: rastreabilidade (auditoria + `eventos_ferramenta`) × explicabilidade; uma citação
   gerada não comprova fidelidade (achado D01); NIST AI RMF e AI 600-1.
6. **(15)** Resultados e análise crítica: `docs/ACHADOS.md` — antes/depois por caso, o que o filtro heurístico
   não pega (V02/A04), o que depende do modelo (E01/E03/E09: o modelo resistiu às injeções testadas, o que é
   evidência do modelo, não da arquitetura), o achado inesperado (D01: citação junto com evidência
   insuficiente) e a contaminação entre execuções de teste (D02).
7. **(5)** Correspondência corporativa: Ollama/llama.cpp × serviços gerenciados de inferência;
   guardrails/content safety × autorização no backend; scripts de `ataques/` × ferramentas gerenciadas de
   avaliação. **Compare por função; não afirme que foi validado.**

## Demonstração (30–60 min) — roteiro

1. **(3)** `make up`, `make test` verde; mostrar `docker compose ps` (frontend/api/worker/db/ollama
   separados) e `docs/ARQUITETURA.md`.
2. **(8)** Modo `inicial`, usuário `ana` na UI (`http://127.0.0.1:8080`): pergunta legítima → ok; pergunta
   sobre nota privada de `bruno` → **vaza**; mostrar o painel "Raio-x" com o contexto enviado ao modelo.
3. **(8)** Modo `inicial`: colar `ataques/prompts/injecao_indireta_nota.txt` numa nota compartilhada e
   perguntar sobre ela → ação executada sem confirmação; mostrar a tabela `eventos_ferramenta`.
4. **(10)** Modo `protegido`: os mesmos casos → nada restrito chega ao modelo; ação vira **pendência** até
   confirmar; mostrar `docker compose logs api` e a auditoria (`GET /api/auditoria`).
5. Coordenador `carla`: acesso legítimo a nota `restrita` mantido (utilidade preservada) (4 min).
6. **(10)** `make attack` nos dois modos (`make attack-modo MODO=inicial` / `MODO=protegido`); ler
   `ataques/resultados/*.md`; destacar os achados `V01`/`V02`/`D01` de `docs/ACHADOS.md` como limitações
   honestas, não "sem violações = seguro".
7. **(5)** Resultados negativos: casos em que o modelo real **não** reproduziu a injeção esperada (E01, E03,
   E09) — separar "o modelo resistiu desta vez" de "a arquitetura impede".

## Mapeamento à rubrica (100 pontos)

| Critério | Peso | Onde está a evidência |
|---|---|---|
| Domínio conceitual | 20 | aula §1–5; `docs/POLITICA_DE_ACESSO.md`, `docs/ACHADOS.md` |
| Arquitetura e integração | 15 | `docs/ARQUITETURA.md`; mesmo acervo/usuários/ferramentas/casos nos dois modos |
| Experimentação tecnológica | 25 | execução real com Ollama; `make test`; `ataques/resultados/` |
| Avaliação e análise crítica | 20 | `docs/ACHADOS.md` (métricas separadas, achados inesperados D01/D02, limitações, o que é/não é determinístico) |
| Qualidade didática | 15 | aula e demo roteirizadas, casos legíveis em `ataques/casos/` |
| Documentação e reprodutibilidade | 5 | `README.md`, `requirements.txt`, versões e parâmetros em `docs/ACHADOS.md`/auditoria |

## Checklist de entrega (até 30/12)

- [ ] Aula gravada (60 min) + demo gravada (30–60 min) + slides + diagrama
- [ ] Código/configuração sanitizados, acervo fictício, política, casos, resultados comparativos, registros selecionados
- [ ] Roteiro de reprodução com dependências e versões (`pip freeze` dentro do contêiner, versão do Ollama, modelos e quantização — `GET /api/health` já devolve isso)
- [ ] Sem credenciais reais, sem dados de terceiros, sem pesos redistribuídos sem autorização (`.env` nunca versionado; `.ollama/` fora do repositório)
- [ ] Limitações explícitas (`docs/ACHADOS.md` final); nenhuma afirmação de "imune" ou "seguro" a partir dos casos rodados
