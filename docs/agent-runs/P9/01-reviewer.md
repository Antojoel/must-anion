# P9 · run 01 · reviewer

- **When:** 2026-12-10 16:38 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P9-web-ui-transcript`
- **Duration:** 98s · **Turns:** 11 · **Cost:** $0.48
- **Outcome:** ok (exit 0)
- **Full trace:** [01-reviewer.jsonl](01-reviewer.jsonl)

## Prompt

> Review task P9 (web UI) on branch task/P9-web-ui-transcript against main. See ADR 0012 on the branch and the commit message. Check hardest: invariant 3 via the HTTP API (can any request execute an action that was not proposed, or bypass approval? malformed bodies, ids, oversized posts), that the server is localhost-only, thread-safety of publish/subscribe with the core thread, the page's handling of untrusted text (XSS: transcript text comes from speech; is it ever inserted as HTML?), and that a slow/dead browser cannot block the meeting. Run make check yourself. Write docs/reviews/P9.md, commit only that file.

## What the agent did (10 tool calls)

1. `Bash` git status && git log --oneline main..HEAD && git diff --stat main...HEAD && grep -n "P9" docs/tasks.md && cat docs/reviews/README.md
2. `Bash` git log -1 --format=%B && sed -n 30,45p docs/tasks.md && grep -n -A10 "^### P9\|P9 —\|P9:" docs/tasks.md | head -40 && cat docs/decisions/0012-web-ui.md
3. `Bash` cat src/redwater/web.py && git diff main...HEAD -- src/redwater/app.py src/redwater/core.py src/redwater/__main__.py
4. `Bash` cat src/redwater/web/index.html | sed -n 150,315p; grep -n "innerHTML\|insertAdjacent\|outerHTML\|document.write\|eval(" src/redwater/web/index.html
5. `Bash` grep -n "def _on_approve\|def _on_reject\|def _on_undo\|def _pending\|class Approve\|class Undo\|class Reject" -A14 src/redwater/core.py | head -120
6. `Bash` make check 2>&1 | tail -15; git status --short
7. `Bash` cat tests/test_web.py && git diff main...HEAD -- tests/test_app.py docs/worklog.md README.md CLAUDE.md
8. `Bash` timeout 60 uv run python - <<'EOF' ⏎ import http.client, json, time, socket ⏎ from redwater.app import App ⏎ from redwater.fakes import FakeClock, FakeLLM, Fake
9. `Write` docs/reviews/P9.md
10. `Bash` git add docs/reviews/P9.md && git commit -q -m "review P9: CHANGES" -- docs/reviews/P9.md && git log --oneline -1 && git status --short

## Final reply

My verdict on P9 is **CHANGES**, written to `docs/reviews/P9.md` and committed on `task/P9-web-ui-transcript` as `review P9: CHANGES`. I ran `make check` myself and it passed: lint and format clean, 433 tests passed (2 skipped), 30 evals passed.

**Blocking problem: any website open in the browser can propose and approve actions.** Binding to 127.0.0.1 keeps the network out, but not other pages in the user's own browser. I ran a real server and sent it a request posing as `http://evil.example`, using a content type that browsers send without asking first:
- A `say` request ("Red Water, add a task to wire money.") was accepted and created a pending action.
- An `approve` request was then accepted, and the task was created.

The server never checks where a request comes from (`Origin`, `Host` or `Content-Type`). Because it doesn't check `Host`, another site could also read the live transcript. That breaks "asks before acting" in practice. The fix is to refuse requests unless they are JSON from the page's own address (127.0.0.1 or localhost), and to add tests for each refusal.

**Other findings in the review:**
- **Bad action ids:** an id like `"3"` or `true` is quietly treated as "the latest pending action", so a click could approve a different action than the one chosen. It should be refused with a 400.
- **Malformed requests:** a non-number `Content-Length` or a body that isn't valid UTF-8 crashes the request handler instead of returning 400. `Content-Length: -1` gets past the 4 KB size cap and leaves the handler waiting forever.
- **Thread-safety:** `snapshot()` reads the meeting's live state from the web server's thread without a lock, so a browser connecting at the wrong moment can hit an error and have to reconnect. The meeting itself isn't affected.
- **Slow browsers:** each browser's message queue has no size limit. A browser that stops reading can't block the meeting, but its queue grows for the rest of the meeting.
- **Missing tests:** nothing checks that approving over HTTP with nothing pending, or with an unknown id, leaves no task created.

**Checked and OK:**
- **No XSS:** all transcript and action text goes onto the page as plain text. The only places that insert HTML use fixed strings.
- **Approval in the core holds:** nothing that wasn't proposed can be executed.
- **A slow or dead browser can't block the meeting:** sending updates to browsers never waits on them.
- **"Stops when interrupted" isn't affected:** the stop happens before any update goes to the browser.
- **History on connect:** a browser that connects mid-meeting gets the earlier messages without losing or repeating any.
