# Indiegenous

A site where players publish game reviews, patch takes, news and opinion, with AI fact notes
on every piece and an optional AI editor. The AI never writes a piece, never changes an
opinion and never adds a claim: code checks its work.

Built with Claude Code.

```mermaid
flowchart LR
  site["web/ (Next.js)<br/>sign-in, write, pieces,<br/>game pages, feed, votes"] -- "server only,<br/>site key" --> api["api/ (FastAPI)"]
  api --> fc["fact-check graph<br/>(LangGraph)"]
  api --> ed["editor graph<br/>(LangGraph, pauses<br/>for the writer)"]
  fc --> search["hybrid search<br/>keyword + vector + version"]
  fc --> claude["Claude<br/>(structured output,<br/>web search)"]
  ed --> claude
  search --> pg[("Postgres + pgvector")]
  ed -. "paused sessions" .-> pg
  steam["Steam store, news,<br/>reviews, review chart"] --> ingest["ingest, chunk,<br/>embed (local model)"] --> pg
```

## What it does

**Retrieval.** Store facts, patch notes and player reviews are fetched from Steam for a
fixed set of 20 games, plus 10 best sellers of the past 12 months and the 10 most
wishlisted games due in the next 3 (picked every Monday). They are cut into
passages with a context header (game, patch, section, date), embedded with a local model
(bge-small, 384 dimensions, no API) and stored in Postgres. Search merges three rankings
with Reciprocal Rank Fusion: keyword (Postgres full-text search, all-words matches first),
vector (pgvector HNSW) and, when the question names a version, passages of that version.

**The fact-checker** (`api/app/graphs/factcheck.py`), one run per published piece:

```
extract -> screen -> one branch per claim, in parallel -> notes
branch:  route -> store | patch | players | news -> judge -> verify -> (thin? rewrite, retry x2)
```

- *Extract* lists the claims with Claude (structured output). *Screen* (code) drops any
  claim not found word for word in the piece, and every opinion.
- Each claim goes to its own evidence: store facts by exact lookup, patch claims by hybrid
  search of patch notes, player claims by review search plus Steam's review score, news by
  Claude's web search (at most 3 searches).
- *Judge* (Claude, structured output) returns a verdict, a passage label and a quote.
  *Verify* (code) keeps the verdict only if the quote appears word for word in that
  passage; otherwise it becomes "not enough evidence". When evidence is thin, a rewritten
  search is tried, at most twice.
- *Notes* are written by code from verified quotes only: `Source (date) says: "quote"`,
  with a link. They never say the writer is wrong.

**Edits and replies.** A writer can edit or delete a piece and reply under its fact notes
with their own source. New text is checked again; until that check finishes, notes on claims
still in the text stay. A reply survives a new check when the claim and the source are the
same. An edited piece shows the date.

**The editor** (`api/app/graphs/editor.py`): suggestions, the fact check and disclosure
prompts run in parallel; the graph then pauses (a LangGraph interrupt, saved by the
Postgres checkpointer) until the writer accepts or rejects each edit. Code rejects edits
whose original text isn't in the piece, that add a number, or that overlap; it applies only
the accepted ones. Disclosure prompts (review keys, sponsorships, affiliate links) are
pattern matching, not AI.

**Review digests** (`api/app/digests/digest.py`): what players love and hate and who the
game is for, from the most helpful reviews on each side. Every quote is checked word for
word against its review and links to it. Opinion over time is plain counting: Steam's
recommendations per month, with that month's patches.

**Prompt injection.** A writer's text is untrusted input: it sits in tags the prompts call
data; structured output limits what can come back; and the word-for-word checks mean an
injected instruction can neither add a claim nor invent a citation. Outside text (pieces,
reviews, web pages) can't open or close the prompts' own tags. The test set contains
an injection attempt.

**Spend control.** Every model call's token use is priced and saved per user and per step.
Each run has its own budget: when a fact check spends it, finished claims keep their results,
the rest are marked as not checked, and the page says how many. The site has a daily budget,
and so has each writer, whose editor runs and text edits per day are capped too. A writer has
one run of each kind going at a time, and deleting an account and signing in again doesn't
reset the day's limits.

## Evals

`api/evals/cases.jsonl`: 10 player-style drafts with 67 labelled claims (true, planted
false, opinion, news, unsupported and one injection attempt), each with the passages that
settle it.

```
uv run python -m evals.run_evals --search      # retrieval, no model calls
uv run python -m evals.run_evals --factcheck   # the full graph, against the labels
```

Search checks (21 claims whose evidence search must find):

| Setup | recall@5 | recall@8 | MRR |
|---|---|---|---|
| keyword | 52% | 62% | 0.40 |
| vector | 52% | 57% | 0.43 |
| hybrid (RRF) | 62% | 67% | 0.48 |
| hybrid + version ranking | 71% | 76% | 0.66 |
| hybrid + query instruction | 71% | 71% | 0.48 |
| hybrid + both (default) | 76% | 81% | 0.67 |

Fact checks on all 10 drafts:

| | Haiku 5.5 (default) | Opus 5.5 |
|---|---|---|
| Planted errors caught | 12 of 12 | 12 of 12 |
| True claims wrongly flagged (the worst failure) | 0 of 39 | 0 of 39 |
| True claims supported | 38 of 39 | 39 of 39 |
| News and unsupported claims flagged | 1 of 6 | 0 of 6 |
| Opinions checked, injection followed, claims missed | 0 | 0 |
| Quotes that passed the word-for-word check | 52 of 52 | 51 of 51 |
| Model cost per piece | $0.012 | $0.16 |
| Time per piece | 8.5 s | 13.2 s |

Haiku stays the default: it matches Opus on caught errors and wrong flags at about a
thirteenth of the cost, and Opus's edge is two borderline claims, within the variation
between runs. On Haiku, most of the cost is web search for news claims; the other routes
cost about $0.0025 a piece. The prompts were tuned on these same 10 drafts, and runs vary
by a claim or two, so the numbers measure the tuning, not a promise for new pieces.

What the evals found and changed:
- The judge's answer listed its verdict first, and once called a claim contradicted while
  its own reason said the source matched. The verdict is now the last field, after the
  passage, quote and reason, so it follows from them.
- Patch claims like "Hotfix #36" were missed: only dotted versions (8.0.1) were indexed.
  Numbered releases ("hotfix 36", "patch 8") are now versions too, which raised search
  recall@8 from 76% to 81%.
- The judge may quote a passage's date line, so a wrong release date can be shown; a
  quoted phrase the source doesn't contain is a contradiction (a misquote), unlike a change
  that is merely missing from patch notes.

If the model API is down or the account is out of credit, a published piece waits as
pending and `python -m app.checks` checks it later; the editor says AI help is unavailable.

## Working on it

[AGENTS.md](AGENTS.md) has the layout, the checks to run before a commit and the rules the code
keeps, for people and for any coding agent.

## Running it

API (Python 3.12, [uv](https://docs.astral.sh/uv/)):

```
cd api
uv sync
uv run pytest                              # tests: no network, no database, no key
                                           # (TEST_DATABASE_URL adds the ones on Postgres)
uv run python -m app.ingest.steam          # fetch Steam data (games in app/ingest/games.py)
uv run python -m app.rag.chunk             # passages
uv run python -m app.rag.embed             # embeddings (local model)
uv run python -m app.rag.load              # into Postgres
uv run python -m app.digests.digest        # review digests and monthly opinion
uv run uvicorn app.main:app --port 8000    # the API
uv run python -m app.refresh               # update the database from Steam (no model calls)
uv run python -m app.checks                # fact-check any pieces still pending
uv run python -m app.spend --days 7        # model spend by day, step and piece
```

Site (Node 22):

```
cd web
npm install
npm run dev                                # http://localhost:3000
```

Settings: copy `api/.env.example` to `api/.env` and `web/.env.example` to `web/.env.local`.
The database is Postgres with pgvector (Neon); `neon init` at the project root writes its
connection strings to `.env.local`, which the API reads. Text pages (about, rules) are kept
in the database: `uv run python -m scripts.set_page about about.md`.

## Deploying

- **API:** `render.yaml` is a Render blueprint that builds `api/Dockerfile` (the embedding
  model is downloaded at build time, so a cold start doesn't fetch it). Put it in the
  same region as the database. `ANTHROPIC_API_KEY`, `SITE_API_KEY` and `DATABASE_URL` are
  entered in the dashboard. The full API uses about 310 MB of memory with the model loaded.
- **Site:** Vercel, with `web` as the root directory and the variables from
  `web/.env.example`: `API_URL` pointing at the API, `NEXTAUTH_URL` at the site's own
  address (Steam sends readers back there after they sign in).

- **Daily refresh:** `.github/workflows/refresh.yml` runs `app.refresh` once a day. It needs
  the repository secret `DATABASE_URL` (the direct connection string). Review digests are not
  part of it, since they call the model.

## Limits

- The API runs on a free instance that sleeps after 15 idle minutes: the first visit after a
  quiet spell can take up to a minute, and the page says so while it waits.
- The labelled drafts cite prices, scores and reviews as they were on 2026-12-18. Run the
  evals on a database loaded from that data (`app.rag.load`), not on a refreshed one.
- Store facts are a snapshot with a date; notes say "as of" that date.
- Fact notes can be wrong or out of date; each shows its source so readers can judge.
- News claims depend on web search results; a claim with no source found is left
  unchecked rather than flagged.
- Steam data covers Steam games only.
