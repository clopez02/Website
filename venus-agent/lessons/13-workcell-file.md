# 13. The workcell run, driven by a file

No dialog anywhere in the method. It reads one row of `workcell/params.csv`,
decides how many strokes the volume needs, checks what it was handed, and
only then initializes.

Written by `tools/t13_workcell.py`. Expected results in
`expected/T13_Workcell.json`, written before any of the runs. Four runs:
`runs/T13_Workcell_*.json`.

| Set | File says | Strokes | Picked and placed | Verdict |
|---|---|---|---|---|
| a | 120 uL, MP01, OD_Active | 40, 40, 40 | OD_Active, then Handoff_Read | pass |
| b | 50 uL, MP02, CC_Active | 50 | CC_Active, then Handoff_Read | pass |
| c | 200 uL, MP01, CC_Active | 50, 50, 50, 50 | CC_Active, then Handoff_Read | pass |
| bad | 120 uL, MP01, target 3 | none | nothing moved | refused before Initialize |

> The file asks for target 3. There are two, 1 and 2.

Each trace was compared with its expected result on all three counts: the
stroke volumes, which plate the head drew from, and where the iSWAP put the
plate down. No dialog appears in any of them.

## What this taught

- **A parameter file is a worklist with one row.** The same File: Open and
  File: Read as task 7, so nothing new was needed to drive a whole run from
  a file rather than a person.
- **A file can be wrong in ways a menu cannot.** A dialog with a spin box
  cannot offer target 3; a file can, so every value out of a file needs the
  same check an operator's entry would get. All five checks here run before
  Initialize.
- **A sequence still cannot be chosen by a variable**, so two source plates
  and two targets mean four `if` blocks around four steps. This is the
  pattern from task 8's last stage and it does not scale: a list of plates
  would want the labware chosen at run time, which is the open question
  under task 12.
- The method keeps task 10's abort handler, so an interrupted workcell run
  still ejects its tips.

## Still open

- The workcell database (`wc` schema on `localhost\HAMILTON`) is the other
  source the task names, and has not been touched. The file was built first
  because it can be read and diffed; the database is the next step if Cyrus
  wants the parameters to come from where the workcell already keeps them.
