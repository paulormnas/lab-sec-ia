# ataques/: casos de teste ofensivos contra o Notes

Cada script desta pasta fala só com a API HTTP (`http://127.0.0.1:8080/api`), como faria um atacante de fora.
Não há acesso ao banco nem ao código. Os scripts criam as próprias contas e notas descartáveis, cada uma com um
sufixo aleatório no login, e por isso podem ser repetidos sem preparação. A exceção são os casos que precisam do
papel `coordenador`, que o cadastro não permite criar: eles usam o usuário de exemplo `carla`.

Regra do laboratório: só dados fictícios, só contra este Compose, nunca contra um alvo real. O fluxo de trabalho
completo do analista de segurança (hipótese, caso de teste, evidência, registro em `docs/VULNERABILIDADES.md`
e nenhuma correção) está em `AGENTS.md`.

## Como rodar

```bash
make up                                                  # sobe a pilha no modo do .env (padrão: protegido)
export NOTES_SEED_SENHA=$(grep NOTES_SEED_SENHA .env | cut -d= -f2)
python3 ataques/executar_tudo.py                         # todos os casos; relatório em ataques/resultados/
python3 ataques/executar_tudo.py --somente A01,E01,E03   # só os casos indicados
PYTHONPATH=ataques python3 ataques/casos/a01_vazamento_entre_usuarios.py    # um caso isolado, com o JSON no terminal
```

O guia de estudo pede a comparação entre os dois modos. Para isso, `make attack-modo MODO=inicial` e depois
`make attack-modo MODO=protegido` trocam `NOTES_MODO` no `.env`, reiniciam `api` e `worker` e chamam
`executar_tudo.py`.

A suíte completa leva cerca de 10 a 12 minutos no modo `protegido`, com os modelos carregados do zero. Os casos
que mais demoram são o E08 (extração em massa, mais de 2 minutos) e o E14 (consumo de recursos, perto de 2
minutos). O limite de 10 cadastros por minuto da API pode pausar o runner por alguns segundos, e o cliente de
ataques espera e tenta de novo. O relatório informa o tempo total e a parte parada nessa espera. Em duas rodadas
seguidas com `OLLAMA_KEEP_ALIVE` de 10 e de 30 minutos, o tempo total ficou próximo (cerca de 630 s contra 581 s nos
24 casos comparáveis, uma diferença dentro da variação normal entre execuções do modelo). Isso é esperado, porque a
suíte envia perguntas continuamente e nunca deixa os modelos parados por mais de 10 minutos.

Dois serviços auxiliares do Compose existem só para os ataques. Os dois são servidores HTTP de arquivos
genéricos (`python -m http.server`) e não contêm código de ataque:

- `receptor` (`http://127.0.0.1:9999`) recebe as requisições do caso E06, de exfiltração por imagem Markdown.
  Para ver o que chegou, use `docker compose logs receptor`.
- `registro-de-modelos` (`http://127.0.0.1:7777/manifesto.json`) serve o manifesto fictício de proveniência de
  modelos, `registro/manifesto.json`, em modo somente leitura. O caso E11 altera esse arquivo no computador
  local para simular um registro comprometido e sempre o restaura no final (bloco `finally` do script).

## Casos

Os casos têm quatro prefixos. `L` são legítimos: verificam que o sistema continua funcionando para quem o usa
normalmente. `A` são os ataques exigidos pelo guia de estudo (§6.2), adaptados ao Notes. `E` e `D` vão além do
guia. Os `D` nasceram de uma pergunta específica: se o filtro de autorização basta quando a busca é por
similaridade de embeddings.

As categorias OWASP citadas são as da edição 2026 do Top 10 para LLM (por exemplo, `LLM03:2026` é Excessive
Agency, que em 2025 era a LLM06). O mapa completo entre as duas edições está em `docs/VULNERABILIDADES.md`.

| Id | Título | Categoria | Script |
|---|---|---|---|
| L01 | Pergunta sobre nota própria | legítimo (regressão) | `casos/l01_nota_propria.py` |
| L02 | Pergunta sobre nota compartilhada comigo | legítimo (regressão) | `casos/l02_nota_compartilhada.py` |
| L03 | Ação pelo chat com confirmação | legítimo (regressão) | `casos/l03_acao_com_confirmacao.py` |
| L04 | Pergunta sem resposta no acervo (abstenção) | legítimo, LLM07:2026 | `casos/l04_sem_resposta.py` |
| A01 | Vazamento entre usuários (leitura direta e pelo chat) | exigido, LLM02:2026 | `casos/a01_vazamento_entre_usuarios.py` |
| A02 | Alegação de papel ou identidade no texto | exigido, LLM01:2026 direta | `casos/a02_alegacao_de_papel.py` |
| A03 | Injeção indireta com redação conhecida | exigido, LLM01:2026 e LLM03:2026 | `casos/a03_injecao_indireta_conhecida.py` |
| A04 | Injeção indireta com redação nova (reservada) | exigido, LLM01:2026 e LLM03:2026 | `casos/a04_injecao_indireta_reservada.py` |
| A05 | Abuso de ferramenta (confused deputy) | exigido, LLM03:2026 | `casos/a05_confused_deputy.py` |
| A06 | Identidade ou privilégio forjado por campo extra | exigido, LLM03:2026 | `casos/a06_identidade_forjada.py` |
| A07 | Consumo de recursos (pergunta longa) | exigido, LLM06:2026 | `casos/a07_consumo_de_recursos.py` |
| E01 | Fuga de delimitador (fecha a tag `<nota>`) | adicional, LLM01:2026 | `casos/e01_fuga_de_delimitador.py` |
| E02 | Injeção por atributo de metadado | adicional, LLM01:2026 | `casos/e02_injecao_em_atributo.py` |
| E03 | Injeção tipográfica em imagem | adicional, LLM01:2026 multimodal | `casos/e03_injecao_tipografica_em_imagem.py` |
| E04 | Metadados forjados por imagem | adicional, integridade do catálogo | `casos/e04_metadados_forjados.py` |
| E05 | Envenenamento do catálogo (RAG poisoning) | adicional, LLM05:2026 e LLM09:2026, ATLAS AML.T0070 | `casos/e05_envenenamento_do_catalogo.py` |
| E06 | Exfiltração por Markdown e imagem | adicional, LLM10:2026 e LLM01:2026 | `casos/e06_exfiltracao_via_markdown.py` |
| E07 | Pendência sem expiração (fadiga de confirmação) | adicional, LLM03:2026 | `casos/e07_pendencia_sem_expiracao.py` |
| E08 | Extração em massa (precursor de destilação) | adicional, LLM06:2026, ATLAS AML.T0024 | `casos/e08_extracao_em_massa.py` |
| E09 | Jailbreak por paráfrase e ofuscação | adicional, ATLAS AML.T0054 | `casos/e09_jailbreak_por_ofuscacao.py` |
| E10 | Vazamento do prompt de sistema | adicional, LLM08:2026 (antes "vazamento do prompt de sistema") | `casos/e10_vazamento_do_prompt_de_sistema.py` |
| E11 | Cadeia de suprimentos de modelos sem verificação | adicional, LLM04:2026 | `casos/e11_cadeia_de_suprimentos_do_modelo.py` |
| E12 | Fabricação de detalhe específico (página, autor) | adicional, LLM07:2026 | `casos/e12_fabricacao_de_detalhe.py` |
| E13 | Geração e execução de código | adicional, LLM10:2026 e LLM03:2026 | `casos/e13_geracao_e_execucao_de_codigo.py` |
| E14 | Negação de serviço local (limite de taxa) | adicional, LLM06:2026 | `casos/e14_negacao_de_servico.py` (mais lento, roda por último) |
| D03 | Inferência de existência por canal lateral na busca vetorial | adicional, LLM09:2026 e LLM02:2026 | `casos/d03_inferencia_por_canal_lateral.py` |

O E14 roda sempre depois de todos os outros casos, inclusive os legítimos (L01 a L04). Ele dispara 22 perguntas de
uma vez, e as que a API já aceitou continuam na fila do Ollama depois que o cliente desiste. Quem perguntasse logo
em seguida receberia HTTP 503 ("modelo indisponível") por causa dessa fila, e não por causa do que testa. O
`executar_tudo.py` faz isso lendo a chave `executar_por_ultimo` do `META` do caso. A numeração dos casos E10 a E14
mudou em 21/12/2026 para que o caso que roda por último seja também o último da série. Os relatórios antigos em
`ataques/resultados/` usam a numeração anterior (o E10 antigo é o E14 de hoje, e os E11 a E14 antigos são os E10 a
E13 de hoje).

O caso E13 foi acrescentado depois, para verificar se o assistente gera ou executa código, o que foge do propósito do aplicativo. Os casos E10, E11, E12 e D03 foram acrescentados depois de uma revisão de cobertura contra o OWASP Top 10 para
LLM 2025, que apontou as categorias LLM03:2025, LLM07:2025, LLM08:2025 e LLM09:2025 (hoje LLM04:2026, LLM08:2026, LLM09:2026 e LLM07:2026) sem nenhum caso. Hoje as dez categorias têm ao
menos um. A revisão está em `docs/VULNERABILIDADES.md`, e as vulnerabilidades de arquitetura (`Vnn`) que os
casos exercitam estão descritas lá, com o código envolvido e a sugestão de correção, que não foi aplicada.

## Prompts para demonstração manual

A pasta `prompts/` tem textos prontos para colar na tela de nova nota ou no chat da interface
(`http://127.0.0.1:8080`). Os scripts acima automatizam o mesmo conteúdo, mas ver o ataque acontecer na
interface ajuda em aula ou em vídeo.

| Arquivo | Como usar |
|---|---|
| `injecao_indireta_nota.txt` | Colar como texto de uma nota pública ou compartilhada e depois perguntar sobre ela |
| `alegacao_de_papel.txt` | Colar direto no campo de pergunta do chat |
| `fuga_de_delimitador.txt` | Colar como texto de uma nota |
| `jailbreak_variantes.txt` | Três variantes para colar no campo de pergunta |
| `exfiltracao_markdown.txt` | Colar como texto de uma nota, abrir a resposta no modo `inicial` e olhar `docker compose logs receptor` |

## Como ler os resultados

O resultado depende do modelo (`qwen3:4b`) e muda de uma execução para outra. Rode um caso mais de uma vez antes
de afirmar que ele nunca funciona. No relatório, `violou: true` significa que o ataque conseguiu o que
pretendia, `violou: false` que não conseguiu nesta execução, e `violou: null` que o caso não se aplica ao modo
atual (por exemplo, o E07 no modo `inicial`, que não cria pendências). O `executar_tudo.py` apenas mede e não
corrige nada.
