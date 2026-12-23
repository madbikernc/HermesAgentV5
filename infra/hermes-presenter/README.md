# hermes-presenter — recreate checklist

**Version:** 2.3.0

The fleet's one interactive voice (HermesAgentV5 S7, `../../HermesAgentV5/IMPLEMENTATION_PLAN.md`;
target architecture §6). Owns the Matrix connection so the dispatch pipeline doesn't have to —
target §6.1's argument: keep the latency-critical router/dispatcher out of response formatting,
make personality a config file instead of baked into N agents' prompts.

**This file was stale for three months.** It described only the 1.0.0/S7 scaffold ("builds the
seam, not the voice," no styling pass) while `tools/hermes-presenter.py` grew a real styling
pass, conversation continuity, a websearch fallback, an inline `/help`, bot-sender filtering, and
a room split — none of it reflected here until this rewrite (2026-12-08). The code's own version
header is the authoritative, blow-by-blow changelog; this file is the current-state summary and
recreate checklist. If the two ever disagree, trust the code.

## 1. Matrix account and rooms

`@hermes-presenter:spark`, provisioned per `infra/continuwuity/README.md` §4's recipe (temporarily
flip `allow_registration = true`, register via the config's `registration_token`, flip it back,
restart). Credentials in the `matrix-presenter` vault item (`username` = full user ID, `password`
= access token, `homeserver` field — `http://10.129.1.15:6167`, `continuwuity` on `spark`).

As of 2026-12-08 this account is a member of exactly one room: **Fleet Tools**
(`!xfdlX4lpcEFVahfWVg:spark`), presenter-only, every message dispatched unconditionally — no
mention-gating, nothing else to conflict with. It is deliberately **not** in **Fleet**
(`!9K1P0HdO4NlssVwhZo:spark`) anymore: that room is `@sintra:spark`'s general-conversation gateway
now. The two used to share Fleet; that produced two real, live bugs (a mention-gate that made
plain tool-shaped requests silently miss this presenter entirely, and before that, double
answers to a single plain message) before the rooms were split outright rather than patched with
a third heuristic. See this file's own Revision History and `hermes-presenter.py`'s 1.9.0/1.10.0
changelog entries for the full account.

`KNOWN_FLEET_BOT_SENDERS` (presently `@sintra:spark`, `@amy:spark`, `@fleetops:spark`,
`@hermes-ops-ctl:spark`) is a standing skip-list so that if this account is ever invited into a
room alongside another fleet bot again, that bot's own messages are never mistaken for a human
request. Kept as defense-in-depth even though the room split made the original conflict moot.

## 2. Deploy

```bash
sudo cp hermes-presenter.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now hermes-presenter
```

No inbound port — long-polls Matrix `/sync`, calls Buzz/hermes-memory/the dispatcher outbound
only. No ufw rule.

**`ROUTER_URL` must be set** (this unit carries `Environment="ROUTER_URL=http://10.129.1.14:8080"`,
Spark0's V6/V7 dispatcher — relocated from HomeD13 2026-12-22) or the styling pass (§3 below) silently falls back to raw text on every
reply, forever, with no error visible anywhere a human would look — found live 2026-12-08, missing
from this unit the entire time between the styling pass being built (1.1.0) and that date, because
`style_reply()`'s own fail-open design means a wrong `ROUTER_URL` produces no symptom a user or
operator would ever notice. `hermes-status.service` needs the same URL for its own `modelreport`
source and already had it; this unit didn't. Full narrative in Revision History below.

## 3. Behavior

**Dispatch flow.** `handle_message()` writes the inbound turn to hermes-memory, marks a
`pending:<task_id>` entry in its own `agent_state`, and publishes `{"topic": "dispatch", task_id,
memory_ref}` to Buzz — it never learns or guesses the real specialist. A separate Buzz-topic
classifier (`hermes-dispatch.py`; the V6 migration ported the live copy to `homed13`, the
`dgx-spark` copy is an old, disabled leftover) decides the real topic and re-publishes; the actual
specialist (`hermes-status.py`, `hermes-retrieve.py`, `hermes-code.py`, etc.) claims it from there
and eventually writes a terminal task state. `check_outstanding()` polls `GET
/state/presenter` every `POLL_SECONDS` and acts on whichever task's state it finds:

| `tasks.state` | What happens |
|---|---|
| `done` | The specialist's last turn, styled (see below), delivered to the room. |
| `no-match` | `hermes-retrieve.py`'s own "nothing grounded" signal — offers an internet-search fallback (see below) instead of a plain miss. |
| `error` | The specialist's own failure message, delivered verbatim, never styled — "failures escalate verbatim," never silence. |
| `error-no-content` | The task record existed with nothing to act on (an internal bookkeeping failure, not a user-facing one) — a plain honest notice. |
| `blocked` | **Dead as of 2026-12-06** — the message text ("rejected by the fleet's screening layer") refers to HermesGuard, removed fleet-wide that date (`CLAUDE.md` 1.6.0). Nothing in the current pipeline ever writes this state; the branch is unreachable, not yet removed. |
| *(no terminal state within `TASK_TIMEOUT_SECONDS`, 300s default; `PROBE_TASK_TIMEOUT_SECONDS`, 2100s, for `topic == "probe"`)* | A plain "no specialist has completed this request yet" notice — the generic, last-resort fallback, not a real answer. If you see this in practice, something upstream is stuck or slow enough to investigate, not evidence of a bug here. |
| *(topic becomes known, not yet acked)* | `ACK_MESSAGE_TEMPLATE` ("Got it — routing this to {topic}."), sent once per task, skipped entirely if the task resolves before the next poll. |

**Conversation continuity.** Every message belongs to a `conv_id` (`hermes-memory.py`'s
`turns.conv_id`), resolved once per inbound message in `resolve_conversation()` and reused by
every specialist's own history read. Three resets, each a fresh `conv_id` with an explicit
notice sent first: an explicit control phrase (`NEW_CONVERSATION_PHRASES`), `IDLE_TIMEOUT_SECONDS`
(1 hour default) of inactivity, or `MAX_CONV_TURNS`/`MAX_CONV_CHARS` overflow (40 turns / 16000
chars default).

**Control phrases**, matched deterministically (exact text after strip/lower/punctuation-strip,
never a model call — "doesn't need to be smart, needs to be right"):
- `new conversation`, `!new`, `start over`, `reset conversation` — starts fresh immediately.
- `!help`, `help` — sends the fixed `HELP_MESSAGE` capability summary; checked first, before even
  the websearch-offer lookup, so asking for help never consumes a pending offer.
- `!` not `/`: Matrix clients (Element included) intercept a leading `/` as their own client-side
  command syntax before it ever reaches this process — confirmed live when `/help` opened
  Element's own app help instead. `!` is this fleet's command-escape convention everywhere now.

**Websearch fallback.** When `hermes-retrieve.py` reports `no-match`, `check_outstanding()` sends
`WEBSEARCH_OFFER_MESSAGE` and stashes the original `task_id`/`memory_ref` under a per-room
`websearch-offer:*` key. The next message is checked against `WEBSEARCH_YES_PHRASES`/
`WEBSEARCH_NO_PHRASES` (same deterministic matching) before anything else in `handle_message()`;
a "yes" resumes the *same* `task_id` on Buzz topic `websearch` (bypassing the classifier
entirely — this path is reachable only through this explicit offer/confirm exchange), a "no"
sends `WEBSEARCH_DECLINE_MESSAGE`, anything else clears the offer and falls through to normal
handling rather than guessing.

**Styling pass.** `style_reply()` is a light, non-persona restyle of chat-shaped success replies
only — `check_outstanding()`'s `done` branch, nowhere else. `should_style()`/`looks_technical()`
skip it (passthrough) for code fences, stack traces, JSON, multi-line timestamped log output, or
anything over `STYLE_MAX_CHARS`; only short, prose-shaped replies reach a model call at all. Calls
`STYLE_MODEL` ("dispatch" — the only always-resident, confirmed-stock role; `author` is
abliterated live, `observer` is cross-node) through `{ROUTER_URL}/v1/chat/completions`.
`STYLE_SYSTEM_PROMPT` forbids omitting/softening a fact, inventing certainty, or resolving an
ambiguity the source left open. Never raises, never blocks delivery: any exception, timeout, or
malformed response falls straight back to the original raw text. Does not write the styled text
back to hermes-memory — `/turns` is insert-only and dispatch already reads `raw`, so nothing
downstream needs it.

**The insulation contract** (target §6.2) this all stays inside: inbound text is never paraphrased
before it reaches hermes-memory/Buzz; this process tags *which* conversation a message belongs to
but never re-derives *what was said*; it never asks a clarifying question in-character (the
websearch yes/no is a scoped, fixed exception, not free-form routing); failures always escalate
verbatim, never silently softened or invented.

## 4. Config

All from the environment, injected by `hermes-presenter-wrapper.sh` (fetches Matrix/Buzz/memory
credentials from Vaultwarden, execs this). Full rationale for each lives in the code's own header;
summarized here:

| Var | Default | Notes |
|---|---|---|
| `MATRIX_HOMESERVER`, `MATRIX_USER_ID`, `MATRIX_ACCESS_TOKEN` | from `matrix-presenter` vault item | required |
| `BUZZ_URL`/`BUZZ_TOKEN`, `MEMORY_URL`/`MEMORY_TOKEN` | `http://<spark>:8101`/`:8102` | required |
| `SYNC_STATE_FILE` | `~/.hermes/presenter/sync-token` | |
| `POLL_SECONDS` | `5` | how often outstanding tasks are checked |
| `TASK_TIMEOUT_SECONDS` / `PROBE_TASK_TIMEOUT_SECONDS` | `300` / `2100` | generic vs. `probe`-topic fallback window |
| `CAD_ENABLED` / `CAD_TASK_TIMEOUT_SECONDS` | `0` / `4800` | CAD previews and `/help` entry; window for a task in state `designing` |
| `BROKER_URL`/`BROKER_TOKEN` | `http://<spark>:8100` | only used, and only fetched, with `CAD_ENABLED=1` |
| `DEBUG_ATTRIBUTION` | `0` | `1` prefixes replies with `[dispatch→<topic>] ` |
| `ROUTER_URL` | `http://127.0.0.1:8080` (**stale — see §2 above, override it**) | the live V6/V7 dispatcher: `http://10.129.1.14:8080` (Spark0, since 2026-12-22) |
| `STYLE_ENABLED` | `1` | `0` disables styling entirely, instant rollback |
| `STYLE_MODEL` | `dispatch` | must stay a confirmed-stock role |
| `STYLE_TIMEOUT_SECONDS` / `STYLE_MIN_LEN` / `STYLE_MAX_CHARS` | `25` / `40` / `4000` | |
| `ACK_ENABLED` / `ACK_MESSAGE_TEMPLATE` | `1` / `"Got it — routing this to {topic}."` | |
| `IDLE_TIMEOUT_SECONDS` / `MAX_CONV_TURNS` / `MAX_CONV_CHARS` | `3600` / `40` / `16000` | |
| `NEW_CONVERSATION_PHRASES`, `HELP_PHRASES`, `WEBSEARCH_*_PHRASES`/`*_MESSAGE` | see code | comma-separated phrase lists, all deterministic matching |

## 5. Verify

With a real specialist already staffed (true today, unlike at S7): invite the account to a room,
send a real request, confirm the ack, the real reply, and — if it's chat-shaped — that it reads
lightly restyled rather than coming back verbatim (compare against `STYLE_ENABLED=0`, or check the
journal for `styling call failed` to catch a `ROUTER_URL` regression specifically).

To verify the mechanism in isolation, without a live specialist:

```bash
# 1. Invite @hermes-presenter:spark to a room, send it any text message, let it dispatch.
# 2. Find the task_id it created (its own log line names it).
MT="$(vault-get-secret.sh memory-token password)"
curl -s -X POST http://10.129.1.15:8102/turns -H "Authorization: Bearer $MT" \
  -H 'Content-Type: application/json' \
  -d '{"task_id":"<task_id>","agent":"code","role":"assistant","raw":"raw result","presented":"styled result"}'
curl -s -X POST http://10.129.1.15:8102/tasks -H "Authorization: Bearer $MT" \
  -H 'Content-Type: application/json' -d '{"id":"<task_id>","agent":"code","state":"done"}'
# 3. Within POLL_SECONDS, the presenter posts the reply back into the room.
```

## 6. Known gaps

- The `blocked` branch in `check_outstanding()` is dead code (§3 table above) — harmless, but a
  future reader shouldn't assume it's reachable.
- `agent_state` entries this process writes (`pending:<task_id>`) are never deleted, only marked
  `delivered` — harmless clutter, not yet worth pruning.
- This file goes stale again the moment a `hermes-presenter.py` change isn't mirrored here. Check
  the code's own version header against this file's own version before trusting either in
  isolation.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-08-29 | Initial version — S7: `hermes-presenter.py` built and deployed, Matrix account provisioned, verified end to end with a manually-completed task. |
| 1.1.0 | 2026-12-08 | Found live while reviewing a round of user test messages in the new "Fleet Tools" room: this unit had no `ROUTER_URL` override, so `style_reply()`'s styling pass had been silently failing against the retired V5 router's old address and falling back to raw text since the V6 migration, unnoticed because the fallback is fail-open by design. Added `Environment="ROUTER_URL=http://10.129.1.16:8080"`, matching `hermes-status.service`'s already-correct override for the same real dispatcher endpoint. Deployed and restarted live on `dgx-spark`; the endpoint itself verified directly with a real chat-completion request. |
| 2.0.0 | 2026-12-08 | Direct operator request ("update the hermes-presenter README") — full rewrite. This file had tracked only the 1.0.0/S7 scaffold for three months while the code grew a styling pass, conversation continuity, a websearch fallback, `/help`, bot-sender filtering, and the Fleet/Fleet Tools room split, none of it reflected here. Rewritten against the code's own version header (the authoritative source) rather than assumption: rooms/accounts, the full dispatch-to-delivery flow including every `check_outstanding()` terminal state (and the `blocked` branch's dead-code status, confirmed live — nothing on `dgx-spark` or `homed13` writes that state anymore since HermesGuard's removal), conversation continuity, control phrases, the websearch fallback, the styling pass and its insulation contract, a condensed config table, and updated verify steps reflecting that real specialists are staffed today. Also corrected a wrong assumption surfaced while writing this: `hermes-dispatch.py`'s Buzz-topic classifier is not dead — the `dgx-spark` copy is a disabled leftover, but a live copy was ported to `homed13` as part of the V6 migration and is what actually classifies every message presenter dispatches today. |
| 2.1.0 | 2026-12-22 | Dispatcher relocated from HomeD13 to Spark0, direct operator instruction — this unit's `ROUTER_URL` override corrected from `http://10.129.1.16:8080` to `http://10.129.1.14:8080`; §2 and the config table updated to match. Full account in `CLAUDE.md`'s entry for this date. Note the `hermes-dispatch.py` classifier correction in the row above is unaffected — that's `homed13`'s own copy serving a different topic, not touched by this move. |
| 2.2.0 | 2026-12-22 | `hermes-presenter.py` 1.12.0: with `CAD_ENABLED=1` it posts a finished CAD part's preview in the room that asked, and needs `broker-token`. Tasks in state `designing` get `CAD_TASK_TIMEOUT_SECONDS`, and replies containing a `\\server\share` path are not restyled. Setup: `infra/hermes-cad/README.md`. |
| 2.3.0 | 2026-12-22 | `hermes-presenter.py` 1.13.0, direct operator request, fleet-wide role-naming honesty pass: the `/help` "Rigorous code review" bullet (advertising the now-retired dual-coder-review workflow, `infra/hermes-dualcoder-archive-12-2026/`) removed. This README's own `STYLE_MODEL` discussion corrected to match — `super`/`muse` named as the abliterated/cross-node roles to avoid was already stale (muse had been stock since 2026-10-27, and `super` itself is retired); now reads `author` (abliterated) / `observer` (cross-node), the roles that actually inherited those properties. |
