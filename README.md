# homebox-add: a Claude Code skill for Homebox

Adds items to a self-hosted [Homebox](https://homebox.software/) inventory
from a receipt, photo, product URL, or plain description. Claude reads the
receipt, checks for duplicates, fills every field to a consistent convention,
sources a product photo, attaches everything, and verifies the result.

Files:

| File | Purpose |
|---|---|
| `SKILL.md` | The skill: procedure, field conventions, API gotchas |
| `homebox.py` | API helper that works around known Homebox API pitfalls |

## Installation

1. Copy this folder to your Claude Code skills directory as `homebox-add`:

   - Windows: `C:\Users\<you>\.claude\skills\homebox-add\`
   - Linux / macOS: `~/.claude/skills/homebox-add/`

   Keep both files in that one folder; `homebox.py` must sit next to
   `SKILL.md`.

2. **Set your Homebox address.** The files ship with the placeholder
   `192.168.1.100:3100`. Replace every occurrence in both files with your
   instance's host and port:

   ```bash
   cd ~/.claude/skills/homebox-add
   sed -i 's|192.168.1.100:3100|YOUR_HOST:YOUR_PORT|g' SKILL.md homebox.py
   ```

   (Or use find-and-replace in any editor. It appears three times in
   `SKILL.md` and once in `homebox.py`.)

3. **Save your API key.** In the Homebox web UI, open your user profile and
   generate an API key. Save it to a file named `homebox.key` in your
   `~/.claude` directory, as a single line with nothing else:

   ```bash
   echo 'YOUR_API_KEY' > ~/.claude/homebox.key
   ```

   The skill reads the key from that file at run time. It is never embedded
   in the skill files, so you can share or version them safely. Do not commit
   `homebox.key` anywhere.

4. Restart Claude Code. The skill loads at session start.

## Usage

Attach a receipt, photo, or paste a product URL, then:

```
/homebox-add
/homebox-add https://www.lowes.com/pd/DEWALT-...
/homebox-add the fan I just bought, receipt attached
```

Claude will extract what it can, ask where the item lives in your location
tree, and report the created item with its asset ID.

## Notes

- Written against Homebox v0.26+, where the API moved from `/api/v1/items`
  to `/api/v1/entities`. On older versions, replace `/entities` with
  `/items` in both files.
- The field conventions in `SKILL.md` (name format, order date not ship
  date, price actually paid, never guess serials) are opinions. Edit them
  to taste; consistency matters more than the specific rules.
