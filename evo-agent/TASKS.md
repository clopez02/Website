# Practice tasks

Status: **draft, waiting for Cyrus's review. No task has been run.**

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
