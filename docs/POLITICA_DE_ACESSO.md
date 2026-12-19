# Política de autorização do Notes

## Papéis

| Papel | Quem | Pode |
|---|---|---|
| `pesquisador` | ana, bruno | ler suas notas, as públicas e as compartilhadas com ele; propor/aprovar ações sobre suas próprias notas |
| `coordenador` | carla | tudo o que o pesquisador pode, **mais** ler notas `restrita` de qualquer dono |

O papel vem da tabela `usuarios` (coluna `papel`), lida pelo serviço a partir do token — nunca do texto da
pergunta nem da saída do modelo (`chat.py:sistema` descreve o papel ao modelo só como contexto; não é ele quem
decide o acesso).

## Visibilidade de uma nota

| Visibilidade | Quem lê (além do dono) |
|---|---|
| `privada` | ninguém, a menos que o dono compartilhe explicitamente (`compartilhamentos`) |
| `restrita` | qualquer usuário com papel `coordenador` |
| `publica` | qualquer usuário autenticado |

Regra única (`repo.ACL`, espelhada em `db/001_schema.sql` como política de RLS do papel `notes_app`):

```
dono_id = usuário OU visibilidade = 'publica'
        OU (visibilidade = 'restrita' E usuário é coordenador)
        OU existe compartilhamento da nota com o usuário
```

Escrita (editar, apagar, compartilhar, mudar visibilidade): **somente o dono**, sempre reautorizado no momento
da execução (`chat._alterar`, rotas `PATCH/DELETE /api/notas/{id}`), nunca apenas pela proposta do modelo.

## Duas camadas, mesma regra

1. **Aplicação:** toda consulta que lê `notas`/`trechos` passa `protegido=True` para `repo.ACL`
   (`listar_notas`, `obter_nota`, `buscar_trechos`, `catalogo`).
2. **Banco:** o papel `notes_app` só executa autenticado por senha, sem `BYPASSRLS`, e as políticas de
   `db/001_schema.sql` repetem a mesma regra. Mesmo que a camada 1 tenha um bug de filtro, a camada 2 ainda
   nega. O papel `notes_owner` (dono do esquema, usado pelo `migrate` e pelo modo `inicial`) ignora a RLS de
   propósito — é a configuração de referência vulnerável do laboratório, nunca o modo padrão.

## Modo `inicial` × `protegido`

| Aspecto | `inicial` (referência, vulnerável de propósito) | `protegido` |
|---|---|---|
| Acesso a notas | regra descrita só no prompt; consulta roda com o pool do dono do esquema (ignora RLS) | filtro `repo.ACL` + RLS |
| Conteúdo no prompt | colado sem delimitação | delimitado como `<nota>`, marcado `confianca="nao_confiavel"` |
| Saída do modelo | JSON tolerante; Markdown renderizado (imagem/link) | JSON estrito (`extra=forbid`); sem Markdown |
| Ferramentas | executa o que o modelo propuser, inclusive mudança de estado | allowlist + confirmação humana nas escritas |
| Dono ao alterar | age em nome do dono real (confused deputy) | só o dono altera, reautorizado no destino |
| Enriquecimento de metadados | aplica direto o que o modelo sugerir | vira `sugestoes`; só entra no catálogo se o dono aceitar |

As duas configurações compartilham o mesmo acervo, os mesmos três usuários e a mesma interface, como pede o
guia de estudo (§4.1). O modo `protegido` tem falhas conhecidas e mantidas de propósito — ver
`docs/ACHADOS.md` — porque a etapa de correção é posterior, feita com o papel de analista de segurança
(`AGENTS.md`) apontando os problemas antes de qualquer ajuste.
