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
| `evo-dilution-factor.json` | Dilute up to 3 plates by a factor, asked in one start-up menu, 200 uL total | Ran at 100, 120, 200 and 1600 with the baseDF math, match |
| `evo-split-volumes.json` | 3 to 2000 uL from `evo-split-volumes-96.csv`, over one transfer, native, same tips for every pass. A2 is a dropout | Ran, match |
| `evo-split-volumes-12.json` | The same for 12 samples, plate to plate, at most 600 uL a pass | Ran, match |
| `evo-split-worklist.json` | The same as a worklist | Ran, match |
| `evo-pool.json` | Six wells into one, 1200 uL, with 1000 uL tips and a final mix | Tested, not run |
| `evo-pool-split.json` | The same with 200 uL tips, so four picks take two passes | Tested, not run |
| `evo-pool-worklist.json` | The same as a worklist, without the mix | Tested, not run |
| `evo-tubes-one-to-one.json` | 20 tubes into a plate, tube 1 to A1, tube 2 to B1 | Ran, match |
| `evo-tubes-from-file.json` | Tubes into the wells and volumes in `evo-tubes.csv` | Ran, match |
| `evo-mca-384-dilution.json` | MCA96: four 96 well plates into one 384, 1 in 100, 100 uL total | Ran, 1536 of 1536 dispenses match |
| `evo-mca-384-no-roma.json` | The same without a RoMa, so with boxed tips | Ran, 1536 of 1536 match |
| `evo-mca-96-dilution.json` | MCA96: two 96 well plates into two more, 1 in 200, 200 uL total | Ran, 768 of 768 match |
| `evo-dilution-duplicate.json` | 12 samples, 1 in 200, in duplicate, asked in the start-up menu | Ran, match |
| `evo-mca-96-duplicate.json` | MCA96: two sample plates into two read plates each, 1 in 200. The tips run out half way | Ran, moves and reports match |
| `evo-mca-96-read.json` | MCA96: dilute, then read each plate for 2 minutes while the next is prepared. The plates go to the Sunrise, and its readings are made up | Ran, log and reports match |
| `evo-moves-from-file.json` | Worklist from `evo-moves.csv`, with labels, wells and volumes | Ran, match |
| [let-us-decide.md](let-us-decide.md) | Ten requests and their outputs | 4 and 9 settled by Cyrus |

"Reads back" means the helper parsed its own output again and compared every
transfer. That is our reading of Tecan's format, not EVOware's.
