# EVO helper

Writes EVOware worklists and native scripts on this PC, and checks them. It
**never signs in to EVOware and never runs a script**; there is no simulate
action yet. What it knows about EVOware, and how, is in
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

| Action | What it does |
| --- | --- |
| `health`, `read_worktable` | What is installed, and the labware on a script's worktable |
| `check_spec` | What is still missing, as questions with suggestions from this PC |
| `recommend_output` | Worklist, native script or API, with reasons |
| `create_worklist` | Writes a `.gwl` into `.local-helper/evo-worklists/` |
| `create_script` | Writes an `.esc` into `database\scripts\EvoAgent\` through EVOware's own API, on a copy of a worktable that has no steps |
| `list_outputs`, `get_output` | What this helper wrote |

- It binds to `127.0.0.1` and refuses web origins other than the local site.
- A script with a problem is not saved. A worklist is saved with the problem shown.
- Every check is the helper's own reading of the file, and says so. Well volumes
  are always reported as not checked.

One tip per transfer, one LiHa, disposable tips. Not covered: fixed tips, washing,
multi-dispense, mixing, the RoMa and MCA arms, and devices.

Settings: `EVOWARE_DIR`, `EVOWARE_DATABASE`, `EVO_WORKLIST_OUT`, `EVO_HELPER_WORK_DIR`.

Tests: `python -m unittest discover -s local/tests`. Three of them need EVOware and
Cyrus's `NewScript1.esc`; they save two scripts through the API and delete them.

Check Tecan's licence terms before publishing scripts, logs or screenshots.
