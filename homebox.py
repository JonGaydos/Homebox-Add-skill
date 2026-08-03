"""Homebox API helper. Encodes the known gotchas; see SKILL.md beside this file.

Must stay a sibling of SKILL.md.

Configure BASE below for your instance (see README). The API key is read
from ~/.claude/homebox.key.

Usage from a scratchpad script:
    import sys, os
    sys.path.insert(0, os.path.expanduser("~/.claude/skills/homebox-add"))
    from homebox import get, search, by_asset, create, update, attach, verify, \
                        locations, location_by_name, location_id, item_type_id
"""
import json, os, subprocess

KEY  = open(os.path.expanduser("~/.claude/homebox.key")).read().strip()
BASE = "http://192.168.1.100:3100/api/v1"


def curl(args):
    # bytes + explicit utf-8. text=True would use the Windows locale codec and
    # double-encode non-ASCII on write-back.
    return subprocess.run(["curl", "-s", "-H", f"Authorization: Bearer {KEY}"] + args,
                          capture_output=True).stdout.decode("utf-8")


def get(path):
    return json.loads(curl([BASE + path]))


def search(q):
    return get(f"/entities?q={q.replace(' ', '%20')}")


def by_asset(aid):
    r = get(f"/assets/{aid}")
    if r["total"] != 1:
        raise LookupError(f"asset {aid} not found")
    return r["items"][0]["id"]


def item_type_id():
    """Entity type for a normal (non-location) item."""
    for t in get("/entity-types"):
        if not t.get("isLocation"):
            return t["id"]
    raise LookupError("no non-location entity type found")


def location_id(known_asset_id):
    """Read a location's id off any item already living there."""
    return get(f"/entities/{by_asset(known_asset_id)}")["parent"]["id"]


# Every scalar repo.EntityUpdate accepts, checked against /swagger/doc.json.
# `id` and `parentId` are set explicitly below; `tagIds` and `fields` need
# remapping and are handled separately; `entityTypeId` is the one omission the
# server tolerates (entityType survives a PUT without it).
KEEP = ["name", "description", "quantity", "assetId", "serialNumber", "modelNumber",
        "manufacturer", "purchasePrice", "purchaseDate", "purchaseFrom", "insured",
        "archived", "lifetimeWarranty", "warrantyDetails", "warrantyExpires", "notes",
        "syncChildEntityLocations",
        "soldDate", "soldTo", "soldPrice", "soldNotes"]


def update(eid, changes):
    """Read-modify-write preserving every other field. Asserts assetId survives."""
    d = get(f"/entities/{eid}")
    body = {"id": eid, "parentId": d["parent"]["id"]}
    for k in KEEP:
        v = d.get(k)
        if isinstance(v, str) and v.startswith("0001"):
            v = None                                  # gotcha 4: empty-date sentinel
        if v not in (None, ""):
            body[k] = v
    # PUT deletes tags and custom fields outright when they are omitted. Neither
    # round-trips by name: GET returns `tags` as objects while PUT wants `tagIds`,
    # and `fields` has no matching KEEP entry.
    body["tagIds"] = [t["id"] for t in (d.get("tags") or [])]
    body["fields"] = d.get("fields") or []
    body.update(changes)
    out = json.loads(curl(["-X", "PUT", "-H", "Content-Type: application/json",
                           "-d", json.dumps(body), f"{BASE}/entities/{eid}"]))
    assert out.get("id") == eid, out
    assert out.get("assetId") == body.get("assetId"), f"assetId lost: {out}"   # gotcha 1
    return out


def create(name, parent_id, entity_type_id=None, quantity=1):
    """POST accepts only these fields; everything else needs a follow-up update()."""
    out = json.loads(curl(["-X", "POST", "-H", "Content-Type: application/json",
        "-d", json.dumps({"name": name,
                          "entityTypeId": entity_type_id or item_type_id(),
                          "parentId": parent_id,
                          "quantity": quantity}),
        f"{BASE}/entities"]))
    return out["id"], out["assetId"]


def attach(eid, path, typ, title, primary=False):
    """typ: 'photo' | 'receipt' | 'manual'. Exactly one primary photo per item."""
    args = ["-X", "POST", "-F", f"file=@{path}", "-F", f"type={typ}", "-F", f"name={title}"]
    if primary:
        args += ["-F", "primary=true"]
    out = curl(args + [f"{BASE}/entities/{eid}/attachments"])
    assert '"id"' in out, out[:300]
    return out


def verify(aid, expected, original_name=None):
    """Confirm fields landed, assetId intact, and name unmangled (gotcha 2/3)."""
    d = get(f"/entities/{by_asset(aid)}")
    problems = []
    for k, v in expected.items():
        live = d.get(k)
        if k == "purchaseDate":
            ok = str(live)[:10] == v
        elif k == "purchasePrice":
            ok = abs(float(live) - float(v)) < 0.005
        else:
            ok = live == v
        if not ok:
            problems.append(f"{k}: expected {v!r}, live {live!r}")
    if d.get("assetId") != aid:
        problems.append(f"assetId changed to {d.get('assetId')!r}")
    if original_name is not None and d.get("name") != original_name:
        problems.append(f"name mangled: {original_name!r} -> {d.get('name')!r}")
    return problems, d

def locations():
    """[(name, id), ...] flattened from the tree, nested names joined with ' > '.

    GET /entities returns items only and takes no entity-type filter, so the tree
    is the only way to enumerate locations. Works on an empty inventory, unlike
    location_id() above, which needs an item to already live there.
    """
    out = []

    def walk(nodes, prefix=""):
        for n in nodes:
            if n.get("type") != "location":
                continue
            name = prefix + n["name"]
            out.append((name, n["id"]))
            walk(n.get("children") or [], name + " > ")

    walk(get("/entities/tree"))
    return out


def location_by_name(name):
    """Resolve a location name to its id. Case-insensitive, matches leaf or full path."""
    hits = [(n, i) for n, i in locations()
            if n.lower() == name.lower() or n.lower().endswith("> " + name.lower())]
    if not hits:
        raise LookupError(f"no location {name!r}; have: {[n for n, _ in locations()]}")
    if len(hits) > 1:
        raise LookupError(f"{name!r} is ambiguous: {[n for n, _ in hits]}")
    return hits[0][1]
