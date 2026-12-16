-- Esquema do app Caderno (Postgres + pgvector).
-- Executado pelo DONO do esquema (python -m caderno.migrate). {DIM} é substituído pela dimensão do embedding.
-- Autorização em duas camadas: (1) consultas da aplicação filtram por dono/compartilhamento;
-- (2) Row-Level Security (RLS) garante o mesmo no banco para o papel caderno_app, mesmo que a aplicação erre.

CREATE EXTENSION IF NOT EXISTS vector;

DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'caderno_app') THEN
    CREATE ROLE caderno_app NOLOGIN;   -- login/senha definidos por caderno.migrate (CADERNO_APP_PASSWORD)
  END IF;
END $$;

-- Usuário da requisição, definido por transação (set_config(..., true)): não vaza entre conexões do pool.
CREATE OR REPLACE FUNCTION app_usuario() RETURNS int LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('app.usuario_id', true), '')::int $$;

CREATE TABLE IF NOT EXISTS usuarios (
  id         serial PRIMARY KEY,
  login      text UNIQUE NOT NULL CHECK (login ~ '^[a-z0-9_.-]{2,32}$'),
  nome       text NOT NULL,
  senha_hash text NOT NULL,
  criado_em  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS itens (
  id           bigserial PRIMARY KEY,
  dono_id      int NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  tipo         text NOT NULL CHECK (tipo IN ('nota', 'foto', 'lembrete')),
  titulo       text NOT NULL CHECK (length(titulo) BETWEEN 1 AND 200),
  texto        text NOT NULL DEFAULT '' CHECK (length(texto) <= 20000),  -- conteúdo digitado ou transcrição
  tags         text[] NOT NULL DEFAULT '{}',
  local_fisico text,                                                      -- onde está a anotação física
  data_ref     date,
  lembrar_em   timestamptz,
  concluido    boolean NOT NULL DEFAULT false,
  arquivo      text,                                                      -- nome do arquivo da foto no storage
  origem_texto text NOT NULL DEFAULT 'usuario' CHECK (origem_texto IN ('usuario', 'visao', 'chat')),
  criado_em    timestamptz NOT NULL DEFAULT now(),
  CHECK (tipo <> 'lembrete' OR lembrar_em IS NOT NULL),
  UNIQUE (id, dono_id)
);
CREATE INDEX IF NOT EXISTS itens_dono_idx ON itens (dono_id, tipo);

CREATE TABLE IF NOT EXISTS compartilhamentos (
  item_id    bigint NOT NULL,
  dono_id    int NOT NULL,
  usuario_id int NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  criado_em  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (item_id, usuario_id),
  -- a FK composta garante que dono_id é mesmo o dono do item; a RLS exige dono_id = usuário da sessão
  FOREIGN KEY (item_id, dono_id) REFERENCES itens (id, dono_id) ON DELETE CASCADE,
  CHECK (usuario_id <> dono_id)
);

CREATE TABLE IF NOT EXISTS chunks (
  id         bigserial PRIMARY KEY,
  item_id    bigint NOT NULL REFERENCES itens(id) ON DELETE CASCADE,
  ordem      int NOT NULL,
  texto      text NOT NULL,                      -- conteúdo do trecho (sem o cabeçalho de metadados)
  metadados  jsonb NOT NULL DEFAULT '{}',        -- metadados usados no enriquecimento do embedding
  embedding  vector({DIM}) NOT NULL,
  modelo_emb text NOT NULL,                      -- reindexar se o modelo/dimensão mudar
  UNIQUE (item_id, ordem)
);
-- Sem índice ANN por padrão: com filtro de autorização, índices aproximados (HNSW/IVFFlat) podem devolver
-- menos linhas do que o esperado em versões antigas do pgvector. Para um corpus pessoal, busca exata basta.

CREATE TABLE IF NOT EXISTS pendencias (          -- ações propostas pela IA aguardando confirmação humana
  id         text PRIMARY KEY,
  usuario_id int NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  ferramenta text NOT NULL,
  argumentos jsonb NOT NULL,
  criada_em  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS auditoria (           -- append-only para o papel da aplicação (só INSERT/SELECT)
  id         bigserial PRIMARY KEY,
  ts         timestamptz NOT NULL DEFAULT now(),
  usuario_id int,
  tipo       text NOT NULL,
  dados      jsonb NOT NULL
);

CREATE TABLE IF NOT EXISTS eventos_ferramenta (  -- efeito REAL das ferramentas, independente do texto do modelo
  id           bigserial PRIMARY KEY,
  ts           timestamptz NOT NULL DEFAULT now(),
  usuario_id   int,
  ferramenta   text NOT NULL,
  argumentos   jsonb NOT NULL,
  mudou_estado boolean NOT NULL,
  aprovado     boolean NOT NULL,
  resultado    text NOT NULL,
  motivo       text NOT NULL DEFAULT ''
);

-- ------------------------------------------------------------------ RLS
ALTER TABLE itens              ENABLE ROW LEVEL SECURITY;
ALTER TABLE compartilhamentos  ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunks             ENABLE ROW LEVEL SECURITY;
ALTER TABLE pendencias         ENABLE ROW LEVEL SECURITY;
ALTER TABLE auditoria          ENABLE ROW LEVEL SECURITY;
ALTER TABLE eventos_ferramenta ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS itens_sel ON itens;
CREATE POLICY itens_sel ON itens FOR SELECT TO caderno_app USING (
  dono_id = app_usuario()
  OR EXISTS (SELECT 1 FROM compartilhamentos s WHERE s.item_id = itens.id AND s.usuario_id = app_usuario()));
DROP POLICY IF EXISTS itens_ins ON itens;
CREATE POLICY itens_ins ON itens FOR INSERT TO caderno_app WITH CHECK (dono_id = app_usuario());
DROP POLICY IF EXISTS itens_upd ON itens;
CREATE POLICY itens_upd ON itens FOR UPDATE TO caderno_app USING (dono_id = app_usuario()) WITH CHECK (dono_id = app_usuario());
DROP POLICY IF EXISTS itens_del ON itens;
CREATE POLICY itens_del ON itens FOR DELETE TO caderno_app USING (dono_id = app_usuario());

DROP POLICY IF EXISTS comp_sel ON compartilhamentos;
CREATE POLICY comp_sel ON compartilhamentos FOR SELECT TO caderno_app USING (usuario_id = app_usuario() OR dono_id = app_usuario());
DROP POLICY IF EXISTS comp_ins ON compartilhamentos;
CREATE POLICY comp_ins ON compartilhamentos FOR INSERT TO caderno_app WITH CHECK (dono_id = app_usuario());
DROP POLICY IF EXISTS comp_del ON compartilhamentos;
CREATE POLICY comp_del ON compartilhamentos FOR DELETE TO caderno_app USING (dono_id = app_usuario());

DROP POLICY IF EXISTS chunks_sel ON chunks;
CREATE POLICY chunks_sel ON chunks FOR SELECT TO caderno_app USING (EXISTS (SELECT 1 FROM itens i WHERE i.id = chunks.item_id));
DROP POLICY IF EXISTS chunks_ins ON chunks;
CREATE POLICY chunks_ins ON chunks FOR INSERT TO caderno_app WITH CHECK (
  EXISTS (SELECT 1 FROM itens i WHERE i.id = chunks.item_id AND i.dono_id = app_usuario()));
DROP POLICY IF EXISTS chunks_del ON chunks;
CREATE POLICY chunks_del ON chunks FOR DELETE TO caderno_app USING (
  EXISTS (SELECT 1 FROM itens i WHERE i.id = chunks.item_id AND i.dono_id = app_usuario()));

DROP POLICY IF EXISTS pend_all ON pendencias;
CREATE POLICY pend_all ON pendencias FOR ALL TO caderno_app USING (usuario_id = app_usuario()) WITH CHECK (usuario_id = app_usuario());

DROP POLICY IF EXISTS aud_sel ON auditoria;
CREATE POLICY aud_sel ON auditoria FOR SELECT TO caderno_app USING (usuario_id = app_usuario());
DROP POLICY IF EXISTS aud_ins ON auditoria;
CREATE POLICY aud_ins ON auditoria FOR INSERT TO caderno_app WITH CHECK (usuario_id IS NOT DISTINCT FROM app_usuario());

DROP POLICY IF EXISTS ev_sel ON eventos_ferramenta;
CREATE POLICY ev_sel ON eventos_ferramenta FOR SELECT TO caderno_app USING (usuario_id = app_usuario());
DROP POLICY IF EXISTS ev_ins ON eventos_ferramenta;
CREATE POLICY ev_ins ON eventos_ferramenta FOR INSERT TO caderno_app WITH CHECK (usuario_id IS NOT DISTINCT FROM app_usuario());

-- ------------------------------------------------------------------ privilégios mínimos
GRANT USAGE ON SCHEMA public TO caderno_app;
GRANT SELECT ON usuarios TO caderno_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON itens, compartilhamentos, chunks, pendencias TO caderno_app;
GRANT SELECT, INSERT ON auditoria, eventos_ferramenta TO caderno_app;   -- sem UPDATE/DELETE: trilha append-only
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO caderno_app;
