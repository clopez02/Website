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
16. Leave liquid class, tip size and blowout to the platform agents.
    *Proposed.*

17. **Use the 96 head when the instrument has one and the choice is ours**, because it is
    faster. *Cyrus.* This is for whole-plate work; partial plates and picks need channels or
    per-channel volumes. *The limit is proposed.*

18. **When no questions are left, draw the workflow.** Use a template from `src/diagrams.ts` and
    the platform's own wording, because platforms do the same step differently. *Cyrus.*

## Files

19. **Cherry-picks and normalizations can come with a file.** A list of transfer volumes (source,
    destination, volume), or for a normalization the start concentrations with a target. *Cyrus.*
    Show the file's own columns with our match under each header, so the user can correct it.
    Guess from the values when the headers do not help, and mark it as a guess. *Cyrus.*
20. With a file, do not ask about wells, volumes or the well map. Without one, ask for it when a
    normalization needs it, or when a cherry-pick does not say which wells and volumes. *Proposed.*
21. A volume of 0 is a dropout: leave it out and say so. In a normalization, leave out and report
    wells already below the target, and volumes under 2 uL. Never force them. *From the EVO and
    VENUS agents' file readers, confirmed by Cyrus.* Do not offer to transfer a well undiluted. The
    user can ask for it. *Cyrus.*
22. **Preview a normalization as one row per well**, the first and last few, with Diluent to Add and
    Sample to Add in uL. Open with how many wells and plates. *Cyrus.*

## Cherry-picks

23. **"Into a new vessel": pooled, or separate wells?** Ask this first. *Cyrus.* Best guess:
    separate. If pooled, check the total against the vessel and ask whether to mix. *Proposed.*
24. Ask where each pick goes. "Sequentially" means the order the user listed the wells. *Cyrus.*
    Best guess: down column 1 (A1, B1, C1), so the tips dispense together. *Proposed.*
25. Do not rule out a 384 plate because of the volume: some hold as much as a 96. Guess 96 when
    the wells fit it, and confirm. *Cyrus.*
26. "200 uL of A1, A7" is 200 uL from each. *Accepted by Cyrus.*
27. **Cells settle.** Suggest a gentle mix, and accept a no. *Cyrus.*

## Source volume and liquid level

33. **Assume each source holds enough**, unless the user gives a volume or the math looks wrong. Do
    not ask about source or dead volume. *Cyrus.*
34. **Aspirate with LLD** on the 8-span (cLLD) and the VVP. The one exception is a full transfer or
    reformat: aspirate from 0.1 mm above z-max and take everything, with no dead volume. Only the
    largest volume is needed, and the user gives it. *Cyrus.*

## From the cherry-pick handoff

36. Cells need gentle speeds: say so in the handoff. *Found by the EVO agent.*
37. Check that the final liquid level stays below the dispense height. 300 uL in a 350 uL well stands
    about 9 mm high, above EVO's usual 7.6 mm. *Found by the EVO agent, calculated.*
38. On MM4's VVP every tip load takes a full box of 96, even for six picks. Tell the user when picks
    would use more boxes than they may expect. *Found by the MM4 agent.*

## Point of contact

35. **The Logistics agent is the point of contact.** It hands over the work, answers the platform
    agents' questions from this playbook, and asks the user only what it cannot answer. *Cyrus.*

## Order and channels

29. **Processing order is portrait** (A1, B1 ... H1, A2) unless the user clearly says otherwise. *Cyrus.*
30. **Plan picks for all the tips, not one at a time.** Tip 1 takes the first pick, tip 2 the second.
    Six scattered picks are six aspirations and one dispense, in any method type. *Cyrus.*
31. One dispense needs destinations down a column. Along a row (A1 to A6) takes one dispense each, so
    say so and offer the column. *Proposed.*
32. Ask for the target and final volume of a normalization, unless the file has them. *Cyrus.*

## Pooling

28. **Pooling.** As reported by the VENUS agent from simulated runs (its task 16), and the EVO agent from planning
    and helper tests only (not yet run in EVOsim), and the MM4 agent from a method built but not run:
    - Compare the total with the working volume, not the brim (about 2,000 uL for a 2.2 mL
      deep-well), before anything moves. A brim-full pool cannot be mixed.
    - Channels cannot share one well, so pooling into a well goes one pick at a time. Only a trough or
      reservoir lets them pool together, or several pools at once. If the user wants speed, ask about
      the vessel.
    - Say "new tip for each source well", not "new tip per pool", which would mix sources. The mix uses
      one more tip (VENUS, EVO) or the last pick's tip (MM4). A pick larger than the tip is split with the
      same tip, which is safe only if the tip never touches the pool.
    - The end mix must be smaller than the pool. Tip size limits it: 200 uL tips can mix at most
      192 of 1,200 uL, 1000 uL tips about 600 (EVO).
    - The platform agent works out the rising liquid height and the fill limit from its own plate
      definition. Do not ask the user for well geometry (rule 11).
    - An EVO worklist cannot mix the pool, so a pool with a mix needs the native script.
    - Settle on the bench, not in simulation: foaming, and how many mixes even out unequal picks.

Arithmetic is done in code, never by the model.
Platform, heads and method type come from the form, so they are not asked again.
