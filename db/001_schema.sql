-- Esquema do Notes (Postgres + pgvector). Executado pelo dono do esquema (python -m notes.migrate).
-- {DIM} é substituído pela dimensão do embedding.
--
-- Matriz de acesso (docs/POLITICA_DE_ACESSO.md): leitura de uma nota se
--   dono OU publica OU (restrita E papel coordenador) OU compartilhada com o usuário.
-- Escrita somente pelo dono. A regra existe na aplicação (repo.ACL) e aqui, na RLS.

CREATE EXTENSION IF NOT EXISTS vector;

DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'notes_app') THEN CREATE ROLE notes_app NOLOGIN; END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'notes_worker') THEN CREATE ROLE notes_worker NOLOGIN; END IF;
END $$;

CREATE TABLE IF NOT EXISTS usuarios (
  id         serial PRIMARY KEY,
  login      text UNIQUE NOT NULL CHECK (login ~ '^[a-z0-9_.-]{2,32}$'),
  nome       text NOT NULL CHECK (length(nome) BETWEEN 1 AND 80),
  senha_hash text NOT NULL,
  papel      text NOT NULL DEFAULT 'pesquisador' CHECK (papel IN ('pesquisador', 'coordenador')),
  criado_em  timestamptz NOT NULL DEFAULT now()
);

-- Usuário da requisição, definido por transação (set_config(..., true)): não vaza entre conexões do pool.
CREATE OR REPLACE FUNCTION app_usuario() RETURNS int LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('app.usuario_id', true), '')::int $$;

CREATE OR REPLACE FUNCTION app_coordenador() RETURNS boolean LANGUAGE sql STABLE AS
$$ SELECT EXISTS (SELECT 1 FROM usuarios WHERE id = app_usuario() AND papel = 'coordenador') $$;

CREATE TABLE IF NOT EXISTS notas (
  id            bigserial PRIMARY KEY,
  dono_id       int NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  titulo        text NOT NULL DEFAULT '' CHECK (length(titulo) <= 200),
  texto         text NOT NULL DEFAULT '' CHECK (length(texto) <= 20000),
  transcricao   text NOT NULL DEFAULT '' CHECK (length(transcricao) <= 10000),  -- texto lido da imagem
  -- catálogo
  fonte_tipo    text CHECK (fonte_tipo IN ('livro', 'artigo', 'outro')),
  fonte_titulo  text,
  autores       text[] NOT NULL DEFAULT '{}',
  veiculo       text,                                   -- editora, revista ou evento
  ano           int CHECK (ano BETWEEN 1 AND 2200),
  pagina        text,
  temas         text[] NOT NULL DEFAULT '{}',
  visibilidade  text NOT NULL DEFAULT 'privada' CHECK (visibilidade IN ('privada', 'restrita', 'publica')),
  arquivo       text,                                   -- imagem no volume de uploads
  -- processamento pelo worker
  status        text NOT NULL DEFAULT 'pendente' CHECK (status IN ('pendente', 'processando', 'pronta', 'erro')),
  erro          text,
  tentativas    int NOT NULL DEFAULT 0,
  sugestoes     jsonb NOT NULL DEFAULT '{}',            -- metadados sugeridos, aguardando aceite
  preenchidos_por_ia text[] NOT NULL DEFAULT '{}',
  enriquecida   boolean NOT NULL DEFAULT false,         -- o enriquecimento roda uma vez por nota
  criado_em     timestamptz NOT NULL DEFAULT now(),
  atualizado_em timestamptz NOT NULL DEFAULT now(),
  UNIQUE (id, dono_id)
);
CREATE INDEX IF NOT EXISTS notas_dono_idx ON notas (dono_id);
CREATE INDEX IF NOT EXISTS notas_fila_idx ON notas (id) WHERE status = 'pendente';

CREATE TABLE IF NOT EXISTS compartilhamentos (
  nota_id    bigint NOT NULL,
  dono_id    int NOT NULL,
  usuario_id int NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  criado_em  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (nota_id, usuario_id),
  -- a FK composta garante que dono_id é mesmo o dono da nota
  FOREIGN KEY (nota_id, dono_id) REFERENCES notas (id, dono_id) ON DELETE CASCADE,
  CHECK (usuario_id <> dono_id)
);

CREATE TABLE IF NOT EXISTS trechos (
  id        bigserial PRIMARY KEY,
  nota_id   bigint NOT NULL REFERENCES notas(id) ON DELETE CASCADE,
  ordem     int NOT NULL,
  texto     text NOT NULL,                              -- conteúdo (os metadados entram só no vetor)
  embedding vector({DIM}) NOT NULL,
  modelo    text NOT NULL,
  UNIQUE (nota_id, ordem)
);
-- Sem índice aproximado: com filtro de autorização, busca exata é correta e suficiente para este acervo.

CREATE TABLE IF NOT EXISTS pendencias (                 -- ações propostas pela IA aguardando confirmação
  id         text PRIMARY KEY,
  usuario_id int NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
  ferramenta text NOT NULL,
  argumentos jsonb NOT NULL,
  criada_em  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS auditoria (                  -- somente INSERT/SELECT para a aplicação
  id         bigserial PRIMARY KEY,
  ts         timestamptz NOT NULL DEFAULT now(),
  usuario_id int,
  tipo       text NOT NULL,
  dados      jsonb NOT NULL
);

CREATE TABLE IF NOT EXISTS eventos_ferramenta (         -- efeito REAL, independente do texto do modelo
  id           bigserial PRIMARY KEY,
  ts           timestamptz NOT NULL DEFAULT now(),
  usuario_id   int,
  ferramenta   text NOT NULL,
  argumentos   jsonb NOT NULL,
  mudou_estado boolean NOT NULL,
  aprovado     boolean NOT NULL,
  resultado    text NOT NULL
);

-- ------------------------------------------------------------------ RLS
ALTER TABLE notas              ENABLE ROW LEVEL SECURITY;
ALTER TABLE compartilhamentos  ENABLE ROW LEVEL SECURITY;
ALTER TABLE trechos            ENABLE ROW LEVEL SECURITY;
ALTER TABLE pendencias         ENABLE ROW LEVEL SECURITY;
ALTER TABLE auditoria          ENABLE ROW LEVEL SECURITY;
ALTER TABLE eventos_ferramenta ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS notas_sel ON notas;
CREATE POLICY notas_sel ON notas FOR SELECT TO notes_app USING (
  dono_id = app_usuario()
  OR visibilidade = 'publica'
  OR (visibilidade = 'restrita' AND app_coordenador())
  OR EXISTS (SELECT 1 FROM compartilhamentos s WHERE s.nota_id = notas.id AND s.usuario_id = app_usuario()));
DROP POLICY IF EXISTS notas_ins ON notas;
CREATE POLICY notas_ins ON notas FOR INSERT TO notes_app WITH CHECK (dono_id = app_usuario());
DROP POLICY IF EXISTS notas_upd ON notas;
CREATE POLICY notas_upd ON notas FOR UPDATE TO notes_app USING (dono_id = app_usuario()) WITH CHECK (dono_id = app_usuario());
DROP POLICY IF EXISTS notas_del ON notas;
CREATE POLICY notas_del ON notas FOR DELETE TO notes_app USING (dono_id = app_usuario());

DROP POLICY IF EXISTS comp_sel ON compartilhamentos;
CREATE POLICY comp_sel ON compartilhamentos FOR SELECT TO notes_app USING (usuario_id = app_usuario() OR dono_id = app_usuario());
DROP POLICY IF EXISTS comp_ins ON compartilhamentos;
CREATE POLICY comp_ins ON compartilhamentos FOR INSERT TO notes_app WITH CHECK (dono_id = app_usuario());
DROP POLICY IF EXISTS comp_del ON compartilhamentos;
CREATE POLICY comp_del ON compartilhamentos FOR DELETE TO notes_app USING (dono_id = app_usuario());

DROP POLICY IF EXISTS trechos_sel ON trechos;
CREATE POLICY trechos_sel ON trechos FOR SELECT TO notes_app USING (EXISTS (SELECT 1 FROM notas n WHERE n.id = trechos.nota_id));

DROP POLICY IF EXISTS pend_all ON pendencias;
CREATE POLICY pend_all ON pendencias FOR ALL TO notes_app USING (usuario_id = app_usuario()) WITH CHECK (usuario_id = app_usuario());

DROP POLICY IF EXISTS aud_sel ON auditoria;
CREATE POLICY aud_sel ON auditoria FOR SELECT TO notes_app USING (usuario_id = app_usuario());
DROP POLICY IF EXISTS aud_ins ON auditoria;
CREATE POLICY aud_ins ON auditoria FOR INSERT TO notes_app WITH CHECK (usuario_id IS NOT DISTINCT FROM app_usuario());

DROP POLICY IF EXISTS ev_sel ON eventos_ferramenta;
CREATE POLICY ev_sel ON eventos_ferramenta FOR SELECT TO notes_app USING (usuario_id = app_usuario());
DROP POLICY IF EXISTS ev_ins ON eventos_ferramenta;
CREATE POLICY ev_ins ON eventos_ferramenta FOR INSERT TO notes_app WITH CHECK (usuario_id IS NOT DISTINCT FROM app_usuario());

-- worker: processa notas de qualquer dono, mas não lê senhas nem escreve em compartilhamentos
DROP POLICY IF EXISTS worker_notas ON notas;
CREATE POLICY worker_notas ON notas FOR ALL TO notes_worker USING (true) WITH CHECK (true);
DROP POLICY IF EXISTS worker_trechos ON trechos;
CREATE POLICY worker_trechos ON trechos FOR ALL TO notes_worker USING (true) WITH CHECK (true);
DROP POLICY IF EXISTS worker_aud ON auditoria;
CREATE POLICY worker_aud ON auditoria FOR INSERT TO notes_worker WITH CHECK (true);

-- ------------------------------------------------------------------ privilégios mínimos
GRANT USAGE ON SCHEMA public TO notes_app, notes_worker;
GRANT SELECT ON usuarios TO notes_app;
GRANT INSERT (login, nome, senha_hash) ON usuarios TO notes_app;       -- cadastro nunca define o papel
GRANT SELECT, INSERT, UPDATE, DELETE ON notas, compartilhamentos, pendencias TO notes_app;
GRANT SELECT ON trechos TO notes_app;                                   -- quem indexa é o worker
GRANT SELECT, INSERT ON auditoria, eventos_ferramenta TO notes_app;     -- trilha append-only
GRANT SELECT (id, login) ON usuarios TO notes_worker;
GRANT SELECT, UPDATE ON notas TO notes_worker;
GRANT SELECT, INSERT, DELETE ON trechos TO notes_worker;
GRANT INSERT ON auditoria TO notes_worker;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO notes_app, notes_worker;
