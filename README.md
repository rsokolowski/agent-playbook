# agent-playbook

How I build [Umiesz](https://umiesz.com) with agents doing most of the work, mostly without me watching.

Umiesz is an adaptive learning platform for Polish primary-school children (klasy 1–8). It is live and in early launch: tens of registered families, most of them organic, daily active users, and 500+ Google Search clicks per 28 days.

The user numbers are small. The engineering throughput is not, and this repo is about the process that produces it.

I am the sole founder and the only full-time engineer. A volunteer contributor joined in November 2026. Almost all of the code, content, art, audio and tests were written by agents (Claude Code with Opus, plus GLM for specified implementation work). I orchestrate, rule on decisions, and review what only a human can judge.

## The thesis

> Mostly-unattended development requires understanding what agents and models are good at and what requires human judgement. That line is constantly moving, so continuous re-evaluation is required.

The process and its constant refinement are the point. Nothing here is a fixed recipe. Each rule was set by a measurement, and many have since been loosened, tightened or reversed by the next one.

The line moved in both directions:

- **Toward agents.** Human approval of agent QA passes was dropped after 1,818 approvals against 2 "needs work".
- **Toward agents.** Audio stopped needing a human ear, except on clips the Whisper check flags.
- **Toward me.** When I failed 7 of 14 generated scenes that the agents' own check had passed, picture inspection got stricter and I went back to choosing among candidates.

The full timeline is in [docs/01-the-line-moves.md](docs/01-the-line-moves.md).

## The numbers

All numbers come from the private repo and its GitHub project as of early December 2026.

| | |
|---|---|
| Commits | ~6,300 since July 2025; ~3,400 of them from agent accounts |
| Merged PRs | 4,150+; about 790 in the last 30 days |
| Issues closed | 1,700+ (feedback, QA rework, CI failures, follow-ups) |
| Pictures | ~2,600 specified on self-hosted Qwen-Image since September (7,700 takes in 199 agent-written batches), after ~1,900 on Recraft and Gemini; every new picture since 2026-10-13 |
| Rulings | 1,444 files in `docs/decisions/`: my decisions, written so agents can find them; 599 of them came from decision pages |
| Unattended loops | issue agent (every 2 min), QA validator (every 10 min), usage review over anonymised usage data, memory compaction |
| Course content | Work in progress: 22 courses across klasy 1–7 (maths, Polish, science, history, physics) at different stages, from live to in development; not every grade or subject is covered yet. Each course goes through generators, a 12,000-line validator, AI text layers with a separate reviewer, child-persona QA walks and a human review panel |

## Principles

1. **My attention is the scarcest resource.** Machines vouch for everything they can. I am the last step, aimed only at what they cannot judge. The audio design says it directly: "a transcriber artefact must never consume it" ([docs/03-audio.md](docs/03-audio.md)).
2. **Every move of the line is backed by a measurement, and re-measured when the models change.** Model routing comes from replayed repo tasks with hidden tests and blind judges, not from impressions. A local Qwen was tested the same way and kept only as a pre-filter. When GLM-5.4 shipped I re-ran the same evaluation, and the routing changed ([examples/03](examples/03-external-coding-models-evaluation.excerpt.md)).
3. **Human judgement becomes an artifact.** A ruling left in a chat gets asked again. So every decision I make becomes a searchable file, and every picture I reject becomes a lesson in the image skill. The error categories in the review panel were mined from 1,500 past fixes.
4. **The line moves both ways.** Automation that keeps passing gets more trust. Automation that misses gets a stricter check, or a human again.
5. **Enforce with checks, not prose.** Only agents read this repo, so a rule an agent might forget becomes a hook, a test or a CI gate. The instruction file shrinks to a pointer ([examples/02](examples/02-bash_guard.excerpt.py)).
6. **Agents deliver to "merged"; gates deliver to production.** Agents push, open PRs, fix red CI and conflicts, and land their own work, but no model holds deploy rights. Production promotes itself every 15 minutes through a deterministic, fail-closed promoter: staging smoke green, every QA item approved, rollback drill passed. A fix can go from an issue to production with no human step ([docs/06](docs/06-unattended-loops-and-gates.md)).
7. **Every loop has a budget, and every memory has a size limit.** Unattended agents have caps on runs, items and wall-clock time. Their memory files have soft and hard byte budgets, with compaction cycles in between.

## Map of this repo

| Path | What it covers |
|---|---|
| [docs/01-the-line-moves.md](docs/01-the-line-moves.md) | The thesis and a dated timeline of tasks moving between me and agents, each with the evidence that triggered it |
| [docs/02-images.md](docs/02-images.md) | Case study: from Recraft and Gemini to self-hosted Qwen-Image, a lessons log that grows from my rejections, and my pick at the end |
| [docs/03-audio.md](docs/03-audio.md) | Case study: ElevenLabs TTS with a Whisper round-trip check, and how the human gate shrank to "mismatches only" |
| [docs/04-content-and-review.md](docs/04-content-and-review.md) | Case study: the verification layers for exercise content, and the admin review panel built for fast human judgement |
| [docs/05-operating-model.md](docs/05-operating-model.md) | How a day of work runs: the CLAUDE.md contract, rulings and decision pages, Opus and GLM lanes, evaluations that set routing, agents landing their own PRs |
| [docs/06-unattended-loops-and-gates.md](docs/06-unattended-loops-and-gates.md) | The issue agent, the QA validator, memory budgets, release gates and guardrails |
| [examples/](examples/) | Twelve examples (24 files) from the private repo, most of them excerpts, with hostnames, paths and logins redacted. [examples/README.md](examples/README.md) says why each one is there |

## What the examples are

They are taken from the private repo's main branch with only redactions and cuts, not rewritten for presentation. Most are excerpts. They are dense on purpose: they are written for agents, which read them whole at the start of a session or cycle.

Internal hostnames, IPs, server paths, bucket names and logins are replaced with `<placeholders>`. Where a file is an excerpt, its first line says what was cut.

## Related

[coach-agent](https://github.com/rsokolowski/coach-agent): a hand-built tool-calling agent (an AI fitness coach) with durable turns, memory compaction, multi-provider model routing with documented model-selection case studies, spend kill switches and a simulated-user eval harness. Runnable locally in mock mode.

## Access

The code is private. I'm happy to walk through it or to grant read access on request.

Contact: GitHub [github.com/rsokolowski](https://github.com/rsokolowski).

## License

MIT, see [LICENSE](LICENSE). The examples are published as illustrations of the process.
