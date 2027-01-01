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
> 96-well Costar plate (about 350 uL per well), filling A1 to A6 in this order:
>
> | Source | A1 | A7 | B5 | C6 | H2 | H4 |
> | --- | --- | --- | --- | --- | --- | --- |
> | Destination | A1 | A2 | A3 | A4 | A5 | A6 |
> | uL | 200 | 200 | 300 | 300 | 100 | 100 |
>
> Use a new tip for each pick. Do not mix the source or the destination.

Still guesses: a new tip for each pick, and no mix in the destination.
