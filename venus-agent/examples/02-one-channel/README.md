# Task 2 - one channel, one well

`tools/t02_one_channel.py` writes T02_OneChannel: initialize, pick up one tip on channel 1,
aspirate 50 µL from PlateRear A1, dispense it into PlateFront A1, eject.

Run: Finished, 59 trace lines, 0 errors. Checked with
`python tools/check_trace.py T02_OneChannel` - PASS. With one expected volume changed to
60 µL the same check fails on both the aspirate and the dispense, which is how the check
itself was shown to be worth anything.
