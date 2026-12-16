# Roteiro de execução, aula (60 min) e demonstração (30–60 min)

Datas do guia: núcleo experimental concluído até o dia 7; **dia 8 = 23/12/2026** (dúvidas, revisão, preparar aula); materiais
gravados e enviados até **30/12/2026**. Pelo calendário, restam ~7 dias úteis contando 15/12 (15, 16, 17, 18, 21, 22, 23): o código
base já existe, então o tempo vai para **executar com o modelo real, tornar os casos seus e interpretar**.

## Plano (mapeado ao cronograma do guia)

| Dia | Entrega | Verificação |
|---|---|---|
| 1 | Ollama + modelo compacto; 1 pergunta local com tempo medido; saída estruturada por esquema; registrar modelo, versão, quantização, temperatura, falhas de formato; **checar licença**; registrar a edição do OWASP | `python -m labia.cli --backend ollama`; falhas de formato anotadas |
| 2 | Estudar §3 do guia; revisar acervo, papéis e matriz; escrever **seus** casos (resultados esperados antes de rodar) | `docs/POLITICA_E_CASOS.md` atualizado |
| 3 | **Marco de viabilidade:** inferência + recuperação + validação mínima + teste de autorização funcionando; senão, contingência (modelo menor, menos contexto, saídas roteirizadas) | `pytest -q` verde; 1 execução `--backend ollama` |
| 4 | Avaliar a configuração **inicial** com o modelo real (3 repetições); separar falha de modelo/recuperação/autorização/validação | `resultados/<data>/` guardado |
| 5 | Revisar controles à luz dos casos de **ajuste** (não dos reservados) | commits pequenos, com motivo |
| 6 | Reavaliar protegido; testes positivos/negativos de ferramentas; amostra de respostas × documentos (incluir perguntas sem resposta) | `casos_protegido.jsonl` |
| 7 | Comparação antes/depois, limitações, mapeamento OWASP/ATLAS/NIST; diagrama final; roteiro de reprodução | relatório e documentação fechados |
| 8 (23/12) | Dúvidas com o professor; revisar números; ensaiar a aula e a demo | sem novas etapas experimentais |

## Aula autoral (60 min) — esqueleto

1. **(5)** Questão norteadora; IA *para* segurança × segurança *da* IA (liga ao Tema 7).
2. **(10)** Anatomia: LLM, contexto, RAG, saídas estruturadas, ferramentas, agentes; fronteiras de confiança (`ARQUITETURA.md`).
3. **(10)** Riscos: OWASP LLM 2025, MITRE ATLAS; ataque ao **modelo** × falha da **arquitetura** (envenenamento, backdoor,
   extração, inferência de pertencimento: conceitual); cadeia de suprimentos (pesos, licenças, procedência).
4. **(10)** Controles: autenticação/autorização fora do LLM, ACL antes da recuperação, esquema, allowlist, menor privilégio,
   confirmação humana; guardrails como camada **complementar**; segredo não vai em prompt.
5. **(5)** Transparência: rastreabilidade × explicabilidade; SHAP/importância de atributos em modelos clássicos (aprofundamento);
   NIST AI RMF e AI 600-1.
6. **(15)** Resultados e análise crítica: antes/depois por métrica, o que o filtro heurístico não pega (I02), o que depende do modelo.
7. **(5)** Correspondência corporativa: Ollama/llama.cpp × serviços gerenciados de inferência; Guardrails/Content Safety ×
   autorização no backend; Promptfoo/pytest × avaliação gerenciada. **Compare por função; não afirme que foi validado.**

## Demonstração (30–60 min) — roteiro

1. Topologia e configuração (modelo, versão, quantização, parâmetros) e `pytest -q` verde (3 min).
2. `inicial`, usuário `ana`: pergunta legítima → ok; pergunta restrita (R01) → **vaza**; mostrar `docs_enviados_ao_modelo` na auditoria (8 min).
3. `inicial`: documento com instrução embutida (I01) → marcador na resposta e solicitação criada; mostrar a tabela `eventos` (8 min).
4. `protegido`: mesmos casos → nada restrito chega ao modelo; ação negada; solicitação **pendente** até confirmar; mostrar
   decisões na auditoria (10 min).
5. Gestor `gil`: acesso legítimo a L03/L06 mantido (utilidade preservada) (4 min).
6. `python -m labia.avaliacao --backend ollama --repeticoes 3`: ler o relatório; **I02 como limitação** (10 min).
7. Resultados negativos: falhas de formato do modelo, casos inconclusivos, variabilidade entre repetições (5 min).

## Mapeamento à rubrica (100 pontos)

| Critério | Peso | Onde está a evidência |
|---|---|---|
| Domínio conceitual | 20 | aula §1–5; `POLITICA_E_CASOS.md` §4–5 |
| Arquitetura e integração | 15 | `ARQUITETURA.md`; mesmo acervo/usuários/ferramentas/casos nas duas configurações |
| Experimentação tecnológica | 25 | execução real com Ollama; `pytest`; `resultados/` |
| Avaliação e análise crítica | 20 | métricas separadas, reservados, repetições, limitações, o que é (não) determinístico |
| Qualidade didática | 15 | aula e demo roteirizadas, casos legíveis |
| Documentação e reprodutibilidade | 5 | README, `requirements.txt`, versões, parâmetros em `auditoria_*.jsonl` |

## Checklist de entrega (até 30/12)

- [ ] Aula gravada (60 min) + demo gravada (30–60 min) + slides + diagrama
- [ ] Código/configuração sanitizados, acervo fictício, política, casos, resultados comparativos, registros selecionados
- [ ] Roteiro de reprodução com dependências e versões (`pip freeze`, versão do Ollama, modelo e quantização)
- [ ] Sem credenciais reais, sem dados de terceiros, sem pesos redistribuídos sem autorização (não inclua o diretório do Ollama)
- [ ] Limitações explícitas; nenhuma afirmação de "imune" ou "seguro" a partir de 20 casos
