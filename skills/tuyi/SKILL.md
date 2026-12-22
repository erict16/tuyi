---
name: tuyi
description: Translate CAD drawings with Tuyi using an editable offline map.
---

Run `tuyi doctor --json`, then `tuyi extract INPUT --bundle -o terms.json`.
Fill missing targets in items, keeping codes and units intact. Respect char_budget.
Run `tuyi apply INPUT --map terms.json --output-dir OUT`, then `tuyi verify OUT --json`.
Shorten overflowing labels and reapply to the original drawing.
