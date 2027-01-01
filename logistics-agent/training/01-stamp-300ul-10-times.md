# 1. Stamp with missing information

2026-12-31. Prompt: "I have a plate that I want to stamp 300uL 10 times"

300 uL x 10 is 3000 uL from each source well. A 2.2 mL deep-well cannot supply that.

| Question | First best guess | What Cyrus said |
| --- | --- | --- |
| Volumes | One plate into 10 plates | Ask the user to double-check, or whether they have two separate plates |
| Source | Same liquid everywhere, so use a trough | Confirm the format, and that it is a 2.2 mL deep-well |
| Destination | Empty 96 deep-well | Confirm the format, and that it holds the volume |
| Liquid | Aqueous | Right options: aqueous, viscous, volatile, cells |
| Tips | One set for the run | Most are OK with reuse, some are not |
| Mixing | None | Ask whether to mix the source first |
| Well map | *Not asked. Missed.* | A1 to A1, or any reformatting? |

Lessons: the trough guess changed the user's setup to make the numbers work. Report the
problem and ask instead. Always ask about the well map.

## Correction: "whoops, I meant 30 uL per well"

30 uL x 10 is 300 uL per source well, so one source plate is enough and the supply question
goes away. I also moved the destination guess to flat-bottom. Cyrus: confirm if needed, but
never change the labware. The destinations stay 2.2 mL deep-well.

## Final prompt

Sent to the EVO, VENUS and MM4 agents for questions before any build.

> Stamp 30 uL per well from one source plate into 10 destination plates, straight across
> (A1 to A1, no reformatting, all 96 wells).
>
> The source and all 10 destinations are 96-well 2.2 mL deep-well plates. The destinations
> start empty. Each source well needs 300 uL plus dead volume (at least 400 uL loaded).
>
> The liquid is aqueous. Mix the source wells before the first transfer. Reuse the same tips
> for all 10 plates.
>
> Method type: native.

Cyrus confirmed: 30 uL per well, 10 copies, one source plate, 2.2 mL deep-well, native.
Still guesses: all 96 wells, A1 to A1, destinations empty, aqueous, mix first, tip reuse,
400 uL loaded.

## What the platform agents said (2026-12-31, nothing built)

| | EVO | VENUS | MM4 |
| --- | --- | --- | --- |
| Head | MCA96 | 8 x 1000 uL channels; no verified 96 head | VVP96 |
| Draws per source well | 2 of 160 uL, 5 dispenses each, 10 uL returned | 1, then 10 dispenses | 1, then 10 dispenses |
| Source mix | 3 x 150 uL | 3 x 500 uL | 3 x 200 uL |
| Tips | One set of 96 | One pickup of 8 for the run | One set of 96 |
| Deck | All 11 on deck | All 11 if the carriers reach | All 11 on deck |
| Blocker | None; deep-well with MCA96 untested | None; reach to confirm | No measured deep-well definition for a real run |

Problems found in VENUS's answer: 500 uL is more than the 400 uL in the well, and 8 tips for
12 columns carries sample between columns. It needs 96 tips, one fresh set of 8 per column.

## Final prompt, after the review

> Stamp 30 uL per well from one source plate into 10 destination plates, straight across
> (A1 to A1, no reformatting, all 96 wells).
>
> The source and all 10 destinations are 96-well 2.2 mL deep-well plates, unsealed. The
> destinations start empty. Each source well needs 300 uL plus dead volume (at least 400 uL
> loaded).
>
> The liquid is aqueous. Mix the source wells before the first transfer, with less volume
> than the well holds. Each source well keeps its own tip for all 10 plates, and no tip is
> shared between wells. Use one aspirate for each dispense, not multi-dispense.
>
> Put all 11 plates on the deck if they fit. Use the 2.2 mL deep-well definition you have,
> and say which. Method type: native.

Head, added by Cyrus: if the instrument has a 96 head and the agent chooses, use it, because it
is faster. For this prompt: MCA96, the VENUS 96 head, and VVP.

## Revised plans (2026-12-31, nothing built)

All three: one set of 96 tips, 10 aspirates and 10 dispenses, all 11 plates on the deck.

| | EVO | VENUS | MM4 |
| --- | --- | --- | --- |
| Head | MCA96 | CO-RE 96 | VVP96 |
| Source mix | 3 x 150 uL | 3 x 200 uL | 3 x 200 uL |
| Plate definition | 96 Well DeepWell square (not labelled 2.2 mL) | Qia_96_DW_P | Abgene Storage 96 DWP |
| Blocks a simulated build | Nothing | This PC's VENUS has no 96 head switched on | Nothing |

Lesson: a name is not a definition. MM4's "96 DWP 2200uL Plate" is an unedited copy of a 14.2 mm
plate; using it would drive the head about 28 mm too low. Agents must check the plate's
measurements, not its name, and say which definition they used.

Cyrus approved the three diagrams and skipped the build, 2026-12-31: the platform agents have
most likely covered this pattern in their own training.
