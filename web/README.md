# web

The site: Next.js (App Router) with React Server Components. It never calls the API from
the browser. Pages and server actions call it from the server with the shared site key and
the signed-in writer's id (`src/lib/api.ts`), so the key and the API stay private.

| Page | What |
|---|---|
| `/` | The feed: top pieces (votes, decayed by age) or new ones, then new releases and upcoming games |
| `/games`, `/games/[appid]` | A game's store facts, recent patches, review digest and opinion by month |
| `/pieces/[id]` | A piece with its labels, disclosures, votes and fact notes under the paragraphs they check |
| `/pieces/[id]/edit` | The same form as `/write`, for the piece's writer; also deletes the piece |
| `/write` | Writing form: kind-specific fields, required disclosures, the optional editor panel |
| `/settings` | Industry badge, editor on or off, deleting the account |
| `/writers/[id]` | A writer's profile and pieces |
| `/signin`, `/signin/start`, `/signin/steam` | Sign in through Steam: the button, the redirect to Steam, and the page Steam sends readers back to |
| `/about`, `/rules`, `/privacy` | Text pages kept in the database |

Sign-in is through Steam (OpenID 2.0, `src/lib/steam.ts`): `/signin/start` keeps a random value
in the browser and sends the reader to Steam's page with it, Steam sends them back to
`/signin/steam`, and the server checks the answer locally and
then with Steam before NextAuth starts a session (a signed cookie). A Steam Web API key
reads the player's public name and avatar. `DEV_LOGIN=1` adds a name-only sign-in for local
development; it is never active in a production build.

```
npm install
cp .env.example .env.local    # then fill it in
npm run dev                   # http://localhost:3000, with the API on API_URL
npm run build                 # production build
npm run lint
npm test                      # the Steam sign-in checks (Node's own test runner)
```
