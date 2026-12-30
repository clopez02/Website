# Local helpers

One codebase, two ways to run it:

* **Locally**, on the PC that has the vendor software, these helpers are the
  only part allowed to touch it. The site calls them on `127.0.0.1`, and each
  accepts a short, fixed list of actions.
* **Publicly**, the same site has no helper and no connection to any PC. It
  replays runs that really happened, saved under `public/runs/`.

One helper per platform, each on its own port:

| Helper | Platform | Port | State |
| --- | --- | --- | --- |
| `venus_helper` | Hamilton VENUS 6 | 8765 | Writes methods and runs them in VENUS simulation |
| `mm4_helper` | Dynamic Devices Method Manager 4 | 8766 | Writes and checks VVP worklists ([below](#dynamic-devices-method-manager-4)) |

Tecan EVO comes later; nothing here talks to it yet.

# Hamilton VENUS 6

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

### What a recording holds

`lab-automation/method-run@2`, the shape every platform helper writes:

| Field | What it is |
| --- | --- |
| `platform` | `{ id, name, software_version }` — who ran it. Version 1 had a `venus_version` string instead; publishing upgrades it. |
| `spec` | The whole `lab-automation/workflow-spec@1` document that was handed off, including `request.prompt`, the words the run started from, and any clarifying answers |
| `method` | Name, instrument-step count, the steps as built, and what was left out |
| `run` | Run guid, state, start and end |
| `trace` | The instrument trace, folder paths removed |
| `movement_checks` | Each step compared with what the run reported |

The replay screens show the prompt and the spec above the steps, so a run can be
read back to the sentence it came from.

## Tests

```powershell
cd C:\dev\Website
python -m unittest discover -s local/tests
```

They cover both helpers. The VENUS-facing class is replaced by a recorder and
nothing calls MM4, so they pass on a machine with neither installed.

## Settings

| Variable | Default |
| --- | --- |
| `VENUS_PYBRIDGE_DIR` | `C:\Program Files (x86)\Hamilton\PyBridge` |
| `VENUS_METHOD_OUT` | `C:\Program Files (x86)\Hamilton\Methods\PyBridge\site` |
| `VENUS_HELPER_WORK_DIR` | `.local-helper/` in this repository |
| `VENUS_API_BASE` | `http://localhost:42400/api/vector/v3` |

Before publishing vendor screenshots, traces or method files anywhere public,
check the VENUS licence terms.

# Dynamic Devices Method Manager 4

MM4 is **not installed on the PC this was written on**, so unlike the VENUS
helper, none of it has been run against the real software. Everything below
comes from Dynamic Devices' own documents, and the parts that depend on MM4
being there say so.

## What MM4 allows from outside its GUI

* **Worklists: a documented file format.** A VVP pipetting step has a "Data In"
  tab that takes per-channel instructions from a CSV file or from a method
  variable, and those override what the step's Pipettor tab says. The format is
  in "Method Manager 4: VVP Data In": cell A1 holds a code and the head size
  (`VI;12;8` for Aspirate, Dispense, Mix and LLD, `VMDI;12;8` for
  Multi-Dispense), MM4 checks both against the hardware at run time, and the
  rest of row 1 and column A are labels for the person reading it. A channel is
  `volume;lead air gap;trail air gap;residual`, and a Multi-Dispense channel is
  `Well;Volume`, several separated by `|`, each optionally `Plate:Well;Volume`
  from build 1.4.7545. This is the part an agent can write reliably, and it is
  what the helper does.
* **Creating a method: not through any API.** MM4's remote API has sixteen
  commands and none of them makes or edits a method. Methods are `.met` files;
  community projects read and write them, but we have no MM4 and no real method
  of Cyrus's to check that against, so the helper does not attempt it.
* **The remote API drives a method that already exists.** TCP, one JSON object
  each way per connection, default port 47000, switched on in MM4's settings
  (`TcpServerEnabled`, `TcpServerAddress`, `TcpServerPort`). Reading state needs
  nothing; `StartMethod`, `StopMethod`, `SetVariable`, `InitializeHardware`,
  `ConnectHardware` and `ClearErrors` need MM4's remote control password. MM4
  also requires a workspace loaded, devices initialized, user level "User", the
  E-stop clear, and the method's own "User Permission Level" flag.
* **Simulation: not settled, and not assumed.** `GetApplicationState` reports a
  `SimulationMode` flag, which the vendor document glosses as "the application
  is in test mode, not execute mode", and `NotExecutionMode` is the error for
  "the server is in Test mode and cannot execute a command". Read together that
  suggests a remote start is a real run, but the document does not say it
  outright, and the two community clients disagree in practice. Until that can
  be tried on a PC with MM4, this helper sends no command that starts anything.
* **The deck layout, the method and the Run button stay with the person.** The
  helper writes a worklist into a folder of its own; loading it into a step and
  running the method is done in MM4.

## What the MM4 helper will do, and nothing else

| Action | What it does |
| --- | --- |
| `health` | Whether MM4 is installed here, its workspaces, and what MM4 reports about itself if its TCP server is on |
| `check_spec` | What it still needs before it can write this worklist, as questions with suggestions |
| `create_worklist` | Writes a VVP Data In worklist, as a CSV file and as the one-line method variable, into one output folder |
| `list_worklists` / `get_worklist` | Reads back what this helper wrote |

* There is no action that starts, stops or changes anything on an instrument.
  Of MM4's sixteen remote commands the helper sends exactly one,
  `GetApplicationState`, which takes no password and changes nothing. It is
  sent only when `MM4_TCP_HOST` is set, and never otherwise.
* It binds to `127.0.0.1` and refuses requests from any web origin other than
  the local site, like the VENUS helper.
* Worklists are written only into `MM4_WORKLIST_OUT`, under a name the helper
  derives itself. Nothing is written into an MM4 workspace.
* Missing information is asked about, not filled in. A tip size or a plate
  layout nobody gave is a question, and the check that needed it is reported as
  a gap rather than a pass.

## The checks

They are the helper's own arithmetic, done again on the file as written, and
every report says so: a clean one is not a dry run on an instrument.

| Check | What it does |
| --- | --- |
| `round_trip` | Reads the file back the way MM4's format describes and compares it channel by channel with the intent |
| `volumes` | Which channels pipette, and that at least one does |
| `destinations` | Multi-Dispense wells exist on the plate they name |
| `head_offsets` | How many offset positions the head needs and how many dispenses it makes: the two numbers MM4's own "Test" button reports, so they can be compared directly |
| `tip_capacity` | Liquid plus air gaps against what the tip holds |
| `well_volumes` | What each well has drawn from or put into it, against the plate's well volume |

## Running it

Requires Python 3.12+. MM4 is not needed: without it, `health` says so and
everything else still works.

```powershell
cd C:\dev\Website\local
python -m mm4_helper.server            # http://127.0.0.1:8766
```

One worklist, end to end, from the command line:

```powershell
python run_worklist.py examples\mm4-worklist-normalization.json --variable
python run_worklist.py examples\mm4-worklist-multi-dispense.json
```

## MM4 settings

| Variable | Default |
| --- | --- |
| `MM4_EXE` | `C:\Program Files (x86)\Dynamic Devices\MethodManager4\MethodManager.DX.exe` |
| `MM4_DATA_PATH` | `C:\MethodManager4\Workspaces` |
| `MM4_WORKLIST_OUT` | `.local-helper/mm4-worklists/` in this repository |
| `MM4_HELPER_WORK_DIR` | `.local-helper/` in this repository |
| `MM4_TCP_HOST` | unset, so the helper does not look for MM4's TCP server |
| `MM4_TCP_PORT` | `47000` |

## What is left, for when MM4 is on a PC here

1. **Check the format against MM4.** Load a generated worklist into a VVP step,
   press Test on a Multi-Dispense, and compare MM4's offset and dispense counts
   with the `head_offsets` check. That is the one check built to be compared.
2. **Settle the simulation question.** Read `GetApplicationState` with MM4 in
   Test mode, and find out what a method started from MM4 itself in Test mode
   actually does.
3. **Wire the site to this helper**, the way the VENUS helper is wired: the
   planner's spec turned into per-channel volumes, then the worklist and its
   checks on screen. Not built yet; the helper is driven by its API and the
   command line for now.
4. **Native `.met` methods**, if Cyrus's own workspace and a couple of working
   methods can be exported to compare against.

Before publishing vendor screenshots, worklists or method files anywhere
public, check the Method Manager licence terms.

# Tecan Freedom EVOware

The EVOware helper has its own page: [evo_helper/README.md](evo_helper/README.md).
