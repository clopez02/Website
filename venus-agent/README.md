# VENUS agent

What an agent needs to know to write Hamilton VENUS 6 methods, kept as plain
text. The model does not remember earlier sessions, so this folder is its
memory: read it before writing a method, and update it after every task.

| Path | What it holds |
| --- | --- |
| [PLAYBOOK.md](PLAYBOOK.md) | Rules, verified facts about VENUS, and open questions |
| [TASKS.md](TASKS.md) | The practice tasks, their pass criteria and status |
| [examples/](examples/README.md) | Methods that passed, with their expected results |
| [lessons/](lessons/README.md) | One note per task: what failed and why |
| [MACHINE.md](MACHINE.md) | Everything tied to one PC, to be redone on another |

## Working order

1. Read `PLAYBOOK.md`, `MACHINE.md` and the lessons that match the job.
2. Start from the closest passing example.
3. Write the expected results before running anything.
4. Run in simulation only, and compare the trace with a script.
5. Save the example and the lesson. Move anything general into the playbook.
6. Confirm it in the windows too: open it in the Method Editor, run it from Run
   Control, and read the logs.

## Moving it

Copy the folder, then redo `MACHINE.md` for the new PC. To use it as a Claude
Code skill, add a `SKILL.md` with a name and description that points to this
README. Nothing else here depends on Claude.

Examples may contain step settings copied from Hamilton's own libraries. Check
the VENUS licence terms before publishing them.

## What is here now (2026-12-28)

- `tools/` - the generator and the checks, all Python:
  `hxcfg.py` reads Hamilton's key/value files, text or binary;
  `build_practice_deck.py` writes the practice layout;
  `hslgen.py` writes signed methods that call `MlStar::Step*`, with the expected results
  beside them; `hxbin.py` reads and patches a method's binary `.stp` and `.med`, and
  `hxtext.py` reads and writes their text form; `hslnative.py` builds a method the
  Method Editor can open, out of step blocks copied from Hamilton's own library;
  `dilution.py` holds the dilution formulas and `normalize.py` the normalization ones, with the
  settings a scientist changes; `venusrun.py` runs a method in simulation and keeps the
  trace; `check_trace.py` reconciles the two; `check_dilution.py` checks the dilution math
  against a real run; `t00_` to `t06_` build each task's method as HSL, and
  `t02_native.py` to `t14_native.py` build the same tasks as editor-native methods;
  `t07_native.py` also writes the sample worklists it is run against, and
  `t08_check.py` judges task 8's runs against the maths in `dilution.py`.
- `expected/` - what each method said it would do, written before its run.
- `runs/` - the trace of every run, as it came back.
- `examples/`, `lessons/` - what each task produced, and what it cost to learn.
- `methods/T01_Native/` - the probes from task 1, written by hand to work out what an
  editor-native method is made of.
- `worklists/` - the CSVs task 7 is run against: one good, four that must be refused,
  plus task 14's `big-volumes.csv`.
- `modules/` - the files task 12's five modules hand each other, from
  `uv-plate.csv` through to `daughter.csv`.
- `library/` - the agent's own HSL library, written by `tools/venus_lib.py`.
- `workcell/` - task 13's parameter file: one row, and the whole run follows it.
- `methods/T02_Native/` to `methods/T14_Native/` - tasks 2 to 14 as methods the Method
  Editor opens, every one of them run in simulation.
- `methods/` - a copy of everything the generator wrote into
  `C:\Program Files (x86)\Hamilton\Methods\VenusAgent\`: the practice layout, the
  deck map, and each task's signed `.hsl`. The methods run from the Hamilton folder,
  not from here; this copy is so the work survives the PC.
