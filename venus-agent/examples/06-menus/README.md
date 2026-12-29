# Task 6 - the start-up menu

`tools/t06_menus.py` writes T06_Menus, which asks for four things, each with a limit:

| | asks | allowed |
|---|---|---|
| plates | How many plates? | 1 or 2 |
| samples | How many samples per plate? | 1 to 96 |
| volume | Transfer volume in µL? | 2 to 200 |
| mix | Mix cycles at the source? | 0 to 5 |

Run from Run Control, the operator sees each question with a default and a Cancel button.
Run by the runner with `automated` set, it takes the values it is given and asks nothing.
Either way the values go through the same limits, so a value outside them ends the method
with a message and no pipetting: `samples = 200` traced
`AGENT|REFUSED|samples=200|allowed=1 to 96` and the instrument never moved.

Checked at (1 plate, 8 samples, 50 µL, no mix), (2 plates, 20 samples, 25 µL, 2 mix cycles)
and (1 plate, 96 samples, 150 µL) - all PASS.
