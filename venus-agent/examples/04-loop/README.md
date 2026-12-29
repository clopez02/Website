# Task 4 - a loop instead of twelve blocks

`tools/t04_loop.py` writes the same work twice: T04_Loop puts the four steps in a `for`
loop over the twelve columns, T04_Unrolled repeats them twelve times.

| | instrument step calls in the method | passes in the trace |
|---|---|---|
| T04_Loop | 5 | 48 |
| T04_Unrolled | 49 | 48 |

Both ran (Finished / Finished) and both pass the trace check against the same expected
results: a tenth of the method, the same instrument behaviour. Repeated aspirate-dispense
blocks are a failure from here on, not a style note.
