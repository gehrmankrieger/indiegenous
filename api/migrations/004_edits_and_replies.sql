-- Writers can edit a piece and reply to its fact notes.

ALTER TABLE pieces ADD COLUMN IF NOT EXISTS edited_at timestamptz;  -- NULL: never edited
-- Goes up when the text changes, so a fact check of the old text can't save its notes.
ALTER TABLE pieces ADD COLUMN IF NOT EXISTS revision integer NOT NULL DEFAULT 1;

ALTER TABLE notes ADD COLUMN IF NOT EXISTS reply text;         -- the writer's answer
ALTER TABLE notes ADD COLUMN IF NOT EXISTS reply_url text;     -- the writer's own source
ALTER TABLE notes ADD COLUMN IF NOT EXISTS replied_at timestamptz;

-- The one-piece-a-day limit for new writers counts from here, so deleting a piece doesn't
-- reset it.
ALTER TABLE users ADD COLUMN IF NOT EXISTS last_published_at timestamptz;
