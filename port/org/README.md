# Port org as code (YAML export)

Deterministic YAML snapshot of the live Port org **makeithappenentllc**
(`org_gorbjlcdS2vByAui`, EU app.port.io). Live source of truth remains Port;
this tree is the reviewable, diffable map. Re-export and open a PR — never
push to `main` directly, never hand-edit generated YAML.

## Layout

```
port/org/
  manifest.yaml                 counts, per-file sha256/bytes, redactions, exportedAt
  blueprints/<id>.yaml          full blueprint schema (properties/relations/mirrors)
  integrations/<id>.yaml        Ocean/custom integrations incl. ingest JQ mapping
  workflows/<provider>.yaml     full workflow definitions grouped by provider prefix
  actions/self-service-triggers.yaml   executable triggers (legacy actions disabled)
  scorecards/<id>.yaml
  pages/<id>.yaml               dashboard/catalog pages; pages/_sidebar.yaml = sidebar order
  tools/export_port_org.py      the exporter (scrub + split + manifest)
```

## Re-export

Port CLI (`@port-labs/port-cli` 0.7.1, isolated at `~/workspace/tools/port-cli`)
is the intended exporter:

```
port export --include blueprints,pages,integrations,actions,scorecards \
  --skip-entities --format json -o port-export.json
port import --dry-run   # validate before applying anything back
port compare --fail-on-diff   # CI diff gate
```

CLI export formats are `json`/`tar` only — there is no native YAML output, so
`tools/export_port_org.py` is the YAML layer (per-resource split, sorted keys,
secret scrub, manifest hashes). As of 2026-12-29 the CLI is **unauthenticated**
on the agent VM (`AUTH_FAILED`/`invalid_credentials`; `~/.port/config.yaml` is
the placeholder example; `port auth login` needs a browser — callback
`http://localhost:4321/oauth/callback`). Until machine credentials
(`PORT_CLIENT_ID`/`PORT_CLIENT_SECRET`, names only) are written directly into
`~/.port/config.yaml` via a signed-in browser session, the exporter reads the
same resources through the Port MCP helper (`custom.port-eu`), which is the
live authenticated path. No secret values are stored in this repo: literal
secret/token/password values are replaced with `<redacted:secret-ref-only>`;
`.secrets["NAME"]` references (names only) are kept.

## Rules

- Snapshot, not sync: counts move as workflows are mapped; `manifest.yaml`
  `exportedAt` is the snapshot time.
- Entities are intentionally excluded (live data, Ocean-synced); this tree is
  configuration: blueprints, ingest mappings, workflows/actions, pages.
- Applying back: review the PR diff, then apply via Port MCP/CLI dry-run
  first. Do not PUT-replace whole blueprints from these files blindly.
