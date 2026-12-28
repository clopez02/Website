# Local helper

One codebase, two ways to run it:

* **Locally**, on the PC that has the vendor software, this helper is the only
  part allowed to touch it. The site calls it on `127.0.0.1`, and it accepts a
  short, fixed list of actions.
* **Publicly**, the same site has no helper and no connection to any PC. It
  replays runs that really happened, saved under `public/runs/`.

Hamilton VENUS 6 is the platform wired up first. Tecan EVO and Dynamic Devices
Method Manager come later; nothing here talks to them yet.

## What the helper will do, and nothing else

| Action | What it does |
| --- | --- |
| `health` | VENUS version, whether it is in simulation, whether method creation is available |
| `create_method` | Writes a VENUS method (`.hsl` + `.stp`) from a workflow spec, into one output folder |
| `run_simulation` | Runs a method **this helper created**, in VENUS simulation, and returns the trace |
| `list_runs` / `get_run` | Reads back the runs recorded in its working folder |

There is no "run this file", no "open this path" and no shell action, so a
prompt that asks for one has nothing to call. The other limits:

* It binds to `127.0.0.1`, so nothing off the PC can reach it, and it refuses
  requests from any web origin other than the local site.
* `run_simulation` takes a method id the helper itself minted in this session,
  never a path.
* It refuses to start a run while VENUS is configured for a real instrument.
  (`VENUS_ALLOW_INSTRUMENT` exists as an explicit, deliberate override; the
  site never sets it.)
* Generated methods go only into `VENUS_METHOD_OUT`
  (default `C:\Program Files (x86)\Hamilton\Methods\PyBridge\site`), a folder of
  its own. Existing Hamilton files are left alone.
* Recordings go into `.local-helper/` in this repository, which git ignores.

## What VENUS 6.4 actually allows from outside the GUI

Checked on this PC (VENUS 6.4.0.1914), not assumed:

* **Running and simulating a method: yes, supported by Hamilton.** VENUS 6 ships
  a WebAPI host as a Windows service, REST on `http://localhost:42400/api/vector/v3`
  (`analyze`, `load`, `execution/input`, `start`, `run-state`, run history, trace).
  Its own docs are at `http://localhost:42400/swagger/index.html`. Simulation is a
  flag on load, and `system/configuration/simulation` reports how VENUS is set up.
* **Creating a method file: not an API.** VENUS has no supported "make me a
  method" interface; the Method Editor is a GUI. What works is writing the method
  files directly: an `.hsl` that calls step GUIDs, plus an `.stp` holding each
  step's parameters, with the checksum footer VENUS verifies. The helper does that
  through Hamilton's `PyBridge` package on this PC, which clones step parameters
  that were built and accepted in the Method Editor and swaps the sequences and
  volumes. So the parameters VENUS sees are ones it already accepted.
* **The deck layout is still made in the GUI.** Methods here run against the
  existing `DNA_Formulation_Workcell` layout, and a spec that names labware not on
  that deck is reported as a gap rather than invented.
* **Off-deck devices (reader, sealer, incubator) are not simulated.** Those steps
  are recorded in the run as markers at the point where they belong.

## Running it

Requires Python 3.12+ and, for anything beyond `health`, VENUS 6 on the same PC.

```powershell
cd C:\dev\Website
.\scripts\Start-Site.ps1              # helper + site + browser, then -Stop to end it
```

Or by hand:

```powershell
cd C:\dev\Website\local
python -m venus_helper.server          # http://127.0.0.1:8765
```

Then start the site (`npm run dev` in the repository root) and open
<http://localhost:8787>. The **Method runs** section says which mode it is in.

One spec, end to end, from the command line:

```powershell
python run_spec.py examples\spec-mp-to-dp-dilution.json
python run_spec.py examples\spec-mp-to-dp-dilution.json --publish
```

`--publish` copies the run into `public/runs/` and rebuilds `public/runs/index.json`,
which is what the public site replays. Local folder paths are stripped on the way
out. Only runs that happened are published: there is no way here to write a
recording of a run that did not take place.

## Tests

```powershell
cd C:\dev\Website
python -m unittest discover -s local/tests
```

They replace the VENUS-facing class with a recorder, so they pass on a machine
with no VENUS installed.

## Settings

| Variable | Default |
| --- | --- |
| `VENUS_PYBRIDGE_DIR` | `C:\Program Files (x86)\Hamilton\PyBridge` |
| `VENUS_METHOD_OUT` | `C:\Program Files (x86)\Hamilton\Methods\PyBridge\site` |
| `VENUS_HELPER_WORK_DIR` | `.local-helper/` in this repository |
| `VENUS_API_BASE` | `http://localhost:42400/api/vector/v3` |

Before publishing vendor screenshots, traces or method files anywhere public,
check the VENUS licence terms.
