# AGENTS.md

Instructions for anyone working on this code, with any coding agent or none. What the code
does, how to run it and how to deploy it are in [README.md](README.md); the site's pages are in
[web/README.md](web/README.md). Read [web/AGENTS.md](web/AGENTS.md) before changing `web/`:
the installed Next.js differs from older versions.

## Layout

| Path | What |
|---|---|
| `api/app/main.py` | The HTTP API: routes, access rules, limits |
| `api/app/store.py` | All SQL for writers, pieces, notes, votes and games |
| `api/app/graphs/` | The fact-check and editor graphs, and every prompt (`prompts.py`) |
| `api/app/llm.py` | The model provider: the only file that imports its SDK |
| `api/app/spend.py`, `checks.py` | AI budgets and locks; checking published pieces |
| `api/app/rag/`, `ingest/`, `digests/` | Search, Steam data, review digests |
| `api/app/refresh.py` | The daily Steam update (`.github/workflows/refresh.yml`) |
| `api/migrations/` | Database changes, run in name order at every API start |
| `api/evals/` | Labelled drafts and the scores of search and fact checks |
| `web/src/app/` | Pages, and the server actions (`actions.ts`) |
| `web/src/lib/` | The API client, sign-in (`auth.ts`, `steam.ts`), shared helpers |

## Checks before every commit

From `api/`:

```
uv run pytest
uv run ruff check .
```

From `web/`:

```
npm test
npm run lint
npx tsc --noEmit
npm run build
```

None of these need a key, a database or the network, except that the build downloads its fonts.
After changing limits, accounts or SQL in `store.py` or `spend.py`, also run pytest with
`TEST_DATABASE_URL` set to a throwaway Postgres; those tests are skipped without it.

After changing a prompt, a graph, search or the model, run the evals (README, "Evals").
`--factcheck` calls the model and costs money: agree on it first.

## Rules the code keeps

- **The AI never writes a piece, changes an opinion or adds a claim.** Code checks its work:
  claims and quotes must be found word for word, and an edit applies only if the writer
  accepted it.
- **Outside text is untrusted**: pieces, reviews, patch notes, web pages. In a prompt it goes
  through `prompts.guard()` and inside a tag. On a page it is rendered as text, never as HTML.
- **Every model call goes through `llm.py` with a `Ledger`**, and is saved with
  `spend.record`, so budgets hold.
- **Only the site's server calls the API**, with the site key. Neither the key nor the API's
  address may reach the browser.
- **SQL takes values as parameters**, never formatted into the text.
- **Migrations are added, never edited**, and must be safe to run again.
- **No secrets in git.** Settings are listed in `api/.env.example` and `web/.env.example`; add
  new ones there, without a value.

## Changing the model or its provider

- Another Claude model: `DEFAULT_MODEL` in `llm.py`, with its price in `PRICES`.
- Another provider: only `llm.py` changes in the code. Write a class with the two methods of
  `Model`: `parse` (an answer in a given shape) and `search_web` (exact quotes from pages, with
  their addresses). Then change `new_model`, `API_KEY`, `API_ERROR`, `temporary`, the default
  model and the prices, the tests that use the SDK (`test_llm.py`, `test_api.py`), and the key's name in `api/.env.example`,
  `render.yaml` and the README.
- Either way, run the evals and compare with the README's tables. The prompts were tuned on
  the current default.

## Style

- Comments and docs say what the code does and why, in plain words.
- Tests are named after the behaviour they check.
- Commit messages: one line on what changes for the reader or writer, then details if needed.
