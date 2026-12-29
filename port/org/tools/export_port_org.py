#!/usr/bin/env python3
"""Export live Port org (makeithappenentllc, EU) to deterministic YAML tree.

Live path: custom.port-eu MCP helper (Port CLI 0.7.1 is installed but
unauthenticated on this VM: AUTH_FAILED/invalid_credentials, browser login
impossible headless). When CLI machine credentials exist, the equivalent is
`port export --include blueprints,pages,integrations,actions,scorecards`
(json/tar only; this script is the YAML + scrub + per-resource split layer).

Scrub: secret VALUES never land in git. Keys matching secret/token/password/
api-key/authorization with literal string values are replaced by
"<redacted:secret-ref-only>"; references like .secrets["NAME"] / {{...}} are
names, kept. Known token shapes in any string are redacted.
Volatile fields (resync timestamps) are dropped for diff stability.
"""
import concurrent.futures, hashlib, json, os, re, subprocess, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path
import yaml

CLIENT = os.path.expanduser("~/workspace/custom-connectors/custom.port-eu/bin/client.py")
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "port/org")
RAW = Path("/tmp/laneG/raw"); RAW.mkdir(parents=True, exist_ok=True)

def call(name, args=None):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(args or {}, f); p = f.name
    out = subprocess.check_output(["python3", CLIENT, "call-tool", "--name", name,
                                   "--arguments-file", p], text=True)
    d = json.loads(out)
    if d.get("isError"):
        raise RuntimeError(f"{name} {args}: {str(d)[:400]}")
    txt = "\n".join(c.get("text", "") for c in d.get("content", []) if c.get("type") == "text")
    return json.loads(txt)

SECRET_KEY = re.compile(r"(secret|token|password|passwd|api[_-]?key|authorization|credential)", re.I)
TOKEN_SHAPE = re.compile(r"(gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{20,}|Bearer\s+[A-Za-z0-9._-]{20,}|xox[baprs]-[A-Za-z0-9-]{10,})")
VOLATILE = {"lastResyncStart", "lastResyncEnd", "lastSyncAt", "syncedAt"}
redactions = []

def scrub(obj, path=""):
    if isinstance(obj, dict):
        return {k: scrub(v, f"{path}.{k}") for k, v in obj.items() if k not in VOLATILE}
    if isinstance(obj, list):
        return [scrub(v, f"{path}[]") for v in obj]
    if isinstance(obj, str):
        key = path.rsplit(".", 1)[-1].replace("[]", "")
        is_ref = (".secrets" in obj or obj.startswith("{{") or obj.startswith("$")
                  or re.fullmatch(r"[A-Z][A-Z0-9_]{3,}", obj or "x"))
        if SECRET_KEY.search(key) and obj and not is_ref and len(obj) > 8:
            redactions.append(path); return "<redacted:secret-ref-only>"
        if TOKEN_SHAPE.search(obj):
            redactions.append(path); return TOKEN_SHAPE.sub("<redacted:token-shape>", obj)
    return obj

def dump(rel, obj):
    p = OUT / rel; p.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(scrub(obj), sort_keys=True, allow_unicode=True, width=120)
    p.write_text(text)
    return {"path": rel, "sha256": hashlib.sha256(text.encode()).hexdigest(), "bytes": len(text)}

def slug(s): return re.sub(r"[^A-Za-z0-9._-]+", "-", str(s)).strip("-") or "unnamed"
def items(d, *keys):
    for k in (*keys, "items"):
        if isinstance(d, dict) and isinstance(d.get(k), list): return d[k]
    if isinstance(d, list) and len(d) == 1 and isinstance(d[0], dict) and isinstance(d[0].get("items"), list):
        return d[0]["items"]
    return d if isinstance(d, list) else [d]

manifest = {"org": "makeithappenentllc", "orgId": "org_gorbjlcdS2vByAui", "region": "EU (app.port.io)",
            "exportedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source": "Port MCP custom.port-eu (CLI 0.7.1 unauthenticated on VM; see README)",
            "resources": {}, "files": []}
def record(kind, entries):
    manifest["resources"][kind] = len(entries); manifest["files"] += entries
    print(kind, len(entries), flush=True)

# Blueprints: summary -> full in chunks
bps = items(call("list_blueprints"), "blueprints")
json.dump(bps, open(RAW/"blueprints-summary.json", "w"))
full = []
ids = [b["identifier"] for b in bps]
for i in range(0, len(ids), 20):
    full += items(call("list_blueprints", {"identifiers": ids[i:i+20]}), "blueprints")
record("blueprints", [dump(f"blueprints/{slug(b['identifier'])}.yaml", b) for b in sorted(full, key=lambda x: x["identifier"])])

# Integrations + ingest mapping (full)
ints = items(call("list_integrations"), "integrations")
full_i = items(call("list_integrations", {"identifiers": [i["identifier"] for i in ints]}), "integrations")
record("integrations", [dump(f"integrations/{slug(i['identifier'])}.yaml", i) for i in sorted(full_i, key=lambda x: x["identifier"])])

# Workflows: list -> get each (parallel)
wfs = items(call("list_workflows"), "workflows")
json.dump(wfs, open(RAW/"workflows-list.json", "w"))
def get_wf(w):
    try: return call("get_workflow", {"identifier": w["identifier"]})
    except Exception as e: return {"identifier": w["identifier"], "_exportError": str(e)[:300], "_listEntry": w}
done=[0]
def get_wf_counted(w):
    r=get_wf(w); done[0]+=1
    if done[0]%200==0: print("workflows fetched",done[0],"/",len(wfs),flush=True)
    return r
with concurrent.futures.ThreadPoolExecutor(16) as ex:
    full_w = list(ex.map(get_wf_counted, wfs))
def wf_obj(w): return w.get("workflow", w) if isinstance(w, dict) else w
import collections
groups=collections.defaultdict(list)
for w in full_w: groups[wf_obj(w).get("identifier","?").split("_")[0]].append(wf_obj(w))
entries=[dump(f"workflows/{slug(g)}.yaml", {"provider":g,"count":len(v),
    "workflows":sorted(v,key=lambda x:x.get("identifier",""))}) for g,v in sorted(groups.items())]
manifest["resources"]["workflowGroups"]=len(groups)
record("workflows", entries); manifest["resources"]["workflows"]=len(full_w)

# Actions = self-service triggers (legacy actions disabled in org)
trig = call("list_self_service_triggers", {"includeNonExecutable": True})
trigs = items(trig, "triggers", "selfServiceTriggers", "workflows")
record("actions", [dump("actions/self-service-triggers.yaml", {"triggers": trigs})])
manifest["resources"]["actionTriggers"] = len(trigs)

# Scorecards full
scs = items(call("list_scorecards"), "scorecards")
if scs:
    full_s = items(call("list_scorecards", {"identifiers": [s["identifier"] for s in scs]}), "scorecards")
else:
    full_s = []
record("scorecards", [dump(f"scorecards/{slug(s['identifier'])}.yaml", s) for s in sorted(full_s, key=lambda x: x["identifier"])])

# Sidebar + pages
sidebar = call("get_sidebar")
record("sidebar", [dump("pages/_sidebar.yaml", sidebar)])
page_ids = [i["identifier"] for i in sidebar.get("items", []) if i.get("sidebarType") == "page"]
def get_page(pid):
    try: return call("get_page", {"identifier": pid})
    except Exception as e: return {"identifier": pid, "_exportError": str(e)[:300]}
with concurrent.futures.ThreadPoolExecutor(8) as ex:
    pages = list(ex.map(get_page, page_ids))
def pg_obj(p): return p.get("page", p) if isinstance(p, dict) else p
record("pages", [dump(f"pages/{slug(pg_obj(p).get('identifier','?'))}.yaml", pg_obj(p))
                 for p in sorted(pages, key=lambda x: pg_obj(x).get("identifier", ""))])

manifest["redactions"] = redactions
manifest["files"].sort(key=lambda f: f["path"])
dump("manifest.yaml", manifest)
print(json.dumps(manifest["resources"]), "redactions:", len(redactions))
