# The practice worktable, and what the instrument turned out to be

Ran on 2026-12-28, VENUS 6.4.0.1914, simulation.

## This PC is configured as a VANTAGE, not a classic STAR

`devices/registered` says "Microlab® STAR / VANTAGE" with the Vantage 2.0 picture, and the
deck is `ML_STAR2.dck`: 53 tracks, `Start.X 32.5`, `Track.Dx 22.5`, sites named
`<span>T-<track>` (`6T-15` is X 347.5). It is a binary HxCfgFile, so
`HxCfgFilConverter.exe /t` will not convert it; `tools/hxcfg.py` reads it.

Three things followed from that, each found by a run that aborted:

1. **The channel arm cannot reach low tracks.** A carrier at track 1 gave
   "The movement end position (106.2) is out of range of device Pipetting Arm 1 which is
   from 225.2 to 1759.9." The CO-RE 384 head on the other arm does reach X≈104, which is
   why the existing workcell layout worked. The practice carriers sit at tracks 15, 22, 29.
2. **A STAR waste block has no Vantage properties.** Tip Eject failed with "Failed to get
   labware property 'VStar1000ulXShiftDistance' from labware 'Waste'".
3. **Every layout needs the CO-RE 384 head's default waste**, even a method that never uses
   the head: without it, analyze fails before anything runs with "The instrument
   configuration described in the instrument configuration file does not match the
   configuration reported by the instrument. (Default waste for C0-RE 384 Head is missing.)"

The fix for 2 and 3 together: copy Hamilton's own Vantage universal waste block out of
`Methods\VM\Maintenance_VOV.lay` whole, rather than picking pieces of it. `VStarWaste_16Pos`
inside it is the 1000 µL tip waste and gets the `Waste` sequence; `StarPluscore384Waste` is
what the configuration was asking for. `tools/build_practice_deck.py` does this.

## Which channel can reach which well

`tools/t00_reach_map.py` walks single channels to the corner wells of both plates and all
eight channels down columns 1 and 12, with every step set to continue on error, and writes
`examples/00-practice-deck/reach-map.csv`. Result: every move the instrument can be asked
to make, it made - both plates, both rows A and H, rear carrier position and front.

The limit is not reach, it is addressing, and it is worth knowing before writing a method:

**A channel in channel-pattern mode visits sequence position `current + channel - 1`.**

Channel 7 on a sequence sitting at position 1 goes to position 7, whether or not channels
2-6 are in the pattern. So channel 7 cannot be put on A1 at all: that would need the
sequence to sit six positions before A1. And a channel whose position lands past the end of
the sequence **is skipped in silence** - the step completes, the trace line is empty, no
error. That is the failure to watch for, which is why the trace check requires a reported
movement for every channel it expects.
