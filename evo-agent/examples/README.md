# Worked examples

None has been opened in EVOware or simulated yet. The requests are in
`local/examples/`, and each writes both a worklist and a native script.

| Request | What it asks for | Checked so far |
| --- | --- | --- |
| `evo-stamp-plate.json` | 50 uL, Mother Plate 1 to OD Read Plate 1, 96 wells | Reads back as asked. The script is one loop of 12 |
| `evo-normalize.json` | Five different diluent volumes from BS1 | Reads back as asked, in three passes |

"Reads back" means the helper parsed its own output again and compared every
transfer. That is our reading of Tecan's format, not EVOware's.
