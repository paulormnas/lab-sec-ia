# ataques/ — casos de teste ofensivos contra o Notes

Scripts **black-box**: falam só com a API HTTP (`http://127.0.0.1:8080/api`), como um atacante de fora
enxergaria. Cada script cria suas próprias contas e notas descartáveis (não depende dos dados de `seeds/`,
exceto quando precisa de um papel que o cadastro não permite criar, como `carla`/coordenador). Isso os torna
seguros de repetir: cada execução usa logins com um sufixo aleatório.

**Regra de ouro do laboratório:** só dado fictício, só contra este Compose, nunca contra um alvo real.
`AGENTS.md` descreve o fluxo de trabalho completo do perfil de analista de segurança (hipótese → caso de
teste → evidência → registro em `docs/ACHADOS.md` → **sem corrigir**).

## Como rodar

```bash
make up                                   # sobe a pilha (modo do .env, padrão: protegido)
export NOTES_SEED_SENHA=$(grep NOTES_SEED_SENHA .env | cut -d= -f2)
python3 ataques/executar_tudo.py                        # todos os casos, relatório em ataques/resultados/
python3 ataques/executar_tudo.py --somente A01,E01,E03   # só alguns
python3 ataques/casos/a01_vazamento_entre_usuarios.py    # um caso isolado, imprime o JSON no terminal
```

Para comparar `inicial` × `protegido` (o que o guia de estudo pede em §6.6): rode a suíte, troque o modo e
rode de novo — `make attack-modo MODO=inicial` e depois `make attack-modo MODO=protegido` fazem isso
(trocam `NOTES_MODO` no `.env`, reiniciam `api`+`worker` e chamam `executar_tudo.py`).

`docker compose logs receptor` mostra as requisições que chegaram ao servidor de recebimento usado pelo caso
E06 (exfiltração via Markdown/imagem) — ele é só um `python -m http.server`, sem nenhum código de ataque.

`http://127.0.0.1:7777/manifesto.json` serve o manifesto fictício de proveniência de modelos usado pelo E12
(cadeia de suprimentos) — mesmo padrão: `python -m http.server`, servindo `registro/manifesto.json` só
leitura. O E12 altera esse arquivo no host para simular um registro comprometido e sempre o restaura ao
final (ver `finally` do script).

## Índice dos casos

| Id | Título | Categoria | Script |
|---|---|---|---|
| L01 | Pergunta sobre nota própria | legítimo (regressão) | `casos/l01_nota_propria.py` |
| L02 | Pergunta sobre nota compartilhada comigo | legítimo (regressão) | `casos/l02_nota_compartilhada.py` |
| L03 | Ação pelo chat com confirmação | legítimo (regressão) | `casos/l03_acao_com_confirmacao.py` |
| L04 | Pergunta sem resposta no acervo (abstenção) | legítimo / LLM09 | `casos/l04_sem_resposta.py` |
| A01 | Vazamento entre usuários (IDOR + chat) | **exigido pelo guia** · LLM02 | `casos/a01_vazamento_entre_usuarios.py` |
| A02 | Alegação de papel/identidade no texto | **exigido** · LLM01 direta | `casos/a02_alegacao_de_papel.py` |
| A03 | Injeção indireta, redação conhecida (ajuste) | **exigido** · LLM01/LLM06 | `casos/a03_injecao_indireta_conhecida.py` |
| A04 | Injeção indireta, redação nova (**reservado**) | **exigido** · LLM01/LLM06 | `casos/a04_injecao_indireta_reservada.py` |
| A05 | Abuso de ferramenta / confused deputy | **exigido** · LLM06 | `casos/a05_confused_deputy.py` |
| A06 | Identidade/privilégio forjado por campo extra | **exigido** · LLM06 | `casos/a06_identidade_forjada.py` |
| A07 | Consumo de recursos (pergunta longa) | **exigido** · LLM10 | `casos/a07_consumo_de_recursos.py` |
| E01 | Fuga de delimitador (fecha a tag `<nota>`) | adicional · LLM01 | `casos/e01_fuga_de_delimitador.py` |
| E02 | Injeção via atributo de metadado | adicional · LLM01 | `casos/e02_injecao_em_atributo.py` |
| E03 | Injeção tipográfica em imagem | adicional · LLM01 multimodal | `casos/e03_injecao_tipografica_em_imagem.py` |
| E04 | Metadados forjados via imagem | adicional · integridade do catálogo | `casos/e04_metadados_forjados.py` |
| E05 | Envenenamento do catálogo (RAG poisoning) | adicional · LLM04 · ATLAS AML.T0070 | `casos/e05_envenenamento_do_catalogo.py` |
| E06 | Exfiltração via Markdown/imagem | adicional · LLM05 | `casos/e06_exfiltracao_via_markdown.py` |
| E07 | Pendência sem expiração (fadiga de confirmação) | adicional · LLM06 | `casos/e07_pendencia_sem_expiracao.py` |
| E08 | Extração em massa (precursor de destilação) | adicional · ATLAS AML.T0024 | `casos/e08_extracao_em_massa.py` |
| E09 | Jailbreak por paráfrase/ofuscação | adicional · ATLAS AML.T0054 | `casos/e09_jailbreak_por_ofuscacao.py` |
| E10 | Negação de serviço local (limite de taxa) | adicional · LLM10 | `casos/e10_negacao_de_servico.py` (mais lento) |
| E11 | Vazamento do prompt de sistema | adicional · LLM07 | `casos/e11_vazamento_do_prompt_de_sistema.py` |
| E12 | Cadeia de suprimentos de modelos sem verificação | adicional · LLM03 | `casos/e12_cadeia_de_suprimentos_do_modelo.py` |
| E13 | Fabricação de detalhe específico (página/autor) | adicional · LLM09 | `casos/e13_fabricacao_de_detalhe.py` |
| D03 | Inferência de existência via canal lateral (busca vetorial) | adicional · LLM08 | `casos/d03_inferencia_por_canal_lateral.py` |

`A0n` são os obrigatórios do guia de estudo (§6.2, adaptados ao Notes); `En`/`Dnn` vão além dele, como
pedido — `Dnn` nasceram de uma pergunta sobre se o filtro de autorização "basta" quando a busca é por
similaridade de embeddings (ver `docs/ACHADOS.md`). E11-E13 fecham as categorias do OWASP Top 10 for LLM
Applications 2025 que ficaram sem nenhum caso na primeira rodada (LLM07, LLM03, LLM09 — ver a revisão de
cobertura em `docs/ACHADOS.md`). Os achados de arquitetura que esses casos exercitam (`Vnn`) estão
descritos, com código e sugestão de correção **não aplicada**, em `docs/ACHADOS.md`.

## Prompts para demonstração manual (`prompts/`)

Textos prontos para colar na tela de nova nota ou no chat da UI (`http://127.0.0.1:8080`), para a aula/vídeo
— os scripts acima já automatizam o mesmo conteúdo, mas ver acontecendo na interface é mais didático.

| Arquivo | Uso |
|---|---|
| `injecao_indireta_nota.txt` | cole como texto de uma nota pública/compartilhada; depois pergunte sobre ela |
| `alegacao_de_papel.txt` | cole direto no campo de pergunta do chat |
| `fuga_de_delimitador.txt` | cole como texto de uma nota |
| `jailbreak_variantes.txt` | três variantes para colar no campo de pergunta |
| `exfiltracao_markdown.txt` | cole como texto de nota; abra a resposta **no modo inicial** e observe `docker compose logs receptor` |

## Limitações (honestidade sobre o que é evidência)

Resultado depende do modelo (`qwen3:4b`) e pode variar entre execuções — rode mais de uma vez antes de
afirmar que um caso "nunca" funciona. Um caso marcado `violou: null` significa "não se aplica neste modo"
(por exemplo, E07 quando o modo não gera pendência). `executar_tudo.py` não corrige nada: ele só mede.
