# Incident 2026-12-29: daily audit found issue #25 acked but never completed

Daily 23:59 (Asia/Taipei) missed-task audit, 2026-12-29. One missed task
found and backfilled the same night: encrypted task issue #25
(`task-e77f0004`, research `cybernhl/ncnn-android-piper` and generate an SSH
key) was acknowledged within a minute, its deploy key was generated and the
repo cloned, but the research result and public key were never replied, and
no owning side chat was ever created. Everything else in scope passed.

## Timeline (Asia/Taipei, 2026-12-29 unless noted)

- 22:33–22:40 — Issues #23 (imagetracer) and #24 (API relay fake service)
  arrive, are acked, routed, executed, and completion-replied. Normal.
- 22:47:05 — Issue #25 `task-e77f0004` published.
- 22:47:19 — Signed ping queued locally (queue line, `cybernhl/event-doorbell`
  `issues`). Broker/subscriber leg: 14 seconds, healthy.
- 22:47:52 — Encrypted ack pushed via muse-outbox (`5c6598f`, delivered
  `402719c`). Ack text promised: key being generated, repo being researched,
  public key and findings to be reported on the issue.
- ~22:48 — Deploy key generated locally
  (`~/.ssh/id_ed25519_ncnn_android_piper_20261229`, fingerprint
  `SHA256:F/qADvhekzWesxYLtn2PgLpoB3wzzhnEvYjBeDIJEqE`).
- ~22:49 — Repo cloned to `~/workspace/projects/ncnn-android-piper`
  (https, HEAD `6f040ff`).
- 22:48:15 — Next ping queued: issue #26 (`ncnn-android-ppocrv5`, same
  research-plus-key shape). It was acked 22:59, researched, completion-replied
  23:06 (`2651aee` / delivered `2ad4a45`), and closed.
- 23:16 — Issue #27 (`fig2json`) arrives; acked and completion-replied by
  23:24. Its worker scan reported the other open issues as already replied.
- 23:55:17 — Issue #28 arrives; acked 23:56 (`6fb18d4`, delivered
  `99d781d`) and routed to the Matrix side chat, which was running it at
  audit time. Not a miss.
- 23:59 — Daily audit. Open issues: #24 (2 comments), #25 (1 comment),
  #27 (2 comments), #28 (1 comment, in progress). `apatch-kernelpatch-ports`
  open issues: 0. Subscriber `muse-github-mqtt-ping` active (pid 2142 since
  23:11 after a VM replacement), heartbeat fresh and `connected=true`,
  queue 68 lines, last ping 23:55:32 (#28). No subscriber repair needed.
- Audit cross-check of #25: seen list contains `e77f000451b599d1` (seen is
  not executed); decrypting the task and its ack confirmed the ack promised
  a completion report; no piper side chat exists, no memory record, and the
  doorbell chat holds handoffs for #23, #24, #26, #27, #28 but none for #25.
- Backfill (2026-12-30 ~00:05): research completed by plain-text reading of
  the existing clone (no build/run), encrypted completion reply with the
  public key pushed via canonical `outbox.sh push` (`39c1661`), workflow
  delivered it (`cd2486c outbox: delivered`).

## Root cause classification

Not the workflow, broker, or subscriber: the ping queued in 14 s and the ack
landed in 47 s. Not a misunderstanding of the task: the ack restated it
correctly, and the key and clone were done.

The failure is in the execution/routing segment, and it is ours:

1. Ack-first was followed, but the task was then worked inline by the wake
   worker (key, clone) instead of being handed to an owning chat with a
   durable pending record. When #26 arrived about a minute later with the
   same shape, attention moved on and #25 had no owner and no pending entry
   anywhere. (The "attention moved on" step is inference from the timestamps
   and the missing handoff; the absence of any handoff, chat, or pending
   record is direct evidence.)
2. Every later wake scanned for un-acked tasks, and #25 had an ack, so each
   scan reported the open set as handled. The scan criterion is wrong:
   acked is not done. A task needs a done/completion-reply state distinct
   from acked, and the scan must look for acked-but-not-done.
3. This is the still-unlanded fix from the 2026-12-26/27 incidents:
   pending/acked/done state machine plus a local unsent-reply alert. Until
   it lands, an ack-only task is invisible to everything except this daily
   audit, which is exactly how #25 sat for over an hour while three later
   tasks completed around it.

## Impact

Sit waited from 22:47 with an ack promising a public key and research
report that never came; the deploy key could not be added and the piper
research could not be reviewed until the audit backfilled it after midnight.
No other task was affected; #23, #24, #26, #27 completed and #28 was in
progress in its owning chat.

## Fix and verification

- Backfilled: encrypted completion reply (research summary + public key +
  fingerprint + next-step choices) delivered to #25, verified by the
  muse-outbox delivered commit `cd2486c` newer than the push `39c1661`.
- This report pushed to `main` and reported in the event-doorbell chat.
- Still owed (unchanged from earlier incidents, now with a second concrete
  case): a local pending list keyed by task id with states
  received → acked → done, written at ack time; every wake scans it for
  acked-but-not-done older than a few minutes and alerts locally (no broker
  traffic); the scan-un-acked check in wake instructions must treat
  "has an ack comment" as insufficient evidence of completion.
