# Task 10: ten "let us decide" requests

Status: **proposed answers, waiting for Cyrus to agree or correct them.** The chooser
gives these answers when a person fills in the facts. Whether local Qwen can read the
facts out of the sentence is *Untested*.

| # | Request | Proposed output | Still to ask |
| --- | --- | --- | --- |
| 1 | Copy 50 uL from mother plate 1 into read plate 1, all 96 wells. We do it every Monday and the techs like to see the steps. | Native script | Nothing |
| 2 | Our LIMS spits out a CSV of diluent volumes for each batch. Nobody touches the method, they just press run. | Worklist | Nothing |
| 3 | Normalize up to 96 samples from a CSV. The scientists want to be able to change the liquid class themselves. | Native script that reads the CSV | Nothing |
| 4 | The scheduler has to start this at 2 am with the sample count it is given. The steps never change. | API | Nothing |
| 5 | 1 to 4 serial dilution across six columns, and let me choose the volumes when it starts. | Native script | Will a scientist or operator open and change it in EVOware?; Will other software start it, such as a scheduler or the website? |
| 6 | Cherry-pick about 60 hits out of three plates. The picks are different every time. | Worklist | Nothing |
| 7 | The website should start the normalization, but the lab must be able to open and edit it in EVOware. | Native script, started through the API | Nothing |
| 8 | Stamp the intermediate plate into two or three read plates, depending on the day. | Native script | Will a scientist or operator open and change it in EVOware? |
| 9 | Move samples from tubes to a plate. | Ask first | Do the wells or volumes change from run to run, or come from a file?; Will a scientist or operator open and change it in EVOware?; Will other software start it, such as a scheduler or the website? |
| 10 | The robot server gets a fresh pick list from the database and has to run it with nobody there. | Worklist, started through the API | Nothing |

## What Cyrus said (29 December 2026)

- **4:** people will change the bounds. Ask in one start-up menu: dilution factor (for example 10 to
  1600), and samples per plate for the 8 channels (0 skips a plate) or the number of plates for the
  MCA96. The website creates the request, simulates it, and returns the file, its contents and the results.
- **9:** a worklist from a file, because wells and volumes can change. Without a file, one to one:
  tube 1 to A1, tube 2 to B1.
- The table above and `evo-let-us-decide.json` are not updated for this yet.
