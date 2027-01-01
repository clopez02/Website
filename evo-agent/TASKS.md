# Practice tasks

Status: **approved by Cyrus and run on 2026-12-28, in EVOware 2.8 with EVOsim.**
The answers in task 10 wait for Cyrus.

## Results

"Match" means `local/check_evo_run.py` found every well, volume, liquid class and tip
in EVOware's log as asked, and nothing extra.

| # | Result | Log or detail |
| --- | --- | --- |
| 0 | Passed | The log records the tip, well, plate, volume and class of every move |
| 1 | Passed | No red steps, steps unchanged by a save |
| 2 | Match, 1 transfer | `EVO_20261228_151826` |
| 3 | Match, 96 transfers in 12 passes | `EVO_20261228_151932`. A copy with one wrong volume failed the check, as it should |
| 4 | Match, 96 transfers | `EVO_20261228_154215` |
| 5a | Match for 8, 20 and 96 samples | 96: `EVO_20261228_153458`. A refused file picks up no tips |
| 5b | Match, 41 transfers | `EVO_20261228_153956`. Three wells were flagged and left out |
| 6 | Match for 8, 20 and 96 samples | 20 samples to 2 plates: `EVO_20261228_154625`. 250 uL and 4 plates were refused |
| 7 | Match, 8 transfers, with a limit | `EVO_20261228_162133`, the same moves as `EVO_20261228_155805`, started by hand. The API cannot set the values: the script's own steps overwrite them, so the helper writes them in (`"unattended": true`). After EVOware is opened, two boxes still need a click: the sign-in and "System initialization required" |
| 8 | Match, 80 transfers and 40 mixes, in order | `EVO_20261228_154848` |
| 9 | Passed, with a limit | Task 11 calls three parts as subroutines. A part's own file has no questions, so to run it alone the helper writes a separate script from the same part |
| 10 | **Waiting** | Proposed answers written, not agreed. Not tried on local Qwen |
| 11 | Match, 183 transfers and 152 tips, in order | `EVO_20261228_155150`. A wrong volume in the file stopped it with no tip picked up: `EVO_20261228_155624`. It is native only: the native script reads the file itself, so it needs no worklist |
| 12 | Match, native and worklist (2026-12-30) | Full plate with A2 as a dropout and H12 filled, one to three passes: 133 transfers, 88 tips, log and reports match, `EVO_20261230_155139`. 12 samples with up to four passes: 32 transfers, 12 tips, `EVO_20261230_153903`. Worklist: 23 transfers, 11 tips, `EVO_20261230_160157`. A 2500 uL line in the file stopped it with no tip picked up: `EVO_20261230_160107`. A count of 95 on that plate is refused in the tests, not tried in EVOware. The first full plate run stopped at a 1000 uL transfer, because the syringe holds less |

After Cyrus's answers of 2026-12-31 (start-up values, read plates, worklist file), run the same day:

| What | Result | Log |
| --- | --- | --- |
| 8 channels, 12 samples, 1 in 200, duplicate, start-up menu | Match, 84 transfers, 48 tips, log and reports | `EVO_20261231_141952` |
| 8 channels, 10 samples, 1 in 50, triplicate, values from `screen_dilution`, API | Match, 90 transfers, 24 tips, log and reports | `EVO_20261231_142254` |
| Two sample plates in duplicate, with three read plates on the deck | Stopped with no tip picked up | `EVO_20261231_141922` |
| Worklist from `evo-moves.csv` | Match, 8 transfers | `EVO_20261231_142454` |
| MCA96, 384, two plates in duplicate, 1 in 100, API | Match, 51 head moves, log and reports | `EVO_20261231_142526` |
| MCA96, 96, two plates in duplicate, 1 in 200, start-up menu, tips loaded again half way | All 51 head moves match in the log, and all four reports match. The log has no "end of script" answer, because our starter stopped asking when the "load new tips" box came up. The reports come from the script's last step, so it did get there | `EVO_20261231_142653` |
| Task 13: two plates in duplicate, 1 in 200, 2 minute reads, start-up menu | Match: 59 head and RoMa moves, four reads of 120 s, 11 or 22 head steps during each of the first three, 768 dispenses in the reports, four files of made-up readings. The plates go to EVOware's Sunrise, over a made-up RoMa path | `EVO_20261231_163522` |
| Task 13: the same through the API, 1 minute reads | Match, with the Sunrise's door open for every move and closed for every read | `EVO_20261231_162517` |
| Task 13, the same with 1 minute reads, API | The log matches. The reports missed the buffer on three plates, fixed in the run above | `EVO_20261231_152439` |
| Task 15: six wells into one, 1200 uL, 1000 uL tips, mixed | Match, log and reports: 6 transfers, 7 tips, one 600 uL mix | `EVO_20261231_201644` |
| Task 15: the same with 200 uL tips | Match, log and reports: 10 transfers in two passes, 7 tips, one 192 uL mix | `EVO_20261231_201920` |
| Task 15: the same as a worklist, not mixed | Match, log only: 10 transfers, 6 tips | `EVO_20261231_202341` |
| Cherry pick from the Logistics agent's spec | Match, log and report: 6 aspirates, 1 shared dispense, 6 tips | `EVO_20261231_202547` |

Rule 5 (save in the editor, run again) was done on the task 6 script, and the run
still matched. The task 1 and 11 scripts were saved and their steps compared, not run
again. The others have not had this check.
Rule 7 was not done for each task. `recommend_output` was tried on the task 10 requests.

The tasks go from "does EVOware accept one generated step" to a method an
operator can run from a file. They cover all three outputs, plus the fourth
choice, "let us decide".

## Checks that apply to every task

1. The expected wells, channels, volumes and tips are written before the run.
2. EVOware opens the script with no step marked red.
3. The simulation finishes, and a script compares the EVOware log with the
   expected results. The agent does not judge its own log by eye.
   For the picture, EVOsim is opened first, then EVOware (Cyrus, 2026-12-28).
4. A copy with one wrong volume must fail that comparison.
5. Each script is opened, saved in the Script Editor, and run again. It must
   still pass, because end users will edit these.
6. From task 3 on, repeated blocks where a loop would do are a failure.
7. Each task records which output `recommend_output` chose, and whether that
   turned out right.

After three failed attempts at the same problem, the agent stops and reports.

## The list

| # | Task | Output | Passes when |
| --- | --- | --- | --- |
| 0 | **Simulation route.** Open EVOware offline with Cyrus signed in. Find out what the log records, and whether the API can start a script in that window | - | An empty script runs, and we know which log lines carry wells and volumes |
| 1 | **Does the editor accept our script?** Open `Stamp a plate` in the Script Editor, save it, and compare the file before and after | Native | No red steps, and the steps are unchanged after the save |
| 2 | **One channel, one well.** 50 uL, A1 to A1, new tip | Native | Log matches |
| 3 | **Whole plate in a loop.** 96 wells, 8 channels | Native | 12 passes in the log from one loop, 96 tips used |
| 4 | **Same plate from a worklist.** Learn the Worklist step by adding one by hand, then load a generated `.gwl` | Worklist | Same wells and volumes as task 3 |
| 5a | **Normalization from a CSV, native.** Asked for by Cyrus. Open `Normalize from CSV`. The script asks for nSamples, then a VBScript step reads the diluent volumes from the file, eight at a time | Native | Log matches the CSV for 8, 20 and 96 samples. A CSV with a missing well, or a volume out of range, stops the script before a tip is picked up |
| 5b | **Normalization from a worklist.** Volumes calculated from a CSV of concentrations, with wells under 3 uL flagged and not pipetted | Worklist | Log matches the calculated volumes |
| 6 | **More start-up questions.** Volume and plate count as well as sample count, with limits | Native | 8, 20 and 96 samples pass, and an out-of-range answer is refused |
| 7 | **Same script, no person.** The API sets those variables and starts it | API | Same log as task 6 for the same inputs |
| 8 | **Serial dilution** along a plate, with mixing. Volumes are variables | Native | Every step's volume matches, and no transfer is under the liquid class's lowest volume |
| 9 | **Reusable parts.** Tasks 5a and 8 become subroutines that other scripts call | Native | A parent script runs both, and each still runs alone |
| 10 | **Let us decide.** [Ten written requests](examples/let-us-decide.md), with the right output agreed with Cyrus first | All | The agent picks the agreed output, or asks the right question |
| 11 | **Workcell method.** Normalize, dilute, then stamp read plates, driven by one file | Native and worklist | The full log matches, and a wrong file is refused before anything moves |
| 12 | **Volumes over one transfer.** Asked for by Cyrus for every agent. Split a volume that one tip cannot hold, such as 1500 uL, and keep the same tips while source and destination stay the same. See "Sample count, dropouts and split volumes" in the [playbook](PLAYBOOK.md) | Native and worklist | In the log and the exported reports: every well gets its full volume, at n = 12, 95 with a dropout, and 96, with one, two and mixed numbers of passes. A dropout gets 0 uL and H12 is not skipped. No extra tips for the repeat passes |
| 13 | **Read one plate while the next is prepared.** Asked for by Cyrus for every agent. Dilute into read plates, RoMa to the reader, read for 1 to 5 minutes, prepare the next plate during the read, bring the plate back, load the next, repeat. The read is mimicked: see "Reading plates" in the [playbook](PLAYBOOK.md) | Native | In the log: every plate goes in once and comes back to its own place, stays at least the read time, and all but the last read overlap with pipetting. Volumes match, and there is one file of readings for each plate |
| 14 | **Normalize from the readings.** Later, Cyrus says. A VBScript or Python step turns absorbance into volumes, and the script pipettes them | Native | Not started |
| 15 | **Pool picks.** Ran for one pool, native and as a worklist. Still open: several pools, and the picks from a file. Asked for by Cyrus for every agent (passed on by the coordinator, 2027-01-01). Take picks from several source wells and combine them in one destination vessel, instead of keeping each pick in its own well. Start from a file of picks (source, well, volume, pool), since they change from run to run. New tip for each source well, one aspirate for each dispense, and a final mix with a clean tip if asked | Worklist, and native from the same file | In the log and the exported reports: every pick is drawn once at its own volume, no tip goes into two sources, and each pool holds the sum of its picks and nothing else. Refused before a tip is picked up: a pool over what its vessel holds, a well picked twice without being asked for, or a pick above what the source holds. Tried with one and several pools, unequal volumes, and a small vessel that one channel at a time can reach |

## How "let us decide" chooses

First draft, *untested*:

- Wells or volumes change from run to run, or come from a file: **worklist**.
- A scientist or operator will open and change it: **editor-native**.
- Other software starts it: **API**. On EVOware this is the same `.esc` file, so
  choosing it does not cost the user an editable script.
- Files and people both: an editor-native script that reads the CSV itself (task
  5a), or one that loads a worklist.
- Nothing decides it: **editor-native**, because it is the easiest to hand over.

## What these cannot prove

Simulation does not show liquid level detection, clots, accuracy, or whether a
liquid class suits the liquid. EVOsim reports out-of-range moves and nothing else.
