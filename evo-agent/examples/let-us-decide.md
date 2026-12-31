# Task 10: ten "let us decide" requests

Status: **4 and 9 follow what Cyrus said. The other eight are proposed, and Cyrus did not comment on them.** The chooser
gives these answers when a person fills in the facts. Whether local Qwen can read the
facts out of the sentence is *Untested*.

| # | Request | Proposed output | Still to ask |
| --- | --- | --- | --- |
| 1 | Copy 50 uL from mother plate 1 into read plate 1, all 96 wells. We do it every Monday and the techs like to see the steps. | Native script | Nothing |
| 2 | Our LIMS spits out a CSV of diluent volumes for each batch. Nobody touches the method, they just press run. | Worklist | Nothing |
| 3 | Normalize up to 96 samples from a CSV. The scientists want to be able to change the liquid class themselves. | Native script that reads the CSV | Nothing |
| 4 | The scheduler has to start this at 2 am with the sample count it is given. The steps never change. | Native script with one start-up menu, started through the API | Nothing |
| 5 | 1 to 4 serial dilution across six columns, and let me choose the volumes when it starts. | Native script | Will a scientist or operator open and change it in EVOware?; Will other software start it, such as a scheduler or the website? |
| 6 | Cherry-pick about 60 hits out of three plates. The picks are different every time. | Worklist | Nothing |
| 7 | The website should start the normalization, but the lab must be able to open and edit it in EVOware. | Native script, started through the API | Nothing |
| 8 | Stamp the intermediate plate into two or three read plates, depending on the day. | Native script | Will a scientist or operator open and change it in EVOware? |
| 9 | Move samples from tubes to a plate. | Worklist from a file with labels, wells and volumes | The file |
| 10 | The robot server gets a fresh pick list from the database and has to run it with nobody there. | Worklist, started through the API | Nothing |

## What Cyrus said (31 December 2026)

- **Native scripts:** the scientist sets the number of plates, read plates (two or three are averaged) and the dilution factor at
  start-up, and with 8 channels the number of wells.
- **API:** the same values come from the user's prompt, which is screened for them and for the instrument (8 channels or 96, RoMa
  for the wafers).
- **9:** the file is required, and says how many, what volume, and the source and destination labels and wells.

## What Cyrus said (29 December 2026)

- **4:** people will change the bounds. Ask in one start-up menu: dilution factor (for example 10 to
  1600), and samples per plate for the 8 channels (0 skips a plate) or the number of plates for the
  MCA96. The website creates the request, simulates it, and returns the file, its contents and the results.
- **9:** a worklist from a file, because wells and volumes can change. Without a file, one to one:
  tube 1 to A1, tube 2 to B1.
- **Plate reading dilutions:** 200 uL total in a 96 well plate (1 in 100 is 2 uL of sample and 198 uL of
  buffer), 100 uL in a 384. Both are base settings in the method.
- **Dilution math:** worked out from the dilution factor in simple steps at the top, with a `baseDF` of 40 for two steps.
  Every agent uses the same settings and logic. See the playbook.
- **96 channels:** two stacks of 8 nested 200 uL tip layers are fine for 2 uL and up, unless the request says otherwise.
  Loading them and discarding their wafer is a part of its own that many methods use.
- **Nested tips need a RoMa** to throw the wafer away. Use them only when the user has confirmed one.
- **The deck:** any setup is allowed, and some users have fixed grid positions. Ask for it when it is not given.
