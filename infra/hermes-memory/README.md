# hermes-memory — recreate checklist

**Version:** 1.5.0

Ordered steps to stand up the fleet's shared memory service (HermesAgentV5's S2 —
`../../HermesAgentV5/IMPLEMENTATION_PLAN.md`). For *why* this exists rather than the target
architecture's proposed Postgres+pgvector, see that plan's §3.1. This file is the recipe, in the
same shape as `../hermes-broker/README.md`.

## 0. What S2 changed since

`hermes-session-cap-guard.sh` was retired 2026-12-08 — see
`../hermes-session-cap-guard-archive-12-2026/DECOMMISSION_INDEX.md`. It stayed unmodified and
running for exactly as long as this section's title used to say "does not change": the guard
existed only because there was no memory (V4 S11), and it was deliberately left alone until
recall against this service was verified live per the bar in §3, not before.

## 1. Create the vault item

Generate the bearer token **on the node**, inside an unlocked `bw` session, and never let the
value transit a chat session or a file — identical recipe to `hermes-broker`'s own:

```bash
ORG=<org-id>        # bw list organizations --session "$S"
COLL=<collection-id> # bw list collections --session "$S" | look for "Fleet-Service"
TOKEN="$(openssl rand -base64 48 | tr -d '/+=' | head -c 48)"
jq -n --arg org "$ORG" --arg coll "$COLL" --arg pw "$TOKEN" \
  '{organizationId:$org, collectionIds:[$coll], folderId:null, type:1, name:"memory-token",
    favorite:false, login:{username:"memory", password:$pw}}' \
  | bw encode | bw create item --session "$S"
```

Only `spark` needs this token today — `hermes-memory` is Watch-only per target §7.1 (host on the
always-on node). `spark-2` and HomeD13 will need read access to it once S3/S6 give them something
to call this service for; add them to the `Fleet-Service` collection membership then, not now.

## 2. Spark — directory, unit, firewall

The database lives inside the LUKS container. **Create the directory as root and hand it to
`pmoney`** — the container's mount root is root-owned, so the service cannot create it itself
(this is the exact failure mode `hermes-broker`'s own README already documents for
`/mnt/hermes-data/broker`; same fix):

```bash
sudo mkdir -p /mnt/hermes-data/memory
sudo chown -R pmoney:pmoney /mnt/hermes-data/memory
sudo chmod 700 /mnt/hermes-data/memory

sudo cp hermes-memory.service /etc/systemd/system/
sudo ufw allow from 10.129.1.0/24 to any port 8102 comment 'hermes-memory'
sudo systemctl daemon-reload
sudo systemctl enable --now hermes-memory
```

`MEMORY_BIND` is set explicitly to spark's LAN IP (`10.129.1.15`) in the unit, not left at the
code default of `0.0.0.0` — same plane-discipline precedent `hermes-broker.service` already
established, ahead of S4 making it fleet-wide policy.

Because the database is in the LUKS container, this service **will not start after a reboot until
`hermes-unlock.sh` has run**. `RequiresMountsFor=/mnt/hermes-data` makes systemd wait rather than
crash-loop — same behaviour as `hermes-broker.service` and `llama-sintra-core.service`.

**Requires `/opt/hermes/venvs/rag/bin/python3`** (or another interpreter with `sqlite-vec`
installed) — the wrapper's `MEMORY_PYTHON` default. `sqlite_vec` is not stdlib and is not on the
bare system interpreter; invoking it via that venv path is what makes Python find the venv's
`pyvenv.cfg` and site-packages, even though `bin/python3` there is itself a symlink to the system
binary. Confirmed present on **both** spark and spark-2 during S1's verification.

## 3. Verify — the bar V4 S11 set, not a self-report

A fact stored in one session must be recalled in a brand new session with zero shared context,
confirmed by **direct `sqlite3` query against the store** — never by an agent's self-report.
`nano` fabricated exactly this claim twice in V4 S11; this project does not accept "the model says
it worked" as evidence again.

Exercised for real 2026-12-08 as the actual precondition for retiring `hermes-session-cap-guard.sh`
(not just a general smoke test): a unique phrase written via `POST /turns`, recalled by semantic
search alone via `GET /turns/search` in a genuinely separate process, cross-checked against a raw
`sqlite3 SELECT` on the live store on `dgx-spark`. All three agreed — see
`../hermes-session-cap-guard-archive-12-2026/DECOMMISSION_INDEX.md`.

```bash
TOKEN="$(vault-get-secret.sh memory-token password)"

# Session 1: write a turn with a specific, checkable fact.
curl -s -X POST http://127.0.0.1:8102/turns \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"task_id":"verify-s2","agent":"verify","role":"user","raw":"the verification phrase is umbrella-quartz-19"}'

# Session 2: a separate process, zero shared context, recalls by semantic search alone.
curl -s "http://127.0.0.1:8102/turns/search?q=what+is+the+verification+phrase&top_k=3" \
  -H "Authorization: Bearer $TOKEN"

# Independent confirmation: bypass the service entirely, read the file directly.
sqlite3 /mnt/hermes-data/memory/memory.db \
  "SELECT id, task_id, raw FROM turns WHERE raw LIKE '%umbrella-quartz%'"
```

All three must agree before this service is trusted for anything real.

## Embedding long turns

The embed backend (`infra/hermes-rag/start-embed.sh`) runs at `--ctx-size 2048` and rejects any
longer input outright. `embed()` therefore sends only the first `MEMORY_EMBED_MAX_CHARS`
(default 4000) characters of a turn; `raw` is still stored in full. Before this cap, a turn over
2048 tokens (self-repair's whole-file drafts and reviews) came back as a 502 and was never
stored. Check: `python3 infra/hermes-memory/tests/test_embed.py`.

## Embedding happens off the request path (async, 1.7.0)

`POST /turns` inserts the `turns` row and responds `201` immediately; the `embed()` call and the
`vec_turns` insert run afterward on a small background thread pool (`_embed_executor`,
`_embed_and_store()`). `GET /turns` sees a turn the instant the write returns; `GET
/turns/search` lags by roughly one embed-backend round trip (as of 2026-12-08, that backend is
`hermes-embed`'s CPU-only HomeD13 instance — see `../hermes-rag/README.md` §3b — so that round
trip is now ~16s, not sub-second). An embed failure (backend down, timeout, dimension mismatch)
is logged and the turn is left un-embedded rather than ever surfacing as an error to the writer;
there is no HTTP response left by then to carry it on.

Why this exists: before 1.7.0, `/turns` embedded synchronously and held the response open until
the embed call returned. Once the embed backend moved off-Spark the same day, a real write took
~16s — longer than every caller's own default client timeout (15s), which read as "it did not
respond" (`hermes-presenter.py`) or stranded a task mid-flight forever (`hermes-status.py`). Both
callers also got their own 15s→35s timeout bump as an immediate mitigation; this change is the
actual fix, so no caller needs to keep tuning a timeout against this service's latency.

Check: `python3 infra/hermes-memory/tests/test_async_embed.py` (exercises `_embed_and_store()` in
isolation with `embed()`/`connect()` mocked out — the real `connect()` needs the `sqlite_vec`
extension, only present in the fleet's own venv, not in a plain dev checkout).

### A failed embed is counted, not just logged (1.8.0)

`GET /health` carries `embed_backlog`: a count of turns whose embed is known to have failed,
read from a dedicated `embed_failures` table (`turn_id` primary key, `task_id`, `agent`,
`failed_at`, `reason`) written directly by `_embed_and_store()`'s own two except blocks — the
exact two points that already know, for certain, that a given turn's embed failed. Added so a
dead embed backend or a dimension mismatch has some way to surface outside this process, since
1.7.0 moved embedding off the request path and left no HTTP response to carry a failure back on.
It needed no new route: `/health` is already polled unauthenticated by every caller in the fleet.

**The first design caused a live incident, caught and fixed within the same session before being
reported as done.** It computed the count by diffing `turns` against `vec_turns` — `SELECT
COUNT(*) FROM turns t WHERE ... AND NOT EXISTS (SELECT 1 FROM vec_turns v WHERE v.turn_id =
t.id)` — which, against the real ~2.06M-row `turns` table, pegged this (single-threaded) server
at 100%+ CPU for 3m44s and left `/health` itself unresponsive, degrading the whole fleet. Adding
an index and bounding the scan to a 24h window did not fix it: a second live timing test still
hung past 25s. The actual cost is the correlated subquery itself, not the outer row count —
`vec_turns`' declared `INTEGER PRIMARY KEY` does not give `turn_id = ?` a real point-lookup the
way an ordinary rowid table would, so every single correlated check pays close to a full scan of
the virtual table. **Diffing against a sqlite-vec `vec0` table by equality is the wrong shape at
this table's size, independent of how tightly the outer query is bounded.** The `embed_failures`
table sidesteps the whole class of problem: nothing ever has to reconcile against `vec_turns` to
answer "how many failed," because the two places that would ever know are the two places that
write the answer down. Check: the same `test_async_embed.py`, extended to cover both failure
paths writing a row and the count query no longer referencing `turns`/`vec_turns` at all.

## 4. What's still ahead

- `tasks` table exists from S2 on but nothing populates it for real until S3 (Buzz 2.0) and S6
  (`hermes-dispatch`) generate real dispatcher task IDs. Until then `task_id` in `turns` is just
  an opaque grouping key any caller supplies.
- The model registry table (checkpoint hashes, sizes, eval results) is S9's addition, not S2's.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.5.0 | 2026-12-18 | Direct operator report ("System status and health" page's Memory embedding backlog section showing an error): `/health` itself was timing out. Root cause, `hermes-memory.py` 1.8.1: every call site in that file opens the database with `with connect() as conn:`, assuming the `with` block closes the connection on exit — but `sqlite3.Connection.__exit__` only commits/rolls back, never closes, per the stdlib's own docs. Every turn write, embed, search, and status read this service has ever handled leaked one open connection (two fds — the db file and its `-wal`) for the life of the process; caught live on `dgx-spark` at exactly the 1024-fd limit after 8 days of uptime, with the journal showing the exact cascade (`Too many open files` on the embed backend call, then "also failed to record the embed failure itself: unable to open database file"). Fixed at the source — `connect()` now returns a small `_ConnCtx` wrapper that commits-or-rolls-back exactly as before and then closes — rather than touching the ~15 individual call sites. Verified live: fd count dropped from 1024 to single digits on restart and stayed flat across repeated real `POST /turns` writes where it was previously climbing by two per call; `/health` now answers in ~50ms. New test, `tests/test_connect_closes.py`, exercises `_ConnCtx` directly against a real (non-mocked) sqlite connection, including a 200-iteration regression check that no connection stays open past its own `with` block — `test_async_embed.py`'s existing mocks could not have caught this class of bug, since a `MagicMock` has no real file descriptor to leak. Also surfaced, not yet acted on: the live `/health` check during this fix reported `embed_backlog: 47647` — a large pre-existing count, plausibly inflated by the leak-driven outage itself (every embed attempted while the process was starved of file descriptors would have failed and been recorded as a failure); left for a separate look, not investigated further here. |
| 1.4.0 | 2026-12-09 | New "A failed embed is counted, not just logged (1.8.0)" section: `/health`'s `embed_backlog` field, backed by a new `embed_failures` table, after the first design (diffing `turns` against `vec_turns`) caused a live incident this same session — pegged the server's CPU and hung `/health` fleet-wide against the real ~2.06M-row `turns` table, since `vec0`'s declared primary key doesn't give `turn_id` equality a real point-lookup. Full incident account and the corrected design in the new section; found while auditing `hermes-fleetops-ui.py` for stale/missing capabilities (that file's own README, 3.0.0). |
| 1.0.0 | 2026-08-29 | Initial versioned baseline. |
| 1.1.0 | 2026-11-10 | Added "Embedding long turns": `embed()` caps its input at `MEMORY_EMBED_MAX_CHARS` so turns over the embed backend's 2048-token context are stored instead of failing with a 502. |
| 1.2.0 | 2026-12-08 | Direct operator request to retire `hermes-session-cap-guard.sh`: exercised §3's verification bar for real as that retirement's actual precondition (not just a smoke test) and recorded the result; §0/§4 updated from "guard is unmodified and still runs" to retired, past tense. See `../hermes-session-cap-guard-archive-12-2026/DECOMMISSION_INDEX.md`. |
| 1.3.0 | 2026-12-08 | Direct operator request ("fix the other[s] properly") for the root cause behind the same day's `hermes-presenter.py`/`hermes-status.py` incident: `/turns` embedded synchronously, and once the embed backend moved off-Spark earlier that day (`../hermes-rag/README.md` §3b) a real write took ~16s, longer than every caller's 15s default timeout. Added "Embedding happens off the request path (async, 1.7.0)" documenting `hermes-memory.py` 1.7.0's fix: the `turns` row is inserted and `201` returned immediately, with `embed()`+`vec_turns` insert moved onto a background thread pool. New test, `tests/test_async_embed.py`. |
