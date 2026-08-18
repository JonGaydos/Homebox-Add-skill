---
name: homebox-add
description: Add an item to a self-hosted Homebox inventory from an attached receipt, photo, or product URL. Use when the user wants to add, enter, log, or catalog something in Homebox, or invokes /homebox-add. Handles duplicate checking, field extraction, product photo sourcing, receipt attachment, and verification.
argument-hint: "[product URL or file path or description] (optional if a receipt/photo is attached)"
---

# Add an item to Homebox

Self-contained operational procedure for adding items to a Homebox
instance through its API. See the Connection section for setup.

## Inputs

The user will supply some mix of:

- an attached **receipt** (PDF or image) — read it for model, price, date, vendor, serial
- an attached **photo** of the item, its box label, or its device plate
- a **product URL** (retailer or manufacturer page)
- a plain description

Any of these alone is enough to proceed. Never block waiting for the rest.

**How the input arrives.** Anything typed after `/homebox-add` is available as
`$ARGUMENTS` (and `$0`, `$1`, ... positionally). A file attached in the same
message is surfaced as a real path on disk, usually under the user's Downloads
folder, and is normally already read into the conversation. If for any reason
the attachment content is not present, locate it and read it:

```bash
ls -t ~/Downloads/*.pdf ~/Downloads/*.jpg ~/Downloads/*.png 2>/dev/null | head -5
```

Then confirm the file you picked matches what the user described before using it.
Never assume the newest download is the right one without checking its contents.

When several files arrive at once, group them before doing anything else:
decide which receipt belongs to which photo and which item, reading each file
to confirm the pairing.

## Procedure

### 1. Extract what you can

Read every attachment with the Read tool. PDFs and images both render. Pull:
model number, serial, price actually paid, order date, vendor, order number,
UPC, variant details (size, colour, capacity), and any stated warranty term.

If a product URL is given, fetch it for the model number and specs. If no
product URL is given, search the web for the extracted model number to confirm
the make, official product name, and specs, and to fill `description` and
`notes`.

### 2. Check for a duplicate before creating anything

```bash
KEY=$(cat ~/.claude/homebox.key)
curl -s -H "Authorization: Bearer $KEY" \
  "http://192.168.1.100:3100/api/v1/entities?q=<model-or-name>"
```

Search the **model number**, then run a second query on the most distinctive
name tokens (brand plus product word); near-duplicates often differ in spacing
or punctuation, so a single exact query is not enough. If a plausible match exists, stop
and tell the user what you found. Ask whether to update it or add a second unit.
Do not silently create a duplicate.

The reason one query is not enough: **`q=` matches a contiguous substring, not a
set of words.** Against an item named `Acme AC-9000 Whisper 2 AX6000 Wi-Fi 6
Router`, each of `AC-9000`, `Acme`, `AX6000` and `Whisper 2` returns it, while
`Acme router` and `wireless router` return nothing. Both of those words are in
the name, they just are not adjacent.

So prefer several single-token searches over one phrase: the model number first,
then the manufacturer, then a distinctive word from the product name. A phrase
copied off a box label is the usual miss, and a single zero-result search means
very little on its own.

### 3. Pick a location

Use the existing location tree; list it and ask the user where the item lives.
Do not invent a new location for one item.

```bash
curl -s -H "Authorization: Bearer $KEY" \
  "http://192.168.1.100:3100/api/v1/entities/tree"
```

Or from Python, `locations()` returns `[(name, id), ...]` and
`location_by_name("Office")` resolves one directly. Note that `GET /entities`
returns **items only** and has no entity-type filter — the tree is the only way
to enumerate locations, and it is what to use on an inventory with no items yet.
`location_id(asset_id)` reads a location off an existing neighbour, which only
works once something is already stored there.

If the database has no locations at all (brand-new install), ask the user what
location to create first, then create it with the location entity type
(`GET /entity-types`, the one with `isLocation: true`).

### 4. Source a product photo

A photo of the actual item beats a stock render; if the user attached a usable
one, make it the primary photo. Otherwise find an official product render. Manufacturer CDNs are most reliable; some retailers return 403
to automated fetches. For anything non-trivial, dispatch a subagent to find and
verify it.

**View the image with the Read tool before uploading.** Confirm it is the right
product, variant, and colour. Wrong-variant stock photos are a recurring problem.

### 5. Create, then fill

`POST /entities` accepts only `name`, `entityTypeId`, `parentId`, `quantity`.
Everything else needs a follow-up PUT. The asset ID is assigned automatically —
never choose one.

Use `homebox.py`, the sibling file next to this SKILL.md. It encodes every known
API gotcha:

```python
import sys, os
sys.path.insert(0, os.path.expanduser("~/.claude/skills/homebox-add"))
from homebox import get, search, by_asset, create, update, attach, verify, \
                    locations, location_by_name, location_id, item_type_id
```

`homebox.py` must stay in the same folder as this SKILL.md.

### 6. Attach receipt and photo

Receipt as `type=receipt`. Photo as `type=photo` with `primary=true`. Exactly one
primary photo per item.

### 7. Verify, then report

Re-read the item and confirm: the fields hold the intended values, `assetId` is
unchanged, the `name` is byte-identical to what you wrote, and both attachments
are present with the right type and primary flag. Report the result plainly; if
something failed, say so with the output.

If the user wants the source files cleaned out of Downloads afterwards, delete
them only once this verification has passed, never before.

## Field rules

Consistent conventions keep the database searchable; match these exactly.

| Field | Rule |
|---|---|
| `name` | `<Make> <Model> <short description>`, e.g. `DeWalt DCE512B 8-in Jobsite Fan`. Include the variant when the model alone is ambiguous. |
| `manufacturer` | The actual maker. Not the retailer, not the Amazon seller, not the firmware. |
| `modelNumber` | Manufacturer model or retail SKU. Prefer the number on the device or box over a marketing name (`EA9300`, not `AC4000`). |
| `serialNumber` | Only from a device label, box label, or receipt. **Never guess.** Leave blank if unknown and note in `notes` that it is pending. A blank is honest; a wrong serial is worse than nothing. |
| `purchasePrice` | What was **actually paid**, after discounts and coupons. Not list price, not the total with tax. |
| `purchaseDate` | The **order date**. Not the ship or delivery date. |
| `purchaseFrom` | The retailer. |
| `warrantyExpires` | **Derive it; do not leave it blank** just because no receipt prints an expiry date. Add the term to `purchaseDate`. Where a vendor warranty and an extended plan overlap, record the **longer** one — it is the date that answers "am I still covered". If no term is stated anywhere (receipt, product page, manufacturer site), leave it blank rather than invent one. |
| `warrantyDetails` | Every coverage in full, each with its own explicit expiry date, so the single `warrantyExpires` value cannot mislead. Say which coverage it was taken from. |
| `description` | What it is, in a sentence. Include what is and is not in the box (bare tool, no battery). |
| `notes` | Everything the fields cannot hold: order number, list price, discount, total billed with tax, UPC, useful specs, and any pending-serial note. |

**Multi-item orders:** give each item its own line price. Never fold an
accessory's cost into the main item. Attach the same receipt to each and note
what else was on the order.

**Warranties:** an extended plan on the receipt is a service contract, not a
second physical object — put it in `warrantyDetails` with its price in `notes`,
do not inventory it separately. Check whether its term runs from the purchase
date or only starts once the vendor warranty lapses; that moves the expiry by
the length of the vendor term, and receipts rarely say which. State the
assumption you used. A lifetime warranty sets `lifetimeWarranty: true` and
leaves `warrantyExpires` blank.

**Items no longer owned:** fill `soldDate`, `soldTo`, `soldPrice`, `soldNotes`,
then set `archived: true`. Never delete.

## API gotchas

1. **PUT silently clears `assetId`** if omitted. Always include it; assert it survived.
2. **Decode responses as UTF-8 explicitly.** `subprocess.run(..., text=True)` on
   Windows uses cp1252 and double-encodes non-ASCII on write-back (`°` → `Â°`).
   Capture bytes, call `.decode("utf-8")`.
3. **Verify names, not just changed fields** — the encoding bug is otherwise invisible.
4. **Empty dates return `0001-01-01...`.** Treat any `0001` prefix as empty.
5. **`POST /entities` accepts only four fields.** Everything else is a follow-up PUT.
6. **Archived items are excluded from `GET /entities`.** Use `?includeArchived=true`
   before concluding something was deleted.
7. **Never overwrite a populated field** without putting the old value in `notes`
   with a reason.
8. **PUT is a full replace: anything omitted is deleted, not left alone.** `assetId`
   (gotcha 1) is one instance of a general rule. `update()` rebuilds the body from
   `KEEP`, so a field missing from that list survives the write that sets it and is
   then blanked by the *next* update to the item. `KEEP` covers every scalar
   `repo.EntityUpdate` accepts in `/swagger/doc.json`; re-diff it if your Homebox
   version differs. Two fields cannot round-trip by name and are handled explicitly
   in `update()` — GET returns `tags` as objects while PUT wants `tagIds`, and custom
   `fields` has no `KEEP` entry at all. Both are wiped by omission, along with
   `syncChildEntityLocations`. `entityTypeId` is the one omission the server
   tolerates. When adding a field, extend `KEEP` and check the GET name matches the
   PUT name.
9. **`GET /entities` returns items only**, and its `entityTypeId` query filter
   is silently ignored. To list locations, use `/entities/tree` (nodes with
   `"type": "location"`).

## Connection

- Base: `http://192.168.1.100:3100/api/v1` (edit to your instance; see README)
- Auth: `Authorization: Bearer $(cat ~/.claude/homebox.key)`
- Never paste the key into a script, note, commit, or chat message.
- On 401, the key is wrong or expired: generate a new one in the Homebox web UI
  and update `~/.claude/homebox.key`.

Homebox v0.26 renamed `/items` to `/entities`. Any `/api/v1/items` reference is
stale and will 404. On older versions, substitute `/items` for `/entities`.
