# Generate a Dynamic Devices Method Manager method

Write a Method Manager method for the Lynx, with its deck layout and liquid handling parameters for the workflow below.

The attached `workflow-spec.json` (schema `lab-automation/workflow-spec@1`) is the source of truth. It was drafted by an AI model (claude-opus-5-6) and reviewed by the requester through clarifying questions.

## Workflow
**Cherry-pick six wells of cells into a new plate**: Six picks of 100 to 300 µL from a deep-well plate into column 1 of a new Costar plate, one tip for each pick.

What the requester typed: I'd like to take 200uL of A1, A7 and 300uL of B5, C6, and 100uL of H2, H4 and place them in a new vessel.

What we understood: Cherry-pick cells from six wells of a 96-well 2.2 mL deep-well plate into separate wells of a new 96-well Costar plate, filling column 1 from A1 to F1 in the order listed. Take 200 µL each from A1 and A7, 300 µL each from B5 and C6, and 100 µL each from H2 and H4. Do not mix.
- Pooling: Separate wells, not pooled
- New vessel: 96-well Costar plate, about 350 µL per well
- Destination wells: A1 to F1, down column 1 in the order listed
- Source plate: 96-well 2.2 mL deep-well
- Liquid and mixing: Cells, with no mixing

## Transfer list
6 transfers of 100 to 300 µL, from 6 wells on 1 plate to 6 wells on 1 plate. Most drawn from one place: 300 µL from Source B5.

Every transfer is in `transfers.csv` in the spec, with the columns `source,source_well,dest,dest_well,volume_ul`. Use those rows exactly, and do not retype them. They are in portrait order (A1, B1 ... H1, A2): tip 1 takes the first row, tip 2 the next. Let the tips work together: aspirate each sample with its own tip, then dispense every tip that lines up in one step. A Method Manager VI string lists the wells across the rows (A01, A02 ... A12, B01), not in portrait order. Place each volume by its well name, never by its row number in the list.

## Instrument and method type
The instrument has: VVP. It does not have: 384 head, Gripper. Method type wanted: Agent choice. The platform agent picks the best fit and says why.

Found by the planner's own checks:
- None

## Before you write anything
These points are unresolved. Ask the Logistics agent about each one, or state the value you will use:
- Cells settle and the requester chose no mix. Warn them that the counts may be uneven.

The drafting model assumed the following. Check each against the platform before relying on it:
- Both plates are unsealed and on the deck.
- The destination plate starts empty.
- No mixing in the destination either.

## Rules
- How the method is built is your decision, as the agent for this platform. The spec sets the workflow and the science.
- Use only the labware, liquids and steps in the spec. Do not add steps; flag gaps instead.
- Keep the step order and the loop structure (loop_start / loop_end) in the spec.
- Meet every constraint:
- Each source well has its own tip.
- No mixing, as the requester asked.
- Do not change either plate type.
- Assume each source holds enough, unless the spec says otherwise. Do not ask about source or dead volume.
- Aspirate with liquid level detection (cLLD on the 8-span, the VVP's own LLD). The one exception is a full transfer or reformat that empties the well: then aspirate the largest volume from 0.1 mm above the well bottom (z-max), with LLD off and no dead volume.
- Send questions to the Logistics agent, which speaks with the requester. Do not ask the requester directly.
- Pick liquid classes and tip types that suit each liquid, and say which ones you picked.
- After a simulation, prove the wells: for each transfer, list the source well, tip, destination well and volume from the software's own log or report, and compare them with the spec. Do not use your own script as the proof.
- Note any step that needs a simulation run or a wet test before production use.

## Flow
```mermaid
flowchart TD
  start(["Start"]) --> deck["Deck: Source → Destination"]:::labware
  deck --> on
  on["Load 6 tips (VVP)"]:::tips --> asp["6 aspirations<br/>Tip 1: A1, 200 µL<br/>Tip 2: A7, 200 µL<br/>Tip 3: B5, 300 µL<br/>Tip 4: C6, 300 µL<br/>Tip 5: H2, 100 µL<br/>Tip 6: H4, 100 µL"]:::liquid
  asp --> disp["1 dispense, all 6 tips together<br/>Tip 1: A1<br/>Tip 2: B1<br/>Tip 3: C1<br/>Tip 4: D1<br/>Tip 5: E1<br/>Tip 6: F1"]:::liquid
  disp --> off["Eject the tips"]:::tips
  off --> done(["End: no tips, plates on deck"])
  classDef liquid fill:#e3f2fd,stroke:#1e88e5,color:#0d2a40
  classDef tips fill:#f3e5f5,stroke:#8e24aa,color:#2e0f38
  classDef labware fill:#fff3e0,stroke:#fb8c00,color:#3e2400
  classDef control fill:#eceff1,stroke:#607d8b,color:#1f2a30
```
