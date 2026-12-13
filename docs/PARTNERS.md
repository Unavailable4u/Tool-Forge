# Partner integrations

Both are optional and off by default.

## Wellknown: `forge_discover`

Searches the Wellknown agent index for existing MCP servers, agents and skills before a new tool is built. Listings are third-party text
and are never run. Settings: `TOOLFORGE_WELLKNOWN_*` in `.env.example`.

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
