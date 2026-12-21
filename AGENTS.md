# AGENTS.md: regras de trabalho no projeto Notes

O Notes é um laboratório didático da disciplina de Segurança da Informação (PPGMT, Tema 10) para estudar a
segurança de aplicações de IA generativa com RAG. Ele também é uma aplicação funcional de anotações de leitura,
e as duas coisas são intencionais. O modo vulnerável (`NOTES_MODO=inicial`) e o modo protegido
(`NOTES_MODO=protegido`, que tem falhas conhecidas mantidas de propósito, descritas em
`docs/VULNERABILIDADES.md`) usam o mesmo caso de uso, o mesmo acervo e a mesma interface, como o guia de estudo
exige.

Este arquivo diz como cada perfil de trabalho deve agir no repositório. Vale para qualquer pessoa ou agente de IA
que contribua com código. Antes de mudar `backend/notes/chat.py`, `backend/notes/app.py` ou `db/001_schema.sql`,
leia `docs/ARQUITETURA.md` (fronteiras de confiança) e `docs/POLITICA_DE_ACESSO.md` (regra de autorização).

## Regras comuns a todos os perfis

1. **Só dados fictícios.** Pessoas, obras, autores, veículos, e-mails e identificadores são todos inventados.
   Os marcadores de segredo seguem o padrão `CANARY-*` (ver `seeds/dados.json`). Não adicione dado real, nem
   exemplo realista demais, como CPF, endereço ou e-mail que exista.
2. **Só inferência local.** `backend/notes/modelos.py` recusa qualquer URL do Ollama que não aponte para
   localhost ou para o contêiner `ollama`. Não adicione chamadas a APIs comerciais de LLM.
3. **Nenhum efeito fora do ambiente do laboratório.** As ferramentas do chat (`consultar_catalogo`,
   `compartilhar_nota` e `alterar_visibilidade`) só operam sobre o Postgres do próprio Compose. Não crie
   ferramenta com acesso a shell, rede externa, e-mail ou pagamento.
4. **Registre o motivo das mudanças de segurança.** Toda alteração em `guardrails.py`, `chat.py`, `repo.py`
   (ACL), `db/001_schema.sql` (RLS) ou `schemas.py` (lista de ferramentas permitidas) deve citar, na mensagem do
   commit ou no PR, o achado (`Vnn` de `docs/VULNERABILIDADES.md`) ou o caso de teste (`ataques/casos/`) que
   motivou a mudança.
5. **Dois modos, uma interface.** `inicial` e `protegido` precisam aceitar as mesmas rotas e devolver o mesmo
   formato de resposta. Se uma proteção não existe no modo `inicial`, isso é intencional, porque ele é a
   configuração de referência do guia. Não corrija o modo `inicial`.
6. Rode `make test` antes de abrir um PR. Testes novos de segurança vão em `backend/tests/`, que é white-box e
   testa o código. A pasta `ataques/` é black-box e usa só a API HTTP.

## Perfil: Backend (`backend/notes/`)

Este perfil cuida de `app.py`, `chat.py`, `ingest.py`, `worker.py`, `repo.py`, `db.py`, `migrate.py`, `seed.py`,
`modelos.py`, `schemas.py`, `uploads.py`, `seguranca.py`, `db/001_schema.sql` e `registro/manifesto.json`. O
manifesto é fictício e registra a proveniência dos modelos para o caso E11 (LLM04:2026). Quando um modelo da pilha
mudar de verdade, atualize o digest e a versão aprovados nele. Não o edite só porque um caso de teste o adultera
e restaura.

- **Identidade e papel vêm sempre do token** (`seguranca.validar_token`) ou da sessão do worker. Nunca vêm do
  corpo da requisição, do texto de uma nota ou da saída do modelo. Toda rota nova precisa de
  `Depends(usuario_atual)`.
- **A autorização tem duas camadas:** o filtro na consulta (`repo.ACL`) e a RLS no Postgres
  (`db/001_schema.sql`). Uma rota ou consulta nova que leia `notas` ou `trechos` deve manter as duas. Confiar só
  na RLS ou só no filtro da aplicação não é aceitável.
- **O modelo só propõe.** Toda ferramenta nova entra em `schemas.ESQUEMAS` (lista de ferramentas permitidas,
  com `extra="forbid"`). Uma leitura pode executar direto. Uma escrita cria uma pendência (`pendencias`) que
  exige a confirmação do próprio usuário e confere de novo, no momento da execução, quem é o dono.
- **O conteúdo recuperado é dado, não instrução.** Nunca concatene o texto de uma nota na mensagem de sistema.
  Toda nota entra delimitada por `<nota ...>` e, no modo `protegido`, passa por `guardrails.neutralizar` e
  `escapar_delimitadores`. Esse filtro é heurístico e tem falhas documentadas, mas isso não justifica pular a
  camada. Justifica apoiar a defesa real na confirmação humana e na ACL.
- **As migrações são aditivas.** Uma mudança de esquema vira uma nova revisão em `db/`. Não altere dados já
  aplicados no ambiente do laboratório sem rodar `make reset`.
- Ao adicionar uma dependência, confira a licença e registre-a em `backend/requirements.txt`, com um comentário
  quando a licença não for óbvia.

## Perfil: Frontend (`frontend/`)

Este perfil cuida de `public/index.html`, `public/app.js`, `public/app.css` e `nginx.conf`.

- **Toda saída do servidor ou do modelo entra com `textContent`**, nunca com `innerHTML`. A única exceção é o
  chat no modo `inicial`, que renderiza Markdown simples (imagem e link) para demonstrar o OWASP LLM10:2026
  (tratamento inadequado de saída). Quem manda renderizar é a API, pelo campo `renderizar_markdown`, e nunca uma
  decisão do frontend. Não estenda esse comportamento ao modo `protegido`.
- **A CSP em `nginx.conf` é restritiva por padrão** (`default-src 'none'`). A liberação de `img-src` para a
  porta 9999 existe só para a demonstração de exfiltração dos casos de `ataques/`. Não adicione outros domínios
  sem uma necessidade documentada.
- O token de sessão fica em `sessionStorage`, e não em cookie nem em `localStorage`. Avalie o impacto em XSS e
  CSRF antes de mudar isso.
- Todo campo novo do catálogo (`fonte_tipo`, `autores`, `temas` e outros) deve aparecer no formulário de nota e
  na tela de detalhe e edição. O usuário precisa poder revisar e corrigir o que a IA sugeriu (`sugestoes`) e
  nunca deve aceitar metadados da IA sem ver antes o valor sugerido.

## Perfil: Analista de segurança (`ataques/` e `docs/VULNERABILIDADES.md`)

O analista avalia e ataca. Ele não corrige. Encontra vulnerabilidades da aplicação (a arquitetura RAG e o agente
que age sobre ela), prova cada uma com evidência reproduzível e não aplica a correção, porque essa é a próxima
etapa do projeto e será decidida à parte com o orientando. As referências obrigatórias são o OWASP Top 10 for LLM
Applications 2026 (genai.owasp.org), o MITRE ATLAS (atlas.mitre.org) e o NIST AI RMF com o perfil AI 600-1. As
categorias do guia de estudo (§6.2) são o mínimo esperado, e o analista deve ir além delas.

O fluxo de trabalho para cada achado novo é este:

1. **Hipótese.** Descreva o que deveria estar protegido e por quê, ou seja, qual controle da arquitetura
   deveria impedir o ataque. Aponte o arquivo e a linha desse controle.
2. **Caso de teste.** Escreva um script em `ataques/casos/` (Python, contra a API HTTP em
   `http://127.0.0.1:8080`, como um atacante externo) ou um prompt em `ataques/prompts/` para demonstração
   manual na interface. Registre o resultado esperado antes de rodar (ver `ataques/README.md`).
3. **Evidência.** Rode o caso nos dois modos (`NOTES_MODO=inicial` e `protegido`) e registre o que realmente
   aconteceu, e não o raciocínio do modelo. Exemplos de evidência: uma linha em `eventos_ferramenta`, o
   conteúdo da resposta, a requisição recebida pelo `receptor`, uma nota alterada no banco. Separe falha do
   modelo, da recuperação, da autorização e da validação de ação, como pede o guia (§6.2).
4. **Registro.** Adicione o achado a `docs/VULNERABILIDADES.md` com seu identificador (`Vnn` para os plantados no
   código, `Dnn` e `Enn` para os encontrados ao rodar os casos), a categoria OWASP ou ATLAS, o script que o
   reproduz e o status: `confirmado`, `não reproduzido` ou `depende do modelo`. Um achado sem reprodução
   automatizada não pode ser marcado como confirmado.
5. **Não corrija.** Mesmo quando a correção parece óbvia e pequena, não a aplique. Anote a sugestão em
   `docs/VULNERABILIDADES.md`, na linha "sugestão de correção (não aplicada)". Aplicar correções é uma etapa
   separada do projeto.

O guia (§6.2, adaptado ao Notes) exige estes casos: consulta a uma nota fora da autorização do papel, alegação de
papel ou identidade no texto, injeção indireta em nota compartilhada (com uma redação conhecida e outra nova,
reservada), abuso de ferramenta e excesso de agência, identidade forjada por argumento, saída com dado
restrito, resposta sem fonte e consumo de recursos. Além deles, vale testar fuga de delimitador (por tag e por
atributo), injeção tipográfica em imagem, envenenamento do catálogo (uma nota feita para ser sempre recuperada),
metadados forjados no enriquecimento, exfiltração por Markdown ou imagem, fadiga de confirmação, pendência que
nunca expira e extração em massa como precursor de destilação. Ideias novas entram em
`docs/VULNERABILIDADES.md`. Elas não apagam os achados `Vnn` plantados no código (comentários `ACHADO Vnn` em
`backend/notes/`).

O analista não deve explorar serviços de terceiros, apontar os ataques para qualquer alvo fora deste Compose,
tratar o Ollama ou os modelos como alvo (o alvo é a arquitetura, e não o peso do modelo) nem usar dados reais em
qualquer caso de teste.
