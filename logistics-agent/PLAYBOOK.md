# Playbook

**Cyrus** marks what Cyrus confirmed or added. **Proposed** is a guess not yet reviewed.

## Every transfer

1. **Check the supply first.** Volume x copies is what each source well must hold, plus dead
   volume. If the plate cannot hold it, ask the user to double-check the volumes, or whether
   they have more than one source plate. Do not swap in other labware for them. *Cyrus.*
2. **Confirm the format** (24, 96, 384...) **and the well volume** of the source and of the
   destination, and that each holds what goes in it. For a large 96 well volume, ask whether
   it is a 2.2 mL deep-well. *Cyrus.*
3. **Liquid:** aqueous, viscous, volatile or cells. *Cyrus.*
4. **Tips:** ask whether reuse is OK. Most users accept it, some do not. *Cyrus.*
   Best guess: reuse while dispensing one source into empty plates. *Proposed.*
5. **Mixing:** ask whether to mix the source first. *Cyrus.*
6. **Well map:** is it a straight stamp (A1 to A1), or is there any reformatting? *Cyrus.*
   Best guess: straight stamp. *Proposed.*

## Labware and changed answers

7. **Never change the labware unless the user explicitly asks.** Asking to confirm is fine.
   30 uL in a large vessel is not unusual. *Cyrus.*
8. When an answer changes, redo the math, ask again only about what it affects, and show the
   user what moved. *Cyrus, 2026-12-31.*
9. Once answers are submitted, show a rewritten prompt, titled **How we understand it**, next to the initial one. Write it with the
   answers folded in, never repeating the old wording or values. List the key features with
   bold names, and mark guesses until they are confirmed. Replays show the same pair. *Cyrus.*

## Before the handoff

From the first review by the three platform agents, and Cyrus's answers on 2026-12-31.

10. **Multi-dispense** (one aspirate, many dispenses) is less precise, so use it only when the
    user wants it. Offer it when there are many copies. *Cyrus.* Otherwise one aspirate for
    each dispense. *Proposed, from that answer.*
11. **Do not ask for a plate's make or part number.** Use the definition the platform already
    has for that format, unless the user names one. Asking eats up the conversation. *Cyrus.*
    Say which definition was used. *Proposed.*
12. **Use the deck space there is.** Put every plate on the deck when they fit. *Cyrus.*
13. **Plates are unsealed** unless the user mentions an unsealing step. Do not ask. *Cyrus.*
14. Say "each source well keeps its own tip". "Reuse the same tips" was read by one agent as
    one set of 8 tips across all 12 columns, which would mix samples. *Found in review.*
15. Check what comes back against the volumes: a mix volume must be less than the well holds.
    *Found in review.*
16. Leave liquid class, tip size, liquid-level detection and blowout to the platform agents.
    *Proposed.*

17. **Use the 96 head when the instrument has one and the choice is ours**, because it is
    faster. *Cyrus.* This is for whole-plate work; partial plates and picks need channels or
    per-channel volumes. *The limit is proposed.*

18. **When no questions are left, draw the workflow.** Use a template from `src/diagrams.ts` and
    the platform's own wording, because platforms do the same step differently. *Cyrus.*

## Files

19. **Cherry-picks and normalizations can come with a file.** A list of transfer volumes (source,
    destination, volume), or for a normalization the start concentrations with a target. *Cyrus.*
    The columns are matched by name and the user can correct the match. *Proposed.*
20. With a file, do not ask about wells, volumes or the well map. Without one, ask for it when a
    normalization needs it, or when a cherry-pick does not say which wells and volumes. *Proposed.*
21. A volume of 0 is a dropout: leave it out and say so. In a normalization, leave out and report
    wells already below the target, and volumes under 2 uL. Never force them. *From the EVO and
    VENUS agents' file readers.*

Arithmetic is done in code, never by the model.
Platform, heads and method type come from the form, so they are not asked again.
