-- Games and their passages, searchable by keyword and by meaning.

CREATE EXTENSION IF NOT EXISTS vector;  -- pgvector: the vector(n) type and its indexes

CREATE TABLE IF NOT EXISTS games (
    appid integer PRIMARY KEY,
    name  text NOT NULL
);

CREATE TABLE IF NOT EXISTS passages (
    id         text PRIMARY KEY,            -- "<appid>:<kind>:<source id>:<n>", cited as is
    appid      integer NOT NULL REFERENCES games (appid),
    kind       text NOT NULL,               -- store | requirements | patch | announcement | review
    source_id  text NOT NULL,
    title      text NOT NULL,
    url        text NOT NULL,
    published  timestamptz,
    version    text,
    heading    text,
    text       text NOT NULL,               -- context header + content
    meta       jsonb NOT NULL DEFAULT '{}', -- reviews: voted_up, hours_at_review, ...
    embedding  vector(384) NOT NULL,        -- bge-small-en-v1.5
    -- Keyword search: the text as stemmed English words ("fixes" -> "fix"), kept up to date
    -- by Postgres itself.
    search     tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED
);

-- Keyword search: a GIN index finds the passages containing given words.
CREATE INDEX IF NOT EXISTS passages_search_idx ON passages USING gin (search);
-- Vector search: an HNSW graph finds near neighbours fast, approximately (ANN).
CREATE INDEX IF NOT EXISTS passages_embedding_idx
    ON passages USING hnsw (embedding vector_cosine_ops);
-- Filters: one game's passages of one kind.
CREATE INDEX IF NOT EXISTS passages_game_kind_idx ON passages (appid, kind);
