"""ModernHost Claude starter — an AI research agent powered by Claude + web search.

Claude answers using Anthropic's built-in, server-side web search tool: it decides
when to search, the API runs the searches, and the answer comes back with cited
sources. It's single-key — web search is billed to the same ANTHROPIC_API_KEY as
your tokens, with no extra provider or infrastructure.

On ModernHost the key is injected for you: connect it once on your account page and
every app you deploy gets it. Locally, `export ANTHROPIC_API_KEY=...`.
"""
import json
import os

import anthropic
from flask import Flask, Response, jsonify, render_template, request, stream_with_context

from auth import init_auth

app = Flask(__name__)
init_auth(app)  # private-by-default auth gate (no-op when run locally; see auth.py)

# Built lazily so the app still boots (and shows a friendly message) if it's
# deployed before a key is connected.
_client = None


def get_client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


MODELS = {
    "claude-opus-5-5":   "Opus 5.5 — most capable",
    "claude-sonnet-5-5": "Sonnet 5.5 — balanced",
    "claude-haiku-5-5":  "Haiku 5.5 — fastest",
}
DEFAULT_MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-5")
if DEFAULT_MODEL not in MODELS:
    DEFAULT_MODEL = "claude-opus-5-5"

SYSTEM = os.environ.get(
    "CLAUDE_SYSTEM",
    "You are a research assistant hosted on ModernHost. Use web search to find current, "
    "accurate information before answering. Cite your sources and be clear about what you "
    "found versus what you're inferring. Be concise.",
)
MAX_TOKENS = int(os.environ.get("CLAUDE_MAX_TOKENS", "2048"))
MAX_SEARCHES = int(os.environ.get("CLAUDE_MAX_SEARCHES", "5"))
# Basic web search: available on every model, direct calling out of the box.
# Newer versions (web_search_20260318) add dynamic filtering but need extra config.
WEB_SEARCH_TOOL = {
    "type": "web_search_20250305",
    "name": "web_search",
    "max_uses": MAX_SEARCHES,
}
MAX_ROUNDS = 6   # safety cap on pause_turn / search continuation rounds


@app.get("/")
def index():
    return render_template("index.html", models=MODELS, default_model=DEFAULT_MODEL)


@app.get("/healthz")
def healthz():
    return {
        "ok": True,
        "default_model": DEFAULT_MODEL,
        "models": list(MODELS),
        "web_search": WEB_SEARCH_TOOL["type"],
        "key_present": bool(os.environ.get("ANTHROPIC_API_KEY")),
    }


def _clean_history(data):
    return [
        {"role": m["role"], "content": str(m["content"])[:8000]}
        for m in (data.get("messages") or [])
        if isinstance(m, dict) and m.get("role") in ("user", "assistant") and m.get("content")
    ][-20:]


def _collect_sources(final, sources):
    """Pull {url: title} out of a message's web_search_tool_result blocks."""
    for block in getattr(final, "content", []) or []:
        if getattr(block, "type", None) != "web_search_tool_result":
            continue
        items = getattr(block, "content", None)
        if not isinstance(items, list):          # an error object, not results
            continue
        for item in items:
            if getattr(item, "type", None) == "web_search_result":
                url = getattr(item, "url", None)
                if url:
                    sources[url] = getattr(item, "title", None) or url


@app.post("/api/chat")
def chat():
    data = request.get_json(silent=True) or {}
    history = _clean_history(data)
    model = data.get("model") if data.get("model") in MODELS else DEFAULT_MODEL

    if not history:
        return jsonify({"error": "Send at least one message."}), 400
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return jsonify({"error": "No ANTHROPIC_API_KEY set. Connect your Claude key "
                                 "on the ModernHost dashboard, then redeploy."}), 503

    def sse(event, payload):
        return f"event: {event}\ndata: {json.dumps(payload)}\n\n"

    @stream_with_context
    def generate():
        try:
            convo = list(history)
            sources = {}
            for _ in range(MAX_ROUNDS):
                with get_client().messages.stream(
                    model=model,
                    max_tokens=MAX_TOKENS,
                    system=SYSTEM,
                    messages=convo,
                    tools=[WEB_SEARCH_TOOL],
                ) as stream:
                    for text in stream.text_stream:
                        yield sse("delta", {"text": text})
                    final = stream.get_final_message()

                _collect_sources(final, sources)

                # Claude paused to run a search; hand the turn back unchanged to continue.
                if final.stop_reason == "pause_turn":
                    convo.append({"role": "assistant", "content": final.content})
                    continue
                break

            if sources:
                yield sse("sources", {"sources": [{"url": u, "title": t} for u, t in sources.items()]})
            yield sse("done", {"model": model})
        except anthropic.AuthenticationError:
            yield sse("error", {"error": "Your Claude API key was rejected — check it on the dashboard."})
        except anthropic.RateLimitError:
            yield sse("error", {"error": "Rate limited by Anthropic. Give it a moment and try again."})
        except anthropic.BadRequestError as e:
            msg = "Web search may be disabled for your Anthropic organization, or the request was rejected."
            app.logger.warning("agent bad request: %s", e)
            yield sse("error", {"error": msg})
        except Exception:
            app.logger.exception("agent stream failed")
            yield sse("error", {"error": "Something went wrong talking to Claude."})

    return Response(generate(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "3000")))
