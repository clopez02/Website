# 2. Cherry-pick without a file

2026-12-31. Prompt: "I'd like to take 200uL of A1, A7 and 300uL of B5, C6, and 100uL of H2, H4 and
place them in a new vessel."

| Question | Best guess | What Cyrus said |
| --- | --- | --- |
| Pooled or separate | Separate | Separate. Good catch; pooling should be a training task for all agents |
| New vessel | 96 deep-well, 2.2 mL | 96-well Costar plate, about 350 uL per well |
| Where each pick goes | A1 to F1, in the order given | A1 to A6, in the order given |
| Source plate | 96 deep-well, 2.2 mL | Yes |
| Liquid | Aqueous | Cells |
| Mix the source first | No | No |

Correction: I said 300 uL rules out a 384 plate. Some 384 plates hold that much. 96 is a safe
assumption, not a deduction.

Two guesses were wrong (vessel, destination) and the liquid changed what matters: cells settle, so
the mix question should have come with "a gentle mix" as its guess. Cyrus chose no mix.

## Checks

300 uL goes into a 350 uL well, so it fits with 50 uL to spare. The source gives at most 300 uL from a
2.2 mL well. 1,200 uL moves in all.

## Final prompt

> Cherry-pick six wells of cells from a 96-well 2.2 mL deep-well plate into separate wells of a new
> 96-well Costar plate (about 350 uL per well), filling down column 1 in this order:
>
> | Source | A1 | A7 | B5 | C6 | H2 | H4 |
> | --- | --- | --- | --- | --- | --- | --- |
> | Tip | 1 | 2 | 3 | 4 | 5 | 6 |
> | Destination | A1 | B1 | C1 | D1 | E1 | F1 |
> | uL | 200 | 200 | 300 | 300 | 100 | 100 |
>
> Use six tips, one for each pick: six aspirations, then one dispense with all six tips. Do not mix the source or the destination.

Still a guess: no mix in the destination.

## Correction: channels work together

My diagram looped six times, one well at a time. Cyrus: tip 1 takes A1, tip 2 takes A7 and so on, then
all six channels dispense together. Six aspirations, one dispense, in native, API and worklist.
Always assume portrait order unless clearly told otherwise.

Cyrus first asked for A1 to A6. That is a row, which the channels cannot reach in one dispense. In
portrait order the same six are A1 to F1. I took the later answer and told Cyrus, who sent the task on without changing it.

## Handoff test (2026-12-31)

`02-handoff/` is what the website's code produced from the prompt and answers, with Claude in place of
the model. The agents got it with no other explanation. All three read the six picks correctly.

| | Plan | Simulated run |
| --- | --- | --- |
| EVO | 6 aspirations, 1 dispense | Matches the spec, `EVO_20261231_202547` |
| VENUS | 6 aspirations, 1 dispense | Waiting for Cyrus's approval |
| MM4 | 6 aspirations, 1 or 2 dispenses, depending on row offsets | Waiting for Cyrus's approval |

EVO details: `evo-agent/handoffs/02-cherry-pick/README.md` on `feature/evo-pooling`.
