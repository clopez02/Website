# Worked examples

The runs behind these are in [TASKS.md](../TASKS.md). The requests are in
`local/examples/`, and the first two each write both a worklist and a native script.

| Request | What it asks for | Checked so far |
| --- | --- | --- |
| `evo-stamp-plate.json` | 50 uL, Mother Plate 1 to OD Read Plate 1, 96 wells | Ran as a script and as a worklist, both match |
| `evo-normalize.json` | Five different diluent volumes from BS1 | Reads back as asked, in three passes |
| `evo-normalize-csv.json` | 20 samples from `evo-volumes.csv`, native, asks for nSamples | Ran with 8, 20 and 96 samples, match |
| `evo-normalize-concentrations.json` | Worklist volumes from a CSV of concentrations | Ran, match |
| `evo-stamp-asked.json` | Stamp up to 3 plates, asks samples, volume and plates | Ran, match |
| `evo-stamp-unattended.json` | The same with its values written in, for the API | Ran through the API, match |
| `evo-serial-dilution.json` | 1 to 4 across six columns, with mixing | Ran, match |
| `evo-workcell.json` | Normalize, dilute, stamp 2 plates, as subroutines of one method | Ran, match |
| [let-us-decide.md](let-us-decide.md) | Ten requests and their outputs | 4 and 9 settled by Cyrus |

"Reads back" means the helper parsed its own output again and compared every
transfer. That is our reading of Tecan's format, not EVOware's.
