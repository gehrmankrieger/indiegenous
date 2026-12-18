"""Put a text page (about, rules, ...) into the database from a Markdown file.

The first line of the file, a "# " heading, becomes the page title.

Run from api/:  uv run python -m scripts.set_page about path/to/about.md
"""

from __future__ import annotations

import argparse
from pathlib import Path

from app import store
from app.db import connect, migrate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Save a site page from a Markdown file.")
    parser.add_argument("slug", help="the page's address, e.g. about or rules")
    parser.add_argument("file", type=Path)
    args = parser.parse_args(argv)

    lines = args.file.read_text(encoding="utf-8").splitlines()
    if not lines or not lines[0].startswith("# "):
        raise SystemExit("the file must start with a '# Title' line")
    title, markdown = lines[0][2:].strip(), "\n".join(lines[1:]).strip()
    with connect() as conn:
        migrate(conn)
        store.set_page(conn, args.slug, title, markdown)
    print(f"saved /{args.slug}: {title} ({len(markdown)} characters)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
