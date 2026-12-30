# What a C# script can reach: `IMMApp`

Every member of `IMMApp`, read from `MMScriptObjects.dll` on 2026-12-29
(MM4 1.4.9557.23773). A `Run Script` step hands this to `Execute(IMMApp app)`.
Tags are the playbook's: **Ran** means used successfully here.

Used so far: `OutputMsg`, `GetVariableValue`, `SetVariable`, `IsExecuteMode`,
`WorkspaceScriptsPath`. See [`lessons/09`](../lessons/09-a-script-step.md).

## The ones that change what is possible

| | |
| --- | --- |
| `OutputMsg(message, isError)` | **Ran.** Writes into the run log, which is what makes a script checkable from outside. |
| `IsExecuteMode` | **Ran.** Test mode or the real instrument. Use it in anything that moves. |
| `IsStopSignal`, `QuitOnStopSignal` | **Untested.** Cooperative stop for a long script. |
| `AddPlateToWorktable`, `RemovePlateFromWorktable`, `SetBarcode`, `GetBarcode`, `QueryPlateName` | **Ran**, all five. **The worktable can be built from code at run time.** See below. `MovePlate` is still **Untested** -- it moves a plate with the gripper, so it is not a simulation-safe probe. |
| `GetMMServerVariable`, `GetMMServerMethodState`, `GetMMServerApplicationState`, `GetMMServerInput`, `QueryMMServerWorktable*` | **Untested.** A script can drive *another* MM4 instrument over the same remote API this agent uses. |
| `ExecuteMM4Script(path)` | **Untested.** A script can call another script. |
| `GetVariableValue(name)` | **Ran.** **Throws** for a name the workspace does not have; catch it. |
| `SetVariable(name, value)` | **Ran.** Three overloads: `String`, `Int32`, and `Double` with a format. Cannot create a variable that does not exist. |

## Building the worktable from code

**Ran, 2026-12-29**, by `scripts/AGENT_Probe_Worktable.cs` against device
`Lynx`, worktable `Left`. The probe added a plate, named it, gave it a
barcode, read both back, then removed it, leaving the worktable as found:

```
PROBE: AddPlateToWorktable returned 'AgentProbePlate'
PROBE: SetBarcode ok
PROBE: GetBarcode -> 'AGENTBC001'
PROBE: QueryPlateName returned 1 row(s)
PROBE:    AgentProbePlate;AGENTBC001;Loc_10;0;True
PROBE: RemovePlateFromWorktable ok -- worktable left as found
```

So a deck does **not** have to be drawn in the editor first. A script can
place labware by location and type, name it, and attach the barcode -- which
is what the four-plate design needs, and what would let the website accept an
uploaded worktable and build it.

`QueryPlateName` answers `name;barcode;location;?;True`. What the fourth
field counts is **Untested**.

The device and worktable names are not guessable: they are `Lynx` and `Left`
here, and they appear in a method's worktable map and in the run log.

## Everything, as declared

| Member | Returns |
| --- | --- |
﻿| AddPlateToWorktable(String deviceName, String worktableName, String locationName, String labwareTypeName, String newPlateName) | String |
| AxisMoveTo(String deviceName, String axisName, String axisSpeed, String motionType, Double targetPosition, Boolean waitForCompletion) | Void |
| ExecuteMM4Script(String path) | Void |
| FormatTimestamp(DateTime dateTime) | String |
| get_Email() | String |
| get_IsExecuteMode() | Boolean |
| get_IsStopSignal() | Boolean |
| get_ObjectCache() | IMMObjCache |
| get_PermissionLevel() | String |
| get_ScriptName() | String |
| get_ScriptPath() | String |
| get_Username() | String |
| get_WorkspaceName() | String |
| get_WorkspaceOutputPath() | String |
| get_WorkspaceScriptsPath() | String |
| GetAxisReady(String deviceName, String axisName, MMAxisMotionResult& motionResult) | MMAxisQueryResult |
| GetBarcode(String deviceName, String worktableName, String plateName) | String |
| GetInputState(String inputName) | String |
| GetLocationCoordinates(String deviceName, String worktableName, String locationName, Double& posX, Double& posY, Double& posZ) | Boolean |
| GetMMServerApplicationState(String serverName, MM4RemoteApplicationState& applicationState, String& workspaceName, String& worktableFullNames) | MM4RemoteError |
| GetMMServerInput(String serverName, String inputName, Boolean& active) | MM4RemoteError |
| GetMMServerMethodState(String serverName, String& activeMethodName, MM4RemoteMethodState& methodState) | MM4RemoteError |
| GetMMServerVariable(String serverName, String variableName, String& value) | MM4RemoteError |
| GetOutputState(String outputName) | String |
| GetVariableAsDouble(String variableName) | Double |
| GetVariableValue(String variableName) | String |
| MovePlate(String deviceName, String worktableName, String plateName, String sourceLocationName, String destinationLocationName) | Void |
| OutputMsg(String message, Boolean isError) | Void |
| ParseTimestamp(String timestamp) | DateTime |
| QueryAxesPositions(String deviceName, String[] axes) | Double[] |
| QueryAxisPosition(String deviceName, String axis) | Double |
| QueryBarcode(String deviceName, String worktableName, String barcode) | String[] |
| QueryLocationStack(String deviceName, String worktableName, String locationName) | String[] |
| QueryMMServerWorktableBarcode(String serverName, String worktableFullName, String barCode, String& queryResults) | MM4RemoteError |
| QueryMMServerWorktableLocation(String serverName, String worktableFullName, String locationName, String& queryResults) | MM4RemoteError |
| QueryMMServerWorktablePlate(String serverName, String worktableFullName, String plateName, String& queryResults) | MM4RemoteError |
| QueryPlateName(String deviceName, String worktableName, String plateName) | String[] |
| QuitOnStopSignal() | Void |
| RemovePlateFromWorktable(String deviceName, String worktableName, String plateName) | Void |
| SetBarcode(String deviceName, String worktableName, String plateName, String barcode) | Void |
| SetLocationCoordinates(String deviceName, String worktableName, String locationName, Double posX, Double posY, Double posZ) | Boolean |
| SetOutputState(String outputName, String newStateParam) | Void |
| SetVariable(String variableName, Int32 variableValue) | Void |
| SetVariable(String variableName, Double variableValue, String format) | Void |
| SetVariable(String variableName, String variableValue) | Void |
| ShiftLocationsCoordinatesXYZ(String deviceName, String worktableName, String[] locationNames, Double offsetX, Double offsetY, Double offsetZ) | Boolean |
| TryParseVariableAsDouble(String variableName, Double& varValue) | Boolean |
| VVPAbort(String vvpName) | Void |
| VVPAbort1(String vvpName) | Void |
| VVPChannelValvesControl(String vvpName, Byte[] addr, Boolean open) | Void |
| VVPChannelValvesControl1(String vvpName, Byte[] addr, Boolean open) | Void |
| VVPFlowCurve(String vvpName, List`1 channels, Int32 startDiagPoint) | Dictionary`2 |
| VVPGetByStringCommand(String vvpName, String command, Byte[] addr) | Int32[] |
| VVPGetByStringCommand1(String vvpName, String command, Byte[] addr) | Int32[] |
| VVPGetCommand(String vvpName, String command, Byte deviceAddress, Byte channelNumber) | Int32 |
| VVPGetCommand1(String vvpName, String command, Byte deviceAddress, Byte channelNumber) | Int32 |
| VVPGetNegativePressure(String vvpName) | Double |
| VVPGetNegativePressure1(String vvpName) | Double |
| VVPGetPositivePressure(String vvpName) | Double |
| VVPGetPositivePressure1(String vvpName) | Double |
| VVPGetPressure(String vvpName, Boolean vacuum) | Double |
| VVPGetPressure1(String vvpName, Boolean vacuum) | Double |
| VVPHeadPressureValveControl(String vvpName, Boolean open) | Void |
| VVPHeadPressureValveControl1(String vvpName, Boolean open) | Void |
| VVPReadInputPressure(String vvpName, Byte[] addr) | Int32[] |
| VVPReadInputPressure1(String vvpName, Byte[] addr) | Int32[] |
| VVPSetByStringCommand(String vvpName, String command, Byte[] addr, Int32[] value) | Void |
| VVPSetByStringCommand1(String vvpName, String command, Byte[] addr, Int32[] value) | Void |
| VVPSetCommand(String vvpName, String command, Byte deviceAddress, Byte channelNumber, Int32 data) | Void |
| VVPSetCommand1(String vvpName, String command, Byte deviceAddress, Byte channelNumber, Int32 data) | Void |
| VVPSetNegativePressure(String vvpName, Int32 pressure, Boolean newController) | Void |
| VVPSetNegativePressure1(String vvpName, Int32 pressure, Boolean newController) | Void |
| VVPSetPositivePressure(String vvpName, Int32 pressure, Boolean newController) | Void |
| VVPSetPositivePressure1(String vvpName, Int32 pressure, Boolean newController) | Void |
| VVPSetPressure(String vvpName, Double pressure) | Void |
| VVPSetPressure1(String vvpName, Double pressure) | Void |
| VVPTogglePressureSwitchValve(String vvpName, Boolean positivePressure) | Void |
| VVPTogglePressureSwitchValve1(String vvpName, Boolean positivePressure) | Void |
| VVPTrigger(String vvpName) | Void |
| VVPTrigger1(String vvpName) | Void |
| VVPVent(String vvpName, Boolean wait, Boolean pressureOnly, Boolean vacuumOnly) | Void |
| VVPVent1(String vvpName, Boolean wait, Boolean pressureOnly, Boolean vacuumOnly) | Void |
| Email (property) | String |
| IsExecuteMode (property) | Boolean |
| IsStopSignal (property) | Boolean |
| ObjectCache (property) | IMMObjCache |
| PermissionLevel (property) | String |
| ScriptName (property) | String |
| ScriptPath (property) | String |
| Username (property) | String |
| WorkspaceName (property) | String |
| WorkspaceOutputPath (property) | String |
| WorkspaceScriptsPath (property) | String |

## Not here

There is no way to create a workspace variable, and no way to open, save or
close a method. Both are editor-only.
