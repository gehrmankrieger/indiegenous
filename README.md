# Indiegenous

Search over Steam game data. Store details, patch notes and player reviews are fetched,
cut into passages, embedded with a local model, and searched in Postgres by keyword, by
meaning (pgvector), or by both merged with Reciprocal Rank Fusion.

Built with Claude Code.

## Running it

```
cd api
uv sync                                   # install
uv run pytest                             # tests (no network, no database)
uv run python -m app.ingest.steam         # fetch Steam data for the games in app/ingest/games.py
uv run python -m app.rag.chunk            # cut it into passages
uv run python -m app.rag.embed            # embed them (local model, no API costs)
uv run python -m app.rag.load             # load into Postgres (see below)
uv run python -m app.rag.search "did the patch fix stutter" --game 553850 --mode compare
```

The database is Neon Postgres with pgvector. Running `neon init` at the project root links
a Neon project and writes its connection strings to `.env.local`, which the API reads. To
override them, copy `api/.env.example` to `api/.env`. Neither file is ever committed.
