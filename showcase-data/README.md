# showcase-data

The data the public demo shows: `python -m toolforge.showcase --data showcase-data`.

This folder is **made by a script from a real run, never edited by hand**:

```bash
python scripts/export_showcase_data.py            # on the machine that holds the real results
python scripts/export_showcase_data.py --check    # before committing
```

`MANIFEST.json` lists the SHA-256 of every file, and `pytest tests/test_export_showcase_data.py` checks the committed copy against it and looks
again for secrets and personal paths. Everything here is public. See [docs/dashboard.md](../docs/dashboard.md#demo-data).

| What | Where | Made by |
| --- | --- | --- |
| The registry (tools, versions, gates, approvals), cleaned of sessions and stored call inputs | `registry.sqlite3` | `toolforge forge`, the demo run |
| The stored packages | `blobs/` | the same |
| Hash-chained ledgers and the Blast Radius reports | `ledgers/` | the gates |
| Second opinions from Sandcovery, and from BoxLite when it took over | `corroboration/` | `toolforge corroborate` |
| Approval requests | `approvals/` | the pipeline |
| The newest attack and benchmark result | `runs/` | `toolforge attacks run --json`, `python -m bench` |
