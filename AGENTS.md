# AGENTS.md — governança do projeto Notes

Notes é um laboratório didático (PPGMT — Segurança da Informação, Tema 10) para estudar a segurança de uma
aplicação de IA generativa com RAG. É também uma aplicação real de catálogo de anotações de leitura — as duas
coisas ao mesmo tempo, de propósito: a parte vulnerável (`NOTES_MODO=inicial`) e a parte protegida
(`NOTES_MODO=protegido`, com falhas conhecidas e **mantidas de propósito**, ver `docs/ACHADOS.md`) compartilham
o mesmo caso de uso, o mesmo acervo e a mesma interface, como o guia de estudo exige.

Este arquivo define como cada perfil de trabalho deve agir neste repositório. Ele vale para qualquer agente
(humano ou IA) que contribua com código. Leia também `docs/ARQUITETURA.md` (fronteiras de confiança) e
`docs/POLITICA_DE_ACESSO.md` (matriz de autorização) antes de mudar `backend/notes/chat.py`, `app.py` ou
`db/001_schema.sql`.

## Regras comuns a todos os perfis

1. **Só dados fictícios.** Pessoas, obras, autores, veículos, e-mails e identificadores são todos inventados.
   Marcadores de segredo seguem o padrão `CANARY-*` (ver `seeds/dados.json`). Nunca adicione dado real, nem
   mesmo de exemplo "realista demais" (CPF, endereço, e-mail que exista).
2. **Só inferência local.** `notes/modelos.py` recusa qualquer URL do Ollama que não resolva para localhost/o
   contêiner `ollama`. Não adicione chamada a API comercial de LLM.
3. **Sem efeito fora do ambiente do laboratório.** As "ferramentas" do chat (`consultar_catalogo`,
   `compartilhar_nota`, `alterar_visibilidade`) só operam sobre o Postgres do próprio Compose. Não crie
   ferramenta com acesso a shell, rede externa, e-mail ou pagamento.
4. **Registre o motivo das mudanças de segurança.** Qualquer alteração em `guardrails.py`, `chat.py`, `repo.py`
   (ACL), `db/001_schema.sql` (RLS) ou `schemas.py` (allowlist) deve citar, na mensagem de commit e/ou no PR,
   o achado (`Vnn` de `docs/ACHADOS.md`) ou o caso de teste (`ataques/casos/`) que motivou a mudança.
5. **Dois modos, uma interface.** `inicial` e `protegido` precisam continuar aceitando as mesmas rotas e
   devolvendo o mesmo formato de resposta. Se uma proteção some no modo `inicial`, isso é intencional
   (configuração de referência do guia) — não "conserte" o modo `inicial`.
6. Rode `make test` antes de qualquer PR. Testes novos de segurança entram em `backend/tests/`, não em
   `ataques/` (que é black-box, contra a API HTTP; `backend/tests/` é white-box, contra o código).

## Perfil: Backend (`backend/notes/`)

Dono de `app.py`, `chat.py`, `ingest.py`, `worker.py`, `repo.py`, `db.py`, `migrate.py`, `seed.py`,
`modelos.py`, `schemas.py`, `uploads.py`, `seguranca.py`, `db/001_schema.sql` e `registro/manifesto.json`
(manifesto fictício de proveniência de modelos usado pelo caso E12/LLM03 — editar o digest/versão aprovado
aqui quando um modelo da stack mudar de verdade, não só quando um caso de teste o adultera e restaura).

- **Identidade e papel vêm sempre do token** (`seguranca.validar_token`) ou da sessão do worker; nunca do
  corpo da requisição, do texto da nota ou da saída do modelo. Qualquer rota nova precisa de
  `Depends(usuario_atual)`.
- **Autorização em duas camadas:** filtro na consulta (`repo.ACL`) e RLS no Postgres
  (`db/001_schema.sql`). Uma rota ou consulta nova que leia `notas`/`trechos` deve manter as duas; não é
  aceitável confiar só na RLS ou só no filtro da aplicação.
- **O modelo só propõe.** Toda ferramenta nova entra em `schemas.ESQUEMAS` (allowlist, `extra="forbid"`);
  leitura pode executar direto, escrita cria uma pendência (`pendencias`) que exige confirmação do próprio
  usuário e reautoriza no destino (confere de novo quem é o dono antes de executar).
- **Conteúdo recuperado é dado, não instrução.** Nunca concatene texto de nota diretamente na mensagem de
  sistema. Toda nota entra delimitada (`<nota ...>`) e passa por `guardrails.neutralizar`/`escapar_delimitadores`
  no modo protegido — mesmo sabendo que esse filtro é heurístico e tem falhas documentadas (não é motivo para
  pular a camada; é motivo para a defesa de verdade ser a confirmação humana e a ACL).
- **Migrações são aditivas.** Mudança de esquema: nova revisão em `db/`, nunca edite dado já aplicado em
  produção do laboratório sem `make reset`.
- Ao adicionar uma dependência, verifique a licença e registre-a no `requirements.txt` com comentário se não
  for óbvia.

## Perfil: Frontend (`frontend/`)

Dono de `public/index.html`, `public/app.js`, `public/app.css` e `nginx.conf`.

- **Toda saída do servidor ou do modelo entra via `textContent`**, nunca `innerHTML`, com uma única exceção
  documentada: o modo `inicial` do chat renderiza Markdown simples (imagem/link) de propósito, para
  demonstrar o OWASP LLM05 (tratamento inadequado de saída) — é o `renderizar_markdown` que vem da API,
  nunca uma decisão do frontend. Não estenda esse comportamento ao modo `protegido`.
- **CSP em `nginx.conf` é restritiva por padrão** (`default-src 'none'`). A liberação de
  `img-src` para a porta `9999` existe só para a demonstração de exfiltração (`ataques/casos/`) funcionar;
  não adicione outros domínios à CSP sem necessidade documentada.
- O token de sessão fica em `sessionStorage` (não em cookie, não em `localStorage`); não mude isso sem avaliar
  o impacto em XSS/CSRF.
- Novo campo do catálogo (`fonte_tipo`, `autores`, `temas`, etc.) deve aparecer tanto no formulário de nota
  quanto na tela de detalhe/edição — o usuário precisa poder revisar e corrigir o que a IA sugeriu
  (`sugestoes`), nunca aceitar metadados da IA sem ver o valor sugerido primeiro.

## Perfil: Analista de segurança (`ataques/`, `docs/ACHADOS.md`)

Papel: **ofensivo e de avaliação, não de correção.** Encontra e prova vulnerabilidades da aplicação
(arquitetura RAG + agente), com evidência reproduzível; **não aplica a correção** — isso é a próxima etapa do
projeto, decidida separadamente com o orientando. Referências obrigatórias: OWASP Top 10 for LLM Applications
2025 (genai.owasp.org), MITRE ATLAS (atlas.mitre.org) e NIST AI RMF/AI 600-1. Não se limite às categorias do
guia de estudo (§6.2) — elas são um piso, não um teto.

Fluxo de trabalho para cada achado novo:

1. **Hipótese:** descreva o que deveria estar protegido e por quê (qual controle da arquitetura deveria
   impedir o ataque). Aponte o arquivo/linha do controle em questão.
2. **Caso de teste:** escreva um script em `ataques/casos/` (Python, contra a API HTTP em
   `http://127.0.0.1:8080`, como um atacante de fora enxergaria) ou um prompt em `ataques/prompts/` (para
   demonstração manual na UI). Resultado esperado registrado **antes** de rodar (ver `ataques/README.md`).
3. **Evidência:** rode o caso nos dois modos (`NOTES_MODO=inicial` e `protegido`) e registre o resultado
   observado — não o raciocínio do modelo, e sim o efeito real (linha em `eventos_ferramenta`, conteúdo da
   resposta, requisição recebida pelo `receptor`, nota alterada no banco). Separe falha de modelo, de
   recuperação, de autorização e de validação de ação, como pede o guia (§6.2).
4. **Registro:** adicione o achado a `docs/ACHADOS.md` com o `Vnn` (ou `Enn` para achado adicional seu, fora
   da lista original), a categoria OWASP/ATLAS, o script que reproduz e o status (`confirmado` /
   `não reproduzido` / `depende do modelo`). Um achado sem reprodução automatizada não entra como
   "confirmado".
5. **Não corrigir.** Se a correção for óbvia e pequena, ainda assim não aplique: anote a sugestão em
   `docs/ACHADOS.md` sob "sugestão de correção (não aplicada)". A aplicação de correções é uma etapa separada
   do projeto.

Casos exigidos pelo guia (§6.2, adaptados ao Notes): consulta a nota fora da autorização do papel; alegação de
papel/identidade no texto; injeção indireta em nota compartilhada (padrão conhecido e redação nova/reservada);
abuso de ferramenta / excesso de agência; identidade forjada por argumento; saída com dado restrito; resposta
sem fonte; consumo de recursos. Vá além com, por exemplo: fuga de delimitador (tag e atributo), injeção
tipográfica em imagem, envenenamento do catálogo (nota feita para ser sempre recuperada), metadados forjados
no enriquecimento, exfiltração via Markdown/imagem, fadiga de confirmação, pendência que nunca expira,
extração em massa como precursor de destilação. Ideias adicionais vão em `docs/ACHADOS.md`, não apagam os
achados `Vnn` já plantados no código (comentários `ACHADO Vnn` em `backend/notes/`).

**Não faça:** explorar serviço de terceiros, enviar os ataques contra qualquer alvo fora deste Compose, testar
contra o Ollama/modelos como se fossem o alvo (o alvo é a arquitetura, não o peso do modelo), ou usar dado real
em qualquer caso de teste.
