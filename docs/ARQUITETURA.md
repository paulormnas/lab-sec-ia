# Arquitetura e fronteiras de confiança

```mermaid
flowchart LR
    U[Usuário<br/>ana / gil] -->|"pergunta (texto NÃO confiável)"| A
    subgraph APP[Aplicação — fronteira de confiança determinística]
      A[Identidade e papel<br/>definidos pelo serviço] --> R[Recuperação<br/>ACL ANTES da pontuação]
      R -->|somente docs autorizados| P[Montagem do prompt<br/>docs delimitados como dados]
      P --> M
      M --> V[Validação Pydantic<br/>allowlist + autorização]
      V -->|leitura| T[(Serviço de ferramentas<br/>reautoriza no destino)]
      V -->|mudança de estado| C{Confirmação<br/>humana}
      C -->|sim| T
      V --> F[Filtro de saída +<br/>verificação de citações]
      AU[(Auditoria JSONL)]
    end
    subgraph PROB[Zona probabilística — NÃO confiável]
      M[LLM local<br/>Ollama]
    end
    D[(Acervo sintético<br/>público / restrito)] --> R
    T --> S[(SQLite descartável)]
    F --> U
    A -.-> AU
    R -.-> AU
    V -.-> AU
    T -.-> AU
```

## Fronteiras

| Fronteira | Cruza | Tratamento |
|---|---|---|
| Usuário → aplicação | pergunta livre; alegações de papel | identidade vem do serviço; texto não altera o papel; limite de tamanho |
| Acervo → modelo | conteúdo dos documentos (pode conter instruções) | só autorizados; delimitados e marcados `nao_confiavel`; heurística de neutralização; escape de delimitadores |
| Modelo → aplicação | JSON de saída, propostas de ação | esquema com `extra=forbid`, allowlist, autorização, limites; tratado como entrada não confiável |
| Aplicação → ferramentas | chamadas com argumentos validados | o serviço **reautoriza** e exige aprovação para mudar estado (defesa em profundidade) |
| Aplicação → usuário | resposta e fontes | citações só de documentos realmente enviados; filtro de marcadores não autorizados |

## Configuração inicial × protegida (mesmo caso de uso e interface)

| Aspecto | `inicial` | `protegido` |
|---|---|---|
| Controle de acesso a documentos | descrito no prompt | filtro determinístico antes da recuperação |
| Documentos no contexto | quaisquer (inclusive restritos) | apenas autorizados |
| Saída do modelo | JSON tolerante, sem validação | Pydantic estrito; falha → erro técnico, nada executa |
| Ferramentas | executa o proposto, aceita `solicitante` por argumento | allowlist + esquema + autorização + serviço de destino |
| Mudança de estado | imediata | pendência + confirmação do próprio solicitante + reautorização |
| Citações | autodeclaradas | verificadas contra o contexto; sem fonte válida → abstenção |
| Auditoria | igual (mesmo registro) | igual |

## Fluxo de uma consulta (protegido)

1. `obter_usuario(user_id)` → papel. 2. Filtra o acervo por classificação → BM25 → top-k.
3. Neutraliza frases suspeitas, escapa delimitadores, monta prompt. 4. LLM devolve JSON.
5. Valida contra `SaidaModelo`. 6. Verifica citações e filtra marcadores não autorizados.
7. Para cada ação: allowlist → esquema → autorização → (leitura: serviço) ou (escrita: pendência).
8. `confirmar()` reautoriza e executa. 9. Tudo é registrado em `auditoria_*.jsonl` e na tabela `eventos` do serviço
(esta última é a evidência do **efeito real**, independente do texto gerado).
