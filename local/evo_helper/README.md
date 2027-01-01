# EVO helper

Writes EVOware worklists and native scripts on this PC, and checks them. It
**runs scripts on EVOsim only**, and never signs in by itself: a person starts
`evo_runner.ps1` and presses the arrow in EVOware's sign-in box. What it knows about EVOware, and how, is in
[evo-agent/PLAYBOOK.md](../../evo-agent/PLAYBOOK.md).

```powershell
cd C:\dev\Website\local
python -m evo_helper.server            # http://127.0.0.1:8767
```

```powershell
python run_evo.py script examples\evo-stamp-plate.json
```

```powershell
python run_evo.py worklist examples\evo-normalize.json
```

```powershell
python run_evo.py csv examples\evo-normalize-csv.json
```

The CSV has the header `well,volume_ul` and one line per well, A1 down to H12.
The script keeps the CSV's full path, in its `csvPath` step.

| Action | What it does |
| --- | --- |
| `health`, `read_worktable` | What is installed, and the labware on a script's worktable |
| `check_spec` | What is still missing, as questions with suggestions from this PC |
| `screen_dilution` | What a dilution request still has to say (head, RoMa, plates, wells, read plates, factor), or the finished request and the action that writes it |
| `recommend_output` | Worklist, native script or API, with reasons |
| `create_worklist` | Writes a `.gwl` into `.local-helper/evo-worklists/` |
| `create_script` | Writes an `.esc` into `database\scripts\EvoAgent\` through EVOware's own API, on a copy of a worktable that has no steps |
| `create_csv_script` | The same, but the script reads its volumes from a CSV when it runs, through `csv_volumes.vbs`, and asks for the number of samples |
| `create_worklist_script` | Writes a worklist and the script that loads and runs it |
| `create_method_script` | Builds a method from parts (normalize from a CSV, serial dilution, stamp), with every question at the start. Several parts become subroutines of one parent script |
| `simulate` | Writes a script, runs a copy on EVOsim through the runner, and compares EVOware's log with the request |
| `runner_status` (`GET /runner`) | Whether the runner is ready, busy, stuck, closed, or waiting for a person |
| `list_outputs`, `get_output` | What this helper wrote |

- It binds to `127.0.0.1` and refuses web origins other than the local site.
- A script with a problem is not saved. A worklist is saved with the problem shown.
- Every check is the helper's own reading of the file, and says so. Well volumes
  are always reported as not checked.

Mixing is covered only in the serial dilution, which also adds its diluent with one
set of tips. Otherwise one tip per transfer. One LiHa, disposable tips. Not covered: fixed tips, washing,
multi-dispense, the RoMa and MCA arms, and devices.

After a person has run a script in simulation, `python check_evo_run.py <request> <log>`
compares EVOware's log with the request. `start_evo_script.ps1` starts a script through
the API, connected to EVOsim only. Add `"unattended": true` to a method request to write
its answers into the script, because the API cannot fill in a script's questions.

Settings: `EVOWARE_DIR`, `EVOWARE_DATABASE`, `EVO_WORKLIST_OUT`, `EVO_HELPER_WORK_DIR`.

Tests: `python -m unittest discover -s local/tests`. Three of them need EVOware and
Cyrus's `NewScript1.esc`; they save scripts through the API and delete them, leaving `csv_volumes.vbs`.

Check Tecan's licence terms before publishing scripts, logs or screenshots.
