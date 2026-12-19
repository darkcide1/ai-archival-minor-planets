> **Historical snapshot.** Written 1–2 December 2026; numbers and statuses are as of that date and some are superseded. Current state: [`../../STATUS.md`](../../STATUS.md).

# How the AI sessions are organised

One person directs the project. He writes in Russian, often by voice from a phone. The work is done by many parallel **Claude Code** sessions on two machines, with a few shell-script watchdogs and a local dashboard. This note describes the structure. It does not reproduce the project's internal rule files.

## Roles

| Role | Who | What it does |
|---|---|---|
| **Researcher** | the human | Sets goals and priorities ("TNOs first, Planet Nine second"; "fields nobody has searched and Rubin will not reach soon"), approves every outside contact and every deletion, and asks for audits. |
| **Architect** (main chat) | one Claude session at a time, usually Fable 5.2; nine successive architects by 2 Dec 2026 | Turns goals into plans and rules, writes rules into the log before counting, starts executor sessions with written briefs, **re-computes the numbers executors report** instead of relaying them, keeps the queue full, and reports to the human in short messages. |
| **Executors** | Claude sessions, mostly Opus 5.5, named by task (e.g. *verify*, *tno-hunt*, *deep-search*, *scout*, *crowded-field*, *cfht*, *second-night*) | Do one task from a brief: write code, run it, write results and state into files, and report only when a stage ends, something breaks, or a decision is needed. |
| **Independent re-checkers** | separate executor sessions | Re-check a claim, often with separately written code, before it counts. Red-team reviews and fact-checks of outgoing letters are in this group. |
| **Keepers / watchdogs** | shell scripts, no model calls | A GPU-queue keeper (every 10 min: restarts the queue runner if it died, refills it from a ranked work list); watchers for memory, disk space, USB-disk events, stuck jobs and failed runs; a file-inbox watcher, because messages between sessions were sometimes not delivered. |
| **Load guard** | a script that may call a small model (≤ 10 calls per day) | Notices a falling queue or a stuck linking job and raises it. |
| **Dashboard** | a local web page plus a command-line tool (`code/dashboard/dash.py`) | One place where the human sees tasks, progress, goals and the decisions waiting for him, without reading chats. |

## Mechanisms that turned out to matter

**Files, not chat, carry state.** Every session writes results and state into files. A session that approaches its context limit (set by the human at 400 000 tokens) writes a hand-over file. The next session starts from that file plus the rule log, not from chat history. Journal lines are limited to 300 characters, with details in separate files.

**One rule log for everyone.** All sessions write thresholds and rules into the same dated log before counting (see `rules_changelog_excerpt.md`). The newer engine enforces this in code for its own rule files.

**Token economy.** Executors send the architect a message of at most about 15 lines (numbers plus a file path) only when a stage ends, something fails, or a decision is needed. Big files are read with grep, head and tail. Sub-agents are started only when needed. This was introduced after the weekly usage limit reached 94 % on day 4.

**The dashboard as the shared surface.** Each heavy task is registered with one command, giving a title, *why* it runs, *what it may give*, the machine, and a progress sensor: a shell command, a log regex, a file count, or manual. The page computes percent, rate and time left without spending tokens. Tasks expected to run longer than about 3 hours also get a "useful output" sensor with minimum-yield and maximum-failure thresholds, so a run that produces nothing is noticed early. Decisions waiting for the human are listed with a priority and a recommendation.

**One queue, two machines.** The GPU laptop runs a job queue that admits a job only when free RAM exceeds a reserve plus the job's declared need. The Mac takes linking and orbit fitting. On re-prioritisation, running long jobs are not interrupted; only the order of queued jobs changes.

**Hard boundaries.** Nothing goes to the MPC, its endorsement group or any person without the human's explicit "yes". Positions, epochs and orbits of unpublished objects are never sent to any external service: identification checks run locally on downloaded MPC files and catalogues. Sessions create no accounts and enter no passwords. Data that may be reused are moved to the 8 TB disk with md5 verification rather than deleted, and originals are removed only after verification and the human's "yes".

## What went wrong in the organisation itself

- **Messages between sessions were silently lost for hours.** A file inbox with a background watcher was added as a backup.
- **Executors started from a phone asked for permission at every step.** Executors are now started from the architect's session instead.
- **Claims were relayed without being checked.** Twice, an architect passed on a claim (about a catalogue and about plan yields) that later proved wrong. The rule became: ask what a claim rests on, and mark it "not verified" until it is checked.
- **An unmeasured diagnosis.** "The VPN is slow" cost hours (defect 17, made by the human). The rule became: measure before concluding.

## Scale

Measured from local session logs on the Mac, deduplicated by message id. This is a lower bound: sessions on the other machine, on the phone and in the cloud are not included.

| Model | Model messages | Output tokens |
|---|---|---|
| Opus 5.5 | 28 204 | 22.6 M |
| Fable 5.2 | 6 647 | 9.1 M |
| Sonnet 5.5 | 354 | 0.36 M |
| Haiku | 94 | 0.18 M |
| **Total** | **35 299** | **32.2 M** |

Period: 21 Nov 17:45 – 3 Dec 07:14 UTC (11.6 days), in 81 sessions. Human messages: about 540 (an estimate, including voice transcripts). At list API prices this would be roughly 3 600 USD; the researcher actually used a flat-rate subscription.

## Outside actions to date (2 Dec 2026)

- 22 Nov: endorsement request to the MPC's SARC group for stacked DECam astrometry (station W84). No reply yet.
- 1 Dec: one identification submitted to the MPC (2026 EZ132). Receipt was acknowledged, and it is under manual review.
- Letters to archive help desks (NOIRLab, CADC) asking how to download faster.
