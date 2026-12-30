# Lesson 10 -- task 9: letting the agent pick, and being corrected

Run on 2026-12-29 in MM4 1.4.9557.23773, workspace LO5042, no instrument.
Tags are the playbook's: **Ran**, **Read**, **Untested**.

The task was to be handed written requests and choose the output myself, with
the right answers agreed with Cyrus first. **Two of my six picks were wrong**,
and the corrections changed how the work should be built, not just which box
to tick. That is the point of the task, so both are recorded here.

## What I chose, and what was right

| Request | My pick | Cyrus's answer |
| --- | --- | --- |
| 100 uL to every column | Native | agreed |
| Normalise 96 samples from a CSV | Worklist | **build the VI in C#** |
| 50 uL to A1-D6 only | Worklist, zeros elsewhere | **build the VI in C#** |
| Wash four plates, whichever is free | Native, `Run Sub` from the parent | agreed |
| Ask how many samples at the start | Native, `User Input` | **wrong: a plate picker, not a number** |
| Barcodes decide each plate's protocol | C# script plus a file | agreed |

### Correction 1: build the VI inside the method

I had been building VI strings in Python and pushing them in with
`SetVariable` over the remote API. That works, and tasks 5 and 9c were proved
that way, but it leaves the method dependent on something outside it. Cyrus's
answer is to **generate the VI in C# and pass it in as Data In**, so the
method carries its own worklist.

This is also better for a reason the earlier tasks had already hinted at: a
workspace variable cannot be created from outside MM4 (lesson 09), so the
fewer things that have to arrive from outside, the fewer things a person has
to set up in the editor first.

The workspace's own `GenerateVIs.cs` does exactly this, and confirmed the
shape independently: it writes `VI;12;8` then 96 entries, and chooses its
well order with `protocol.Orientation == "Landscape"`.

### Correction 2: the operator sees the plate, not a number

My task 6 answer -- ask for a sample count -- is wrong for real work.
A count assumes the samples fill the plate in order. Cyrus's answer is a
**plate picker**: show A1-H12, let the operator highlight wells, and return
them as a 0/1 string. That covers cherry-picking and sample-count assignment
in one, and is only needed when no file or schema was supplied.

## What was built

[`scripts/AGENT_PlateVI.cs`](../scripts/AGENT_PlateVI.cs) does the whole
chain in one script, which also sidesteps needing a new workspace variable:

1. shows an 8x12 grid of toggles, laid out like the plate;
2. turns the picks into a 0/1 string;
3. builds the VI from that string and the `AgentVolume` variable;
4. sets `AspVI` and `DispVI`, which the pipetting steps already read.

**Ran**, twice, picking wells chosen to catch exactly one mistake:

```
AGENT_PlateVI: picked 3 well(s): A02,B01,H12
AGENT_PlateVI: bits landscape (what MM4 uses) 0100000000001...1
AGENT_PlateVI: VI set, 682 chars, 40 uL per picked well.

Aspirate -> {'A02': 40.0, 'B01': 40.0, 'H12': 40.0}
Dispense -> {'A02': 40.0, 'B01': 40.0, 'H12': 40.0}
```

A02 and B01 are the test. They sit next to each other in the string but far
apart on the plate, and they **swap** if the orientation is wrong.

## The rule behind the picks

Cyrus confirmed the other four, and gave the rule the agent should use when
nobody has specified: the person can require a style at the prompt, and
otherwise -- a complex request, or an explicit "let the agent decide" -- the
answer is **the most robust and verifiable combination that achieves the
result**.

Both corrections above follow from it rather than from taste. A plate picker
is more robust than a count because a count is only right when the samples
fill the plate in order. A VI built inside the method is more robust than one
pushed in, because nothing outside the method has to be set up first. And the
whole reason this platform needs the *verifiable* half is in the lessons
before this one: three separate things here report success while doing
nothing or doing the wrong thing.

## Portrait and landscape

**Read, from Cyrus, then pinned in tests.** MM4 assigns **landscape**
(A01, A02 ... A12, B01) while most scientists assign **portrait**
(A01, B01 ... H01, A02). Position 2 of a 0/1 string is therefore `A02` to MM4
and `B01` to a person.

A portrait string handed to MM4 unchanged **is not an error**. It pipettes
the wrong wells and reports success. With the three picks above, reading
portrait as landscape moves `A01` where `A02` was meant.

Two things guard it now. The picker logs **both** readings, labelled, so the
picks can be checked against a list someone brought with them. And
`vistring.portrait_to_landscape` / `landscape_to_portrait` convert between
them, so a supplied string has to say which it is. The tests state the trap
outright: *reading a portrait string as landscape moves the wrong well*.

## A failure that was mine, not MM4's

The first full run ended `0 of 1 method(s) completed successfully` with
`PausedOrError` at `Set Tip Type`. Nothing was wrong with the method: the
dialog had been open for nearly three minutes while I waited on a person, and
`mm4_remote_run.ps1`'s own `-WaitSeconds` expired and stopped the run a
second after the picks came in. Worth recognising, since it looks exactly
like a method failing at a step.

## Against the ladder's checks

| Check | |
| --- | --- |
| 1. Expected behaviour written down first | Yes, and the picks were put to Cyrus before anything was built -- which is what caught the two wrong ones. |
| 2. Opens with no resource-validation error | Yes. |
| 3. Runs to the end in Test mode, compared by script | Yes. The wells that moved are compared against the picks with `vistring.check_order`. |
| 4. A wrong result must fail | Yes, four ways: the wells actually picked pass; A02 and B01 swapped fails; one well at 35 uL instead of 40 fails; a well nobody picked fails. |
| 5. Saved in MM4 and run again | Not done. |
| 7. Which output, and was it right | A VI built in C#. Right, and it was **Cyrus's answer rather than mine** -- my own pick would have worked but left the method dependent on something outside it. |
