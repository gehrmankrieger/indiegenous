-- Text pages of the site (about, rules), kept in the database and edited with
-- scripts/set_page.py.

CREATE TABLE IF NOT EXISTS site_pages (
    slug       text PRIMARY KEY,
    title      text NOT NULL,
    markdown   text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
