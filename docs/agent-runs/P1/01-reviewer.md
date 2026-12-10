# P1 · run 01 · reviewer

- **When:** 2026-12-10 13:45 IST
- **Model:** claude-opus-5-5
- **Where:** `task/P1-audio-in`
- **Duration:** 118s · **Turns:** 10 · **Cost:** $0.49
- **Outcome:** ok (exit 0)
- **Full trace:** [01-reviewer.jsonl](01-reviewer.jsonl)

## Prompt

> Review task P1 (microphone, voice activity, speech-to-text, ASR benchmark) on branch task/P1-audio-in against main. Acceptance criteria: git show main:docs/tasks.md (section P1, including the 'Added' lines). Context: the lead ran the live mic test and recorded 4 utterances; make asr measured small.en on mps 4/4 calls, 19% WER, 315 ms (see ADR 0007 on the branch). Voice clips are private and not in the repo. Check Pi-friendliness too. Follow your checklist, run make check yourself, write docs/reviews/P1.md and commit only that file.

## What the agent did (9 tool calls)

1. `Bash` git status && git log --oneline main..HEAD && git diff --stat main...HEAD && git show main:docs/tasks.md | sed -n '/P1/,+40p' | head -80
2. `Bash` git diff main...HEAD -- src scripts Makefile .env.example docs
3. `Bash` cat tests/test_audio_in.py tests/test_asr_bench.py; cat .gitignore; git show main:pyproject.toml | head -40; git ls-files reports
4. `Bash` make check 2>&1 | tail -25; cat reports/check-latest.md | head -30
5. `Bash` uv run python -c " ⏎ import ctranslate2, faster_whisper; print(ctranslate2.__version__, faster_whisper.__version__) ⏎ for d in ['cpu','mps','cuda']: ⏎     try: 
6. `Bash` HF_HUB_OFFLINE=1 uv run python -c " ⏎ import numpy as np, time ⏎ from redwater.audio_in import WhisperTranscriber ⏎ t=WhisperTranscriber('small.en', device='mps
7. `Bash` grep -n "asr\|listen.py\|STT" README.md CLAUDE.md | head; cat docs/reviews/README.md; ls docs/reviews
8. `Write` docs/reviews/P1.md
9. `Bash` git add docs/reviews/P1.md && git commit -q -m "review P1: CHANGES" -- docs/reviews/P1.md && git log --oneline -1 && git status --short

## Final reply

**Verdict: CHANGES.** The review is in `docs/reviews/P1.md`, committed on `task/P1-audio-in` as `824ec81`. Only two small fixes block the merge; everything else meets the criteria.

I ran `make check` myself and it passed (89 tests, 18 evals). I also checked the Apple GPU claim directly: `small.en` really runs on the GPU (`mps`) here and does not silently drop back to the CPU, and a 2-second clip took about 260 ms. So the ADR 0007 numbers are believable.

**Must fix before merge:**
1. **Saved voice clips get overwritten.** Each new `listen.py --save` session numbers clips from `utt-01.wav` again and writes over the old ones. `expected.txt` then no longer matches the audio, and `make asr` reports wrong error rates and call counts without any warning. ADR 0007's next step is to add more clips, which is exactly this workflow. Fix: continue numbering after the last existing clip (or refuse to overwrite), and add a test.
2. **New commands are not documented.** `make asr` and `scripts/listen.py --save` are missing from the commands in `CLAUDE.md` and `README.md`.

**Suggestions, not blocking:**
- The `listen.py` help text still says the default model is `base`; it is now `small.en`.
- The worklog and the board say 380 ms; the right figure is 315 ms (380 ms is the hotword run).
- If the Apple GPU can't be used, the fallback to CPU happens silently, so a CPU run would still be labelled as GPU. This was not happening in my check.
- Speech-to-text runs on the same thread as voice detection, so a new "speech started" event can arrive late by up to the transcription time. P4 (barge-in) needs to handle this. The mic code also ignores dropped-audio warnings.
- A few small test gaps (Mac device choice, the CPU fallback, the mic class).

**Pi-friendliness:** fine. There is no macOS-only code: the GPU is only used on Apple Silicon Macs, and everything else uses the CPU. On a Pi, `small.en` will be much slower than on the Mac, which ADR 0007 already says. I suggest running `make asr` on the Pi for P10, and noting that the Pi needs `libportaudio2` installed.

No secrets, voice clips or transcripts are committed. None of the three product rules are affected yet, because P1 doesn't connect to the core.
