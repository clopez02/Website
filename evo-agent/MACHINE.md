# This PC

Redo this page when the folder moves to another PC. Checked 2026-12-28.

| Item | Value |
| --- | --- |
| EVOware | 2.8 SP4 (2.8.36.69), Standard and Plus |
| FluentControl | Not installed |
| Program folder | `C:\Program Files (x86)\Tecan\EVOware` |
| Scripts, labware, liquid classes | `C:\ProgramData\Tecan\EVOware\database` |
| Logs | `C:\ProgramData\Tecan\EVOware\AuditTrail\log` |
| Simulator | EVOsim. Since 2026-12-28 an EVO 200 with a LiHa of 8 tips, an MCA96 with gripper, and a RoMa (`simulation\current.esm`). Before, only the LiHa |
| Arm | Set to disposable tips on 2026-12-28 for the practice tasks (was fixed tips) |
| Devices started | Only Instrument, LiHa, Notification Service, Process Starter and Process Script. The rest were unticked in Configure, because each one that cannot start stops a run. The MCA96 ran without being ticked |
| Dongle | None. A log from 2024-12-25 shows `DEMO`, then `SIM` with EVOsim running |
| Sign-in | EVOware asks for a user name and password. Cyrus signs in to their own account. The agent uses `agent`, which Cyrus made for it: not an administrator, no password |
| Reinstall | 2026-12-28, with all features. If a device causes an odd conflict, Cyrus may need to switch it off in Configure |
| API | `Evoapi.exe`, 32-bit COM, so it needs 32-bit PowerShell |
| Worktable used | `NewScript1.esc`, Cyrus's: 33 carriers, 40 labware, no steps |
| Agent's script folder | `database\scripts\EvoAgent` |

On that worktable: 1000, 200 and 50 uL filter tips (LiHa), six tube racks, two
mother plates and an intermediate plate (deep well), buffer troughs BS1 to BS5,
nine deep well stamp plates, three OD read plates, a PCR plate and two 24 well
culture plates. Used tips go to the label `Waste`.

The examples assume 8 channels, which matches the simulator's setup above.
