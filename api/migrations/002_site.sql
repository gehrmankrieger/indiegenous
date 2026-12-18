-- Writers, pieces, fact notes, votes, AI spend, review digests and opinion over time.

CREATE TABLE IF NOT EXISTS users (
    id           bigserial PRIMARY KEY,
    provider     text NOT NULL,               -- sign-in provider, e.g. steam
    provider_id  text NOT NULL,
    name         text NOT NULL,
    avatar_url   text,
    industry     text,                        -- shown as "industry: <company>"; NULL if none
    editor_on    boolean NOT NULL DEFAULT true,  -- the AI editor, on by default
    created_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (provider, provider_id)
);

CREATE TABLE IF NOT EXISTS pieces (
    id             bigserial PRIMARY KEY,
    author_id      bigint NOT NULL REFERENCES users (id),
    appid          integer NOT NULL REFERENCES games (appid),
    kind           text NOT NULL CHECK (kind IN ('review', 'patch', 'news', 'opinion')),
    title          text NOT NULL,
    body           text NOT NULL,
    verdict        text CHECK (verdict IN ('buy', 'wait', 'skip')),  -- reviews
    platform       text,                       -- reviews
    version_played text,                       -- reviews
    patch_url      text,                       -- patch takes
    source_urls    text[] NOT NULL DEFAULT '{}',  -- news
    rumor          boolean NOT NULL DEFAULT false,
    ai_drafted     boolean NOT NULL DEFAULT false,
    got_free       boolean NOT NULL,           -- disclosure: a free copy (review key)
    sponsored      boolean NOT NULL,           -- disclosure: paid or sponsored
    affiliate      boolean NOT NULL,           -- disclosure: affiliate links
    check_status   text NOT NULL DEFAULT 'pending'
                   CHECK (check_status IN ('pending', 'done', 'failed')),
    check_results  jsonb,                      -- every claim's verdict, for transparency
    published_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS pieces_new_idx ON pieces (published_at DESC);
CREATE INDEX IF NOT EXISTS pieces_game_idx ON pieces (appid, published_at DESC);
CREATE INDEX IF NOT EXISTS pieces_author_idx ON pieces (author_id, published_at DESC);

CREATE TABLE IF NOT EXISTS notes (
    id        bigserial PRIMARY KEY,
    piece_id  bigint NOT NULL REFERENCES pieces (id) ON DELETE CASCADE,
    claim     text NOT NULL,
    start     integer NOT NULL,                -- where the claim starts in the piece
    text      text NOT NULL,                   -- 'Source (date) says: "quote"', written by code
    url       text
);
CREATE INDEX IF NOT EXISTS notes_piece_idx ON notes (piece_id);

CREATE TABLE IF NOT EXISTS votes (
    piece_id   bigint NOT NULL REFERENCES pieces (id) ON DELETE CASCADE,
    user_id    bigint NOT NULL REFERENCES users (id),
    value      smallint NOT NULL CHECK (value IN (-1, 1)),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (piece_id, user_id)
);

-- Every model call the site makes, priced, so spend per user and per day can be capped.
CREATE TABLE IF NOT EXISTS ai_calls (
    id         bigserial PRIMARY KEY,
    user_id    bigint REFERENCES users (id),
    piece_id   bigint REFERENCES pieces (id) ON DELETE SET NULL,
    purpose    text NOT NULL,                  -- factcheck | editor
    step       text NOT NULL,
    model      text NOT NULL,
    tokens_in  integer NOT NULL,
    tokens_out integer NOT NULL,
    cost       numeric(12, 6) NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ai_calls_day_idx ON ai_calls (created_at);
CREATE INDEX IF NOT EXISTS ai_calls_user_idx ON ai_calls (user_id, created_at);

CREATE TABLE IF NOT EXISTS digests (
    appid      integer PRIMARY KEY REFERENCES games (appid),
    body       jsonb NOT NULL,                 -- loves, hates, who_for, quotes with links
    model      text NOT NULL,
    cost       numeric(12, 6),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS review_months (
    appid   integer NOT NULL REFERENCES games (appid),
    month   date NOT NULL,                      -- the first day of the month
    up      integer NOT NULL,
    down    integer NOT NULL,
    patches jsonb NOT NULL DEFAULT '[]',        -- patches released that month
    PRIMARY KEY (appid, month)
);
