# S94: Optional: VM deploy

| | |
| --- | --- |
| Track | Optional track L (live mode) |
| Wave | 11 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S91 S93 |
| Blocks | S95 |
| Parallel with | none |
| Required | no, optional |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`. If this file and the contracts disagree, say so in `done/S94.md`; do not pick one silently.

> **Start only when the owner has written the decision in `LEDGER.md`, and S91 and S93 are merged.** Nothing in `deploy/live/` exists yet. The service names, ports and environment variable names come from `done/S91.md` and `done/S93.md`; the proxy product and the host come from `docs/LIVE_MODE.md`. Invent none of them.

## Goal

Describe and prepare the machine that would run live mode: a small virtual machine with a container composition, a reverse proxy that terminates TLS, a firewall, and a socket proxy so that the process facing the internet never holds the Docker socket. Everything is files and a document; nothing is deployed by this patch.

## Files

* Create:
  * `deploy/live/**` (the composition file, the proxy configuration, an `.env.example` with placeholders only, a short firewall script or notes, a kill-switch note)
  * `docs/DEPLOY_LIVE.md`
* Edit:
  * none
* Read only:
  * `docs/LIVE_MODE.md`, `done/S91.md`, `done/S93.md`
  * `deploy/showcase.Dockerfile`, `render.yaml`, `deploy/requirements.lock` (how the showcase image is built)
  * `docs/RELEASE.md`

## Steps

1. Roles first, files second. Draw the layout in `docs/DEPLOY_LIVE.md`: the reverse proxy (the only thing with a public port, TLS, request size and rate limits at the edge); the public service (S91's HTTP layer with S93's controls: no Docker socket, no write access to anything it does not need); the worker that runs scenarios and talks to Docker only through the socket proxy; the socket proxy (allows only the container calls the runner needs, refuses the rest, no published port, reachable only on an internal network). The Docker socket is never mounted into the public service.
2. Composition. One file with those services, an internal network for the worker and the socket proxy, no published port except the proxy's 80 and 443, read-only root filesystems where the images allow, dropped capabilities, resource limits (memory, CPU, process count) on every service, restart policies, health checks that use the runner's health endpoint, and a temporary filesystem for each run's `TOOLFORGE_HOME`.
3. Secrets. `.env.example` holds names and placeholders only. The real values live on the machine, not in the repository, not in an image layer. The bearer token of S93 is one of them.
4. TLS and the firewall. The proxy obtains and renews its certificate by the means the decision names. The firewall allows 80 and 443 from anywhere and administration from the owner's address only; everything else is closed. Write the rules, and a command to list what is open so the owner can check.
5. The kill switch. Write how to turn live mode off in seconds from the machine (the mechanism S91 built), how to confirm that new runs are refused, and how visitors then get the replay.
6. Runbook in `docs/DEPLOY_LIVE.md`: first set-up, update, rollback, certificate renewal, reading the logs, what to do when the daily cap is hit, what to do after a suspected breach (kill switch, rotate the token, destroy the machine and rebuild from the files).
7. Static checks by command (no test file is owned by this patch; S95 holds the pytest for these): `docker compose -f deploy/live/<file> config -q` parses; `grep -rn "docker.sock" deploy/live` finds the socket only in the socket proxy's definition.

## Acceptance tests

For a reader and a shell:

* The compose file parses (`docker compose ... config -q`), or, without Docker, it is valid YAML.
* The public service has no volume that is the Docker socket, and no published port; only the proxy publishes 80 and 443.
* Every service has memory, CPU and process limits.
* `deploy/live/.env.example` holds placeholders only, and `tests/test_repo_hygiene.py` passes.
* `docs/DEPLOY_LIVE.md` has the layout, the runbook and the kill-switch steps, and says what was not tested.

## Run

```
docker compose -f deploy/live/<compose file> config -q
grep -rn "docker.sock" deploy/live
pytest tests/test_repo_hygiene.py tests/test_hygiene_audit.py
make lint
```

## Pitfalls

* A container that can reach the Docker socket can start a privileged container and own the host. That is why the public service must not hold it, and why the socket proxy's allow-list is narrow.
* A published port on the socket proxy, even on localhost, is a hole. Keep it on the internal network.
* Free-tier hosts and shared runners cannot run this layout (they cannot run Docker sandboxes). The owner's decision names the machine; do not assume one.
* Do not commit a certificate, a key, a token or a real hostname that is private. Use placeholders.
* Nothing in this patch is tested on a real machine. Say so in `docs/DEPLOY_LIVE.md` and in `done/S94.md`, and leave the first real deploy to the owner.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped; later patches add tests and none may fail).
- [ ] `make lint` is clean.
- [ ] `docs/DEPLOY_LIVE.md` has the layout, the runbook and the kill-switch steps and says what was not tested. `deploy/live/.env.example` holds placeholders only.
- [ ] Nothing was deployed.
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S94.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S94`: `stage: S94 Optional: VM deploy`. No `Co-Authored-By` line, no model name, no "generated by" line.
