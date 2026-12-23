# hermes-artex — recreate checklist

**Version:** 1.1.0

A fully isolated trial deployment of [ARTEX](https://github.com/kid0114/artex-en) (AI-driven
autonomous penetration testing, Go + Next.js + Postgres — an English translation of
`Autumn-27/ARTEX`), per `../../../ARTEX-sandboxed-trial-runbook.md` (the original planning doc, at
the GitHub root, marked executed as of this deploy) and `HermesAgentV7/IMPLEMENTATION_PLAN.md`
§2.3/§4 item 6 (initial Artex host is HomeNUC, direct operator instruction 2026-12-20). Backend:
the live Firmament/Hermes fleet dispatcher (`polymath` role — GLM-5.3-Flash TP2, dual-Spark),
not a cloud LLM API. The upstream author's own terms restrict this tool to "personal study, source
code research and local technical validation" against no real online target — a fully isolated
network with OWASP Juice Shop as the only in-scope asset satisfies that framing structurally, not
just as a safety precaution.

## 1. Host and network

**HomeNUC** (`10.129.1.11`), not HomeD13 — resolved by direct operator instruction, since Artex
needs no GPU of its own (it only calls out to an LLM backend) and HomeD13's real competing demand
would have been CPU/attention from the dispatcher it already hosted, not GPU contention (§2.3 of
the V7 plan corrects an earlier draft that assumed otherwise). HomeNUC's own CPU (Celeron 3865U, 2
cores, 1.8 GHz, no hyperthreading) is thin for the build — budget real wall-clock time for the
frontend/Go/Docker build steps below, not a blocker, just slow.

All three trial containers (artex, postgres, juice-shop) run **only** on a dedicated, `--internal`
Docker network — Docker's own flag denies any default route out, verified live (a probe container's
own routing table has no WAN route at all; a direct request to `8.8.8.8` fails inside the kernel,
never reaches the wire):

```bash
sudo docker network create --internal --subnet=172.19.0.0/16 --gateway=172.19.0.1 artex-trial-net
```

`--subnet` must be explicit — a network Docker auto-assigns a subnet to (plain `docker network
create --internal name`, no `--subnet`) is not "user configured" in Docker's own eyes, and compose's
static `ipv4_address` assignment (used below, so the host-side relays have a stable target) fails
outright against it ("user specified IP address is supported only when connecting to networks with
user configured subnets") — found live, not anticipated; the network had to be recreated once.

## 2. Build (English image, not upstream's Chinese `autumn27/artex`)

```bash
cd ~/artex-trial && git clone --depth 1 https://github.com/kid0114/artex-en.git
cd artex-en

# 1) frontend (throwaway Node container — ~1-2 min even on this CPU)
docker run --rm -v "$PWD":/work -w /work/web node:20 bash -c "npm ci && npm run build:static"
sudo mkdir -p server/webui && sudo rm -rf server/webui/dist
sudo cp -r web/out server/webui/dist && sudo chown -R $(whoami):$(whoami) server/webui

# 2) Linux binary (throwaway Go container)
docker run --rm -v "$PWD":/work -w /work golang:1.26 bash -c \
  "CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -buildvcs=false -tags embedui -o dist/amd64/artex ./cmd/artex"

# 3) image (apt + npm + Playwright/chromium layer — the slow step, ~5-10 min first time)
docker build -t artex-en:trial .
docker tag artex-en:trial artex-en:latest
```

**`-buildvcs=false` is required**, not optional, on a bind-mounted repo inside a throwaway
container — without it, `go build` tries to embed VCS info, `git` inside the container can't read
the mounted `.git` cleanly, and the build fails with `error obtaining VCS status: exit status 128`.
Found live; not mentioned in upstream's own `DOCKER.md`.

**A command's own exit code can lie when piped through `tail`** — `docker build ... | tail -60`
reports `tail`'s exit status, not `docker build`'s. Both the frontend-copy step above and the first
image-build attempt here silently failed this way (`COPY dist/amd64/artex: not found` — the real
error was two steps earlier, the VCS one above) before the mistake was caught by checking the full
log directly rather than trusting an apparent "exit 0." Check real exit codes explicitly (`; echo
REAL_EXIT:$?` after the command, inside the same shell) rather than relying on a piped command's own
status.

Juice Shop (the one in-scope target) is a plain pull, no build: `docker pull bkimminich/juice-shop`.

## 3. Configure

```bash
cp docker-compose.override.yml.example docker-compose.override.yml   # then edit per below
cp .env.example .env
```

`.env` — no cloud key, local dispatcher only:

```
POSTGRES_PASSWORD=<openssl rand -hex 24>
ANTHROPIC_API_KEY=
OPENAI_API_KEY=unused
ARTEX_LLM_PROVIDER=openai
ARTEX_LLM_MODEL=polymath
ARTEX_LLM_BASE_URL=http://172.19.0.1:8888/v1
```

**`OPENAI_API_KEY` must be non-empty**, even though no real OpenAI account is involved and nothing
downstream ever reaches a cloud endpoint — `agent.FromEnv()` (`agent/provider.go`) hard-requires
`c.APIKey != ""` regardless of provider, found live (`[engine] no LLM provider configured` at
startup despite `ARTEX_LLM_PROVIDER`/`MODEL`/`BASE_URL` all being set correctly) before being
corrected. This does not weaken isolation: the value is never validated against anything real, and
the isolated network structurally cannot reach a real OpenAI endpoint regardless of what string sits
in this field.

`docker-compose.override.yml` (full content: [docker-compose.override.yml](docker-compose.override.yml)
in this directory) — switches to the English image and attaches every service to the isolated
network with static IPs, since the host-side relays (§4) need a stable target:

```yaml
networks:
  artex-trial-net:
    external: true
    name: artex-trial-net
    ipam:
      config:
        - subnet: 172.19.0.0/16
services:
  postgres:
    networks:
      artex-trial-net: { ipv4_address: 172.19.0.11 }
  artex:
    image: artex-en:latest
    pull_policy: never
    networks:
      artex-trial-net: { ipv4_address: 172.19.0.10 }
  juice-shop:
    image: bkimminich/juice-shop
    networks:
      artex-trial-net: { ipv4_address: 172.19.0.12 }
    restart: unless-stopped
```

```bash
docker compose up -d
```

## 4. Host-side relays — the only two paths across the isolation boundary

Docker's `--internal` flag disables published-port NAT (`-p`/`ports:`) for every container on that
network, in both directions — confirmed live (a test container's published port was unreachable
even from the host itself). The fix used throughout this fleet's other isolated/relocated services —
a trusted host process bridging one specific port, nothing else — applies here in both directions:
a container's own direct bridge IP:port **is** reachable from the host (confirmed live, `curl` to a
container's `172.19.x.x` address worked where the published-port path didn't), so a plain host-side
`socat` relay on each side is sufficient; no second network interface on the `artex` container, ever.

**Egress** (artex → the fleet dispatcher's `polymath` role — the single sanctioned path out):

```
sudo socat TCP-LISTEN:8888,bind=172.19.0.1,fork,reuseaddr TCP:10.129.1.14:8080
```
`artex-trial-relay.service` in this directory. Requires a `ufw` rule allowing the isolated subnet to
reach the host's own listening port (ufw's default-deny-incoming blocks it otherwise, found live):
```
sudo ufw allow from 172.19.0.0/16 to any port 8888 proto tcp comment 'ARTEX trial relay ingress, isolated network only'
```
**And** on Spark0 (the dispatcher's own host), a rule allowing HomeNUC through:
```
sudo ufw allow from 10.129.1.11 to any port 8080 proto tcp comment 'HermesAgentV7 Conductor dispatcher API, HomeNUC/OpenCode'
```

**Ingress** (operator workstation(s) → the ARTEX UI, port 8787):

```
sudo socat TCP-LISTEN:8787,fork,reuseaddr TCP:172.19.0.10:8787
```
`artex-trial-ui-relay.service` in this directory. Scoped to the operator's own machines, not the
whole LAN:
```
sudo ufw allow from 10.129.1.10 to any port 8787 proto tcp comment 'ARTEX trial UI, PMWin11'
sudo ufw allow from 10.129.1.12 to any port 8787 proto tcp comment 'ARTEX trial UI, PMWin11-2'
```

Both units: `sudo systemctl daemon-reload && sudo systemctl enable --now <unit>` — **`--now` is not
optional**; `enable` alone leaves the unit stopped until the next boot, found live on the UI relay
(the stack was already up, the relay just hadn't been started).

## 5. Defense-in-depth: nftables backstop

Docker's `--internal` flag already proved sufficient on its own (§1), but a second, independent
layer costs nothing: any packet actually routed/forwarded from the isolated subnet, other than to
another container on the same subnet, is dropped — a backstop against a future route being added by
mistake, not something currently load-bearing. A **separate `inet` table**, not `ufw`'s own `ip
filter` table (which prints "do not touch" for a reason) — `nftables-artex-isolation.conf` in this
directory:

```bash
sudo nft -f nftables-artex-isolation.conf
```

`nftables.service` itself is disabled fleet-wide here (`ufw` owns firewalling instead, and that
service's own `/etc/nftables.conf` starts with `flush ruleset`, which would wipe ufw's rules too) —
a small dedicated oneshot unit reapplies just this one table at boot instead:
`artex-isolation.service` in this directory.

## 6. First run

```bash
# set the admin password (single account, username is always literally "ARTEX")
curl -s -X POST http://172.19.0.10:8787/api/auth/init -H 'Content-Type: application/json' \
  -d '{"password":"<chosen password>"}'
curl -s -X POST http://172.19.0.10:8787/api/auth/login -H 'Content-Type: application/json' \
  -d '{"username":"ARTEX","password":"<chosen password>"}'
```

The admin password for this trial is stored at `~/artex-trial/admin-password.txt` on HomeNUC (`600`,
not in git). For actual day-to-day use, see the terse user guide:
`HermesAgentV7/ARTEX_USER_GUIDE.md`.

## 7. Verify (all performed live before this was considered done)

```bash
# isolation: no WAN route, even from the real running artex container
docker exec artex-en-artex-1 sh -c 'wget -T 3 -q -O- http://8.8.8.8 || echo NO_ROUTE'

# egress relay, full chain, tool-calling included (the exact shape ARTEX's agent loop needs):
curl -s http://172.19.0.1:8888/v1/chat/completions -H 'Content-Type: application/json' -d \
  '{"model":"polymath","messages":[{"role":"user","content":"weather in Boston? use get_weather"}],
    "tools":[{"type":"function","function":{"name":"get_weather","description":"x",
    "parameters":{"type":"object","properties":{"location":{"type":"string"}}}}}]}'
# -> a real tool_calls response, not a text refusal or a 502

# ingress relay, from an operator workstation:
curl -s -o /dev/null -w '%{http_code}\n' http://10.129.1.11:8787/        # 200

# target reachable from inside the isolated network:
docker exec artex-en-artex-1 curl -s -o /dev/null -w '%{http_code}\n' http://172.19.0.12:3000/   # 200
```

**A real, previously-unknown fleet bug was found and fixed while verifying the egress relay**, not
specific to this trial: Spark1's own `ufw` still only allowed `10.129.1.16` (HomeD13, the dispatcher's
pre-cutover address) through to the GLM-5.3-Flash TP2 backend's port 8020 — the Conductor cutover to
Spark0 (`CLAUDE.md` 1.49.0, same day) never added a matching rule for Spark0's own address, silently
breaking every GLM-aliased role (`super`/`coder`/`coder2`/`muse`/`omni`/`reflector`/`log-analyst`)
through the dispatcher fleet-wide for the few hours between that cutover and this fix:
```bash
# on Spark1:
sudo ufw allow from 10.129.1.14 to any port 8020 proto tcp comment 'HermesAgentV7: Spark0 dispatcher -> TensorFold Option B rank0 API'
```
Confirmed fixed by the same tool-calling round trip above succeeding afterward, having timed out
completely (dispatcher attempt 1 at 8s, attempt 2 at 120s, then a 502) before the fix.

## 8. Teardown (when the trial is judged complete)

```bash
cd ~/artex-trial/artex-en && docker compose down
docker network rm artex-trial-net
sudo systemctl disable --now artex-trial-relay.service artex-trial-ui-relay.service artex-isolation.service
sudo nft delete table inet artex_isolation
sudo ufw delete allow from 172.19.0.0/16 to any port 8888 proto tcp
sudo ufw delete allow from 10.129.1.10 to any port 8787 proto tcp
sudo ufw delete allow from 10.129.1.12 to any port 8787 proto tcp
# on Spark0: sudo ufw delete allow from 10.129.1.11 to any port 8080 proto tcp
```
Don't leave any of it attached once judged, per the original runbook's own Phase 7.

## Revision History

| Version | Date | Change |
|---|---|---|
| 1.0.0 | 2026-12-22 | Initial deploy, direct operator request ("Build out Artex, set it up to use Fleet/Firmament models"). Host HomeNUC per V7 §2.3/§4 item 6 (already resolved 2026-12-20). Backend is the live dispatcher's `coder` role (Polymath/GLM-5.3-Flash TP2) rather than a cloud API or a single pinned model port — chosen after a live tool-calling smoke test (schema-valid `tool_calls`, correct arguments) cleared the original runbook's own explicit "unconfirmed" gap, and because that backend's real reasoning/tool-use capability matches the runbook's original stated preference for `coder2` over an abliterated alternative (Author, this fleet's current abliterated role, carries no confirmed tool-calling support, checked directly against its own startup script's header comment). Built from source for the English UI (upstream's published image/binaries are the Chinese original). Fully isolated via a `--internal` Docker network with an explicit user-configured subnet (required for static IPs, found live); two host-side `socat` relays bridge the isolation boundary in each direction, since Docker's own port-publishing doesn't work on an internal network in either direction (confirmed live) — egress to the dispatcher only, ingress for the UI scoped to the operator's own two workstations. A defense-in-depth nftables table backstops the isolation Docker's `--internal` flag already proved sufficient on its own. Found and fixed one real, unrelated fleet bug during verification: Spark1's `ufw` rule for the GLM TP2 backend's port 8020 had never been updated for the Conductor cutover to Spark0 earlier the same day, silently breaking every GLM-aliased dispatcher role for the few hours in between (§7). Juice Shop deployed as the sole in-scope target, inside the same isolated segment. Verified live end to end: isolation (no WAN route from the real running container), both relays, the backend's tool-calling, and the target's reachability — before any of this was considered done. See `HermesAgentV7/ARTEX_USER_GUIDE.md` for day-to-day use. |
| 1.1.0 | 2026-12-22 | Same-day follow-up, fleet-wide role-naming honesty pass: `coder` was renamed `polymath` (`dispatcher.py` 2.0.0, which no longer accepts the old name at all) — the live `.env` on HomeNUC and every `coder`-naming reference in this README (§0 summary, §4 egress label, §7's verification curl example) updated to match. Left unchanged: §7's own historical account of the unrelated Spark1 `ufw`/Spark0-cutover bug, which correctly names the seven then-current GLM-aliased role names as they were on that date. |
