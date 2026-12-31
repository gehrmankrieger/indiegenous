-- Daily limits that deleting an account and signing in again doesn't reset.

-- A deleted account, for one day: a keyed hash of its sign-in id, never the id itself.
CREATE TABLE IF NOT EXISTS departed (
    account           text PRIMARY KEY,
    last_published_at timestamptz,
    left_at           timestamptz NOT NULL DEFAULT now()
);
-- The same hash on that account's model calls of the past day, so they count again if it
-- comes back. Cleared with the row above.
ALTER TABLE ai_calls ADD COLUMN IF NOT EXISTS departed text;
