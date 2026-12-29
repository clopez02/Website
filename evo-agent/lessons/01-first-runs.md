# First simulated runs (2026-12-28, tasks 2 to 11)

- **Failed:** a refused CSV did not stop the script. EVOware shows the VBScript error,
  and OK goes on to the next step, which picked up 8 tips.
  **Next time:** the VBScript sets `csvOk`, and the script ends itself when it is not 1.
  In a method made of subroutines, the parent checks it after each part too.
- **Failed:** 193.8 uL stopped a 96 well run half way, in a tip that holds 210 uL.
  **Cause:** the liquid class adds liquid and an air gap. The most is 192.55 uL.
  **Next time:** `checks.py` counts both.
- **Failed:** the first runs would not start, because every device ticked in Configure
  is started, used or not.
- **Found by reading, not by a run:** the first log check ignored order and mixing, so a
  dilution in the wrong order would have passed. It now compares both.
- **Not checked:** liquid levels, accuracy, real tip waste, and any device but the LiHa.
