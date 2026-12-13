# Partner integrations

All are optional and off by default.

## Wellknown: `forge_discover`

Searches the Wellknown agent index for existing MCP servers, agents and skills before a new tool is built. Listings are third-party text
and are never run. Settings: `TOOLFORGE_WELLKNOWN_*` in `.env.example`.

## Backup provider

```bash
export TOOLFORGE_REMOTE_PROVIDER=sandcovery
export TOOLFORGE_REMOTE_BACKUP_PROVIDER=boxlite   # both API keys must be set
```

The backup is asked only when the first provider checked nothing (unreachable, refused the run, could not start a box). If the first one
disagreed, that answer stands. The result names the provider that answered, and a hint records why the first one did not.

## Sandcovery: `toolforge corroborate`

Re-runs a registered tool's own tests (gate G3, without mutation testing) in a Sandcovery sandbox, apart from the local one.

```bash
export TOOLFORGE_REMOTE_PROVIDER=sandcovery
export TOOLFORGE_SANDCOVERY_API_KEY=...   # https://www.sandcovery.com/app
python scripts/partner_smoke.py           # one real box: Python runs, network blocked, box destroyed
toolforge corroborate my_tool@1.0.0       # exit 0 agreed, 1 disagreed, 2 nothing was checked
```

What leaves this machine: the tool's package (code, tests, bundled dependencies), the harness and the example inputs.

Limits:

- The box is created with egress `deny_all`, and is refused if the reply does not confirm it. Tools that need network, secrets or decoys
  are never run remotely.
- The box's size comes from `TOOLFORGE_SANDCOVERY_SLUG`; the tool's own memory limit is not applied there.
- ToolForge does not measure the provider's hardening. The result is evidence for the operator and never changes a tool's status.

## BoxLite Cloud: `toolforge corroborate`

The same second opinion in a BoxLite Cloud box. Use it alone, as below, or as the backup.

```bash
export TOOLFORGE_REMOTE_PROVIDER=boxlite
export TOOLFORGE_BOXLITE_API_KEY=...   # https://app.boxlite.ai, API Keys
python scripts/partner_smoke.py        # one real box: Python runs, network blocked, box destroyed
toolforge corroborate my_tool@1.0.0    # exit 0 agreed, 1 disagreed, 2 nothing was checked
```

What leaves this machine: the same as for Sandcovery.

Limits:

- The box is created with networking `disabled`. It is destroyed and refused unless the reply confirms that and a connection attempt from
  inside it fails.
- The box has 1 vCPU and the tool's memory limit, at least 256 MiB.
- A box left behind by a killed process stops after 10 idle minutes and is deleted 10 minutes later.
- A running box is billed against the BoxLite wallet.
