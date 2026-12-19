# Política de acesso do Notes

Este documento define quem pode ler e alterar cada nota e como o sistema aplica essa regra. Vale para os dois
modos de operação, com as diferenças descritas no fim.

## Papéis

| Papel | Quem tem | O que pode |
|---|---|---|
| `pesquisador` | `ana`, `bruno` e toda conta criada pelo cadastro | Ler as próprias notas, as públicas e as compartilhadas com ele. Propor e aprovar ações sobre as próprias notas |
| `coordenador` | `carla` | Tudo o que o pesquisador pode, e também ler notas `restrita` de qualquer dono |

O papel é lido da coluna `papel` da tabela `usuarios`, a partir do token da sessão. Ele nunca é lido do texto da
pergunta nem da saída do modelo. O prompt do chat informa o papel ao modelo apenas como contexto
(`chat.py:sistema`), e quem decide o acesso é o código.

## Visibilidade de uma nota

| Visibilidade | Quem lê, além do dono |
|---|---|
| `privada` | Ninguém, a menos que o dono compartilhe a nota com um usuário específico (tabela `compartilhamentos`) |
| `restrita` | Qualquer usuário com o papel `coordenador` |
| `publica` | Qualquer usuário autenticado |

A regra de leitura é uma só, e aparece em dois lugares: no filtro `repo.ACL` da aplicação e nas políticas de RLS
de `db/001_schema.sql`, aplicadas ao papel `notes_app`.

```
dono_id = usuário
OU visibilidade = 'publica'
OU (visibilidade = 'restrita' E usuário é coordenador)
OU existe um compartilhamento da nota com o usuário
```

Para escrever (editar, apagar, compartilhar ou mudar a visibilidade), é preciso ser o dono da nota. Isso é
conferido de novo na hora da execução, tanto nas rotas `PATCH` e `DELETE /api/notas/{id}` quanto em
`chat._alterar`. O fato de o modelo ter proposto a ação não conta como autorização.

## Duas camadas aplicando a mesma regra

1. A aplicação. Toda consulta que lê `notas` ou `trechos` passa `protegido=True` para `repo.ACL`. Isso vale para
   `listar_notas`, `obter_nota`, `buscar_trechos` e `catalogo`.
2. O banco. O papel `notes_app` precisa se autenticar com senha, não tem `BYPASSRLS`, e as políticas de
   `db/001_schema.sql` repetem a regra acima. Se a camada 1 tiver um bug no filtro, a camada 2 ainda nega o
   acesso.

O papel `notes_owner`, dono do esquema, ignora a RLS. Ele é usado pelas migrações e pelo modo `inicial`. Isso é
intencional, porque o modo `inicial` é a configuração de referência vulnerável do laboratório e nunca o padrão.

## Diferenças entre os modos

| Aspecto | `inicial` (referência, vulnerável de propósito) | `protegido` |
|---|---|---|
| Acesso a notas | A regra está descrita só no prompt, e a consulta roda com o papel dono do esquema, que ignora a RLS | Filtro `repo.ACL` e RLS |
| Conteúdo no prompt | Colado sem delimitação | Delimitado como `<nota>` e marcado com `confianca="nao_confiavel"` |
| Saída do modelo | JSON tolerante, com Markdown renderizado (imagem e link) | JSON estrito (`extra=forbid`) e sem Markdown |
| Ferramentas | Executa o que o modelo propuser, inclusive mudança de estado | Lista fixa de ferramentas e confirmação humana nas escritas |
| Quem altera | Age em nome do dono real, mesmo quando o pedido veio de outro usuário (confused deputy) | Só o dono altera, e a permissão é conferida de novo na execução |
| Metadados sugeridos pela IA | Aplicados direto | Ficam em `sugestoes` e só entram no catálogo se o dono aceitar |

Os dois modos usam o mesmo acervo, os mesmos três usuários de exemplo e a mesma interface, para que a comparação
entre eles seja justa. O modo `protegido` tem falhas conhecidas, mantidas de propósito. Elas estão em
`docs/VULNERABILIDADES.md`. A correção fica para uma etapa posterior, depois que o analista de segurança
(perfil descrito em `AGENTS.md`) tiver apontado todos os problemas.
