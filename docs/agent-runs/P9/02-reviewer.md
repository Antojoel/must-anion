# P9 · run 02 · reviewer

- **When:** 2026-12-10 16:42 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P9-web-ui-transcript`
- **Duration:** 97s · **Turns:** 11 · **Cost:** $0.49
- **Outcome:** ok (exit 0)
- **Full trace:** [02-reviewer.jsonl](02-reviewer.jsonl)

## Prompt

> Re-review task P9. The lead addressed your findings in the latest commit on the branch. Re-run your cross-site attack (evil Origin, text/plain and form posts, wrong Host for GET / and /events), the bad-id, malformed-length and UTF-8 cases, check the snapshot and queue fixes, run make check yourself, add a '## Re-review' section with a new verdict line, and commit only your review file.

## What the agent did (10 tool calls)

1. `Bash` git log --oneline main..HEAD && cat docs/reviews/P9.md && git show --stat HEAD && grep -n "P9" docs/tasks.md
2. `Bash` git show HEAD -- src/ docs/decisions/ && cat src/redwater/web.py
3. `Bash` git show HEAD -- tests/
4. `Bash` sed -n 150,300p src/redwater/app.py && grep -n "snapshot\|latest_snapshot" -r src/ && grep -n "def served" -A15 tests/test_web.py && cat src/redwater/web/index.
5. `Bash` make check 2>&1 | tail -15
6. `Bash` mkdir -p /tmp/p9rr && cat > /tmp/p9rr/attack.py <<'EOF' ⏎ import http.client, json, time, socket, sys ⏎ from redwater.app import App ⏎ from redwater.web import 
7. `Bash` cat > /tmp/p9rr/attack.py <<'EOF' ⏎ import http.client, json, time, socket ⏎ from redwater.app import App ⏎ from redwater.web import WebUI ⏎ from redwater.fakes
8. `Bash` grep -n "port" src/redwater/__main__.py | head; git status --short; ls docs/reviews/
9. `Bash` grep -n "\-\-port\|WebUI(" src/redwater/__main__.py; tail -20 docs/reviews/README.md
10. `Bash` cat >> docs/reviews/P9.md <<'EOF' ⏎  ⏎ ## Re-review ⏎  ⏎ - **Verdict:** APPROVE ⏎ - **Reviewer:** reviewer agent (Opus) ⏎ - **Date:** 2026-12-10 ⏎ - **Branch:**

## Final reply

**Verdict: APPROVE.** I added the re-review section to `docs/reviews/P9.md` and committed only that file on the task branch (`77e5575`). The last verdict line in the file is now APPROVE, which is what the merge script reads.

I ran `make check` myself and it passed: lint and format clean, 445 tests passed (2 skipped), 30 evals passed.

**What I re-tested:** I ran raw HTTP requests against a live server, so I could set every header myself.
- **Cross-site attack:** the original attack (a foreign site, a foreign Host, `text/plain`) is refused with 403. Form posts and other content types get 415.
- **Wrong Host:** requests for the page (`/` and `/index.html`) and for the live feed (`/events`) are refused with 403.
- **Preflight:** a browser's preflight check gets no CORS answer, so another site cannot send a JSON command.
- **Bad ids:** `"3"`, `true` and `3.0` get 400 instead of approving the latest action.
- **Malformed `Content-Length`:** `abc`, missing, `-1` and oversized values get 411 or 413, and nothing hangs.
- **Bad UTF-8:** a body that is not valid UTF-8 gets 400.
- **Result:** after all of these requests, no action was proposed and no task was added.
- **Snapshot fix:** the snapshot is now built only on the core thread, and the web thread reads a ready-made copy, so the race is gone.
- **Queue fix:** each browser's queue now has a limit, and a browser that stops reading is dropped without blocking the meeting.

**Four small issues remain.** None of them breaks the three product rules, so I suggest one follow-up task:
1. **Deep nesting still crashes the handler.** Deeply nested JSON under 4 KB still crashes the request with an error trace (`RecursionError` is not caught). Another site cannot reach this because the command must be JSON from this page, and the meeting keeps running.
2. **A dropped browser can show a frozen page.** After it is dropped, it gets only keep-alive pings and never reconnects. Because the core only acts on pending actions, a stale approval card can't approve the wrong thing, but the person may be looking at an old screen.
3. **`--port 0` locks everyone out.** The server never records the port it actually got, so every request gets 403.
4. **The content-type check is case-sensitive.** `Application/JSON` is refused, though media types should be case-insensitive. Security is not affected.

You can merge when ready; I don't merge.
