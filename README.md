# ModernHost Claude Starter — Research Agent

A tiny AI research agent powered by [Claude](https://www.anthropic.com/claude)
and its built-in **web search**. Ask a question that needs current information;
Claude searches the web, answers, and **cites its sources** — all streamed live.

Deploy it on [ModernHost](https://modernhost.co), connect your Anthropic API key,
and you have a live research agent at your own URL in a couple of minutes.

It's **single-key**: web search runs on Anthropic's own infrastructure and is
billed to the *same* `ANTHROPIC_API_KEY` as your tokens — no second provider, no
vector database, no extra setup.

## Deploy on ModernHost (the easy way)

1. In your ModernHost dashboard, go to **Account → Connect your Claude API key**
   and paste your Anthropic key (`sk-ant-…`). It's stored encrypted; usage is
   billed to your own Anthropic account.
2. Go to **Deploy**, choose the **Claude research agent** template (or paste this
   repo's URL), and deploy.
3. ModernHost injects your key as `ANTHROPIC_API_KEY`, builds the app, and puts it
   live at `your-app.in.modernhost.co` over HTTPS.

> **One requirement:** web search must be enabled for your Anthropic organization
> (it is by default). If an admin disabled it, the agent will say so.

## Run it locally

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...     # your own key
python app.py                           # http://localhost:3000
```

## How it works

- `app.py` — a Flask server. `POST /api/chat` sends your conversation to Claude
  with the **server-side web search tool** enabled, then **streams** the answer
  back as Server-Sent Events (`delta` text, a `sources` list, then `done`/`error`).
  Claude decides when to search; the Anthropic API runs the searches itself and
  feeds the results back to Claude — your app never runs a tool-execution loop.
  It only handles Claude's `pause_turn` (continue-after-search) signal.
- `templates/index.html` — a zero-dependency UI that types the answer out as it
  streams and lists the cited sources underneath.
- The Claude client is built **lazily**, so the app boots and shows a friendly
  "connect your key" message even if it's deployed before a key is connected.
- Nothing here stores or hardcodes a key; the SDK reads `ANTHROPIC_API_KEY` from
  the environment. The server only ever uses a model from its own allowlist.

## Make it yours

Tunable via environment variables (set them in the ModernHost dashboard):

- **Default model:** `CLAUDE_MODEL` (default `claude-opus-5-5`; picker also offers
  Sonnet and Haiku).
- **Persona / instructions:** `CLAUDE_SYSTEM`.
- **Answer length:** `CLAUDE_MAX_TOKENS` (default `2048`).
- **Searches per question:** `CLAUDE_MAX_SEARCHES` (default `5`).

And in `app.py`:

- **Restrict sources:** add `allowed_domains` or `blocked_domains` (one, not both)
  to `WEB_SEARCH_TOOL`.
- **Localize results:** add a `user_location` to `WEB_SEARCH_TOOL`.
- **Newer search features:** this uses the universally-compatible basic tool
  (`web_search_20250305`). To use `web_search_20260318` (dynamic filtering /
  response-inclusion control), bump the `type` — note newer versions may need an
  `allowed_callers` setting for direct calls.

Built for ModernHost. Bring your own key, bring your own questions.
