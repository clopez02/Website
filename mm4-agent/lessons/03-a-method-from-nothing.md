# Lesson 03 -- task 2: a method built from nothing

Run on 2026-12-29 in MM4 1.4.9557.23773, workspace LO5042. Tags are the
playbook's: **Ran**, **Read**, **Untested**.

**Task 2 passes.** A method with one `Comment` step, built by `tools/met.py`
with no source file, loads in MM4, runs in Test mode, and puts its text in the
run log.

Everything before this started from one of Cyrus's files. This is the first
method that is ours all the way down, and it is where a wrong worktable map or
a missing property would have shown up.

## The whole method

Forty-eight lines, and this is all of it that matters:

```python
m = Method(
    steps=[Step("Comment", COMMENT_ID, LOGIC_ID, {
        "Comment":   (TYPE_STRING, "AGENT TASK2 MARKER 7f3c91"),
        "OutputLog": (TYPE_BOOL, "True"),
    })],
    properties=dict(METHOD_DEFAULTS),
)
m.properties["UserPermission"] = "True"   # so it can be started remotely
m.settle()                                 # VID, and leave Name empty
m.write(dst)
```

`OutputLog` is what puts a comment in the log; the NGS method's comments have it
`False` and are editor-only annotations. The marker string is deliberately a
nonce, so a check for it cannot match something else.

**Ran.** Started remotely in Test mode, and:

```
12/29/2026 12:35:54.3 Process 'AGENT Task2 One Comment.met' MethodStarted
12/29/2026 12:35:54.3 Process 'AGENT Task2 One Comment.met'[0] 'Comment' CommandStarted
12/29/2026 12:35:54.3 [Comment] AGENT TASK2 MARKER 7f3c91
12/29/2026 12:35:54.3 Process 'AGENT Task2 One Comment.met'[0] 'Comment' CommandCompleted
12/29/2026 12:35:54.3 Process 'AGENT Task2 One Comment.met' MethodCompleted
1 of 1 method(s) completed successfully.
```

## The real find: MM4 writes the worktable map for us

**Ran, and this is the lesson.** The method was written with
`WorktableResourceMaps` **empty**, which was the risk worth taking: it is the
one collection a generator cannot plausibly invent, and the thing that broke
`NGS Multiple Column Types_GN.met`.

MM4 loaded it and ran it anyway. Then MM4 was asked to save it, and the file
went from **2,693 bytes to 33,061**. What it added was one
`MMWorktableResourceMap` for worktable `Left` holding **all 66 deck locations,
every one of them empty**:

```xml
<Complex type="MethodManager.Core.Domain.MMWorktableResourceMap, MethodManager.Core">
  <Collection name="ResourceStacks" ...>
    <Complex><Properties>
      <Collection name="LabwareStackElems"><Items /></Collection>
      <Simple name="LocationName" value="Loc_01" />
    </Properties></Complex>
    ... Loc_02 through Loc_66 ...
```

66 `LocationName`s, **zero `LabwareName`s**. It is the shape of the deck, not
its contents.

Three things follow, and they are the most useful rules yet:

1. **A generated method does not need a worktable map.** Leave the collection
   empty. MM4 fills in the deck's shape on save, and until then the absence
   costs nothing.
2. **An empty map cannot fail resource validation**, because validation is
   against labware Ids and there are none. The saved 33 KB version runs fine.
3. **Labware in the map is what makes a method machine-specific.** It gets there
   when the worktable editor puts plates on locations. `NGS Multiple Column
   Types_GN.met` names `DDX-96-1250F` at twelve locations, which is why one
   missing definition stopped it loading. So: **the fewer labware Ids a
   generated method carries, the more portable it is**, and we should put them
   there deliberately rather than by copying someone else's map.

**Untested:** whether a method that genuinely needs plates can be given its
labware by `tools/met.py` writing the map itself, or whether that has to be done
in MM4's worktable editor. Task 3 needs plates and will find out.

## Everything else survived

**Ran.** Apart from the map, `tools/compare_met.py` found **no** difference
between what we wrote and what MM4 saved: same step, same three parameters with
their .NET types, same 22 properties. `settle()` is still doing its job, and the
full `METHOD_DEFAULTS` property list is right -- MM4 neither added a property
nor objected to one.

And MM4's own 33 KB save of it runs:

```
StartMethod('AGENT Task2 One Comment saved.met'): OK
run of 'AGENT Task2 One Comment saved.met': 1 step start(s), summary 1/1 -- ok
```

## Reading the log by script, at last

**Ran.** `tools/runlog.py` parses the log into runs and is what every later task
will assert against, because checking a 620-step run by eye is not checking.
It exists mainly to avoid three traps the log sets, all met on this machine:

- `CommandCompleted` is logged for a step that **then fails** -- seen on the NGS
  run, where step 4 logged Completed and Failed one tenth of a second apart.
- `MethodCompleted` **carries the failure text** when a method fails, so the word
  "Completed" means nothing on its own.
- A loop logs **the same step index again** on each pass, so counting lines is
  not counting steps. `Run.passes_of(index)` counts passes on purpose.

Only `N of M method(s) completed successfully`, together with no `CommandFailed`,
is treated as success.

```
$ python tools/runlog.py --method "AGENT Task2 One Comment.met" \
      --expect-success --comment "AGENT TASK2 MARKER 7f3c91" --steps 1
run of 'AGENT Task2 One Comment.met': 1 step start(s), summary 1/1
ok
```

## The check can fail

```
--comment "AGENT TASK2 MARKER deadbeef"
  FAIL no Comment step wrote 'AGENT TASK2 MARKER deadbeef'; it wrote ['AGENT TASK2 MARKER 7f3c91']

--steps 5
  FAIL expected 5 step starts, saw 1
```

Sixteen tests in `local/tests/test_runlog.py` cover the parser, each against
text MM4 really wrote here, including the failed NGS run and a two-pass loop. A
run whose log was cut off before the summary line is **not** counted as a
success, which is the failure mode that would otherwise go unnoticed.

## Against the ladder's checks

| Check | |
| --- | --- |
| 1. Expected result written down first | Yes: a nonce marker, chosen before the run. |
| 2. Opens with no resource-validation error | Yes, with no worktable map at all. |
| 3. Runs to the end in Test mode, compared by script | Yes, `tools/runlog.py`. |
| 4. A wrong value must fail the comparison | Yes, shown above and in sixteen tests. |
| 5. Saved in MM4 and run again | Yes -- MM4's 33 KB version passes the same check. |
| 7. Which output, and was it right | Native `.met`. Right: nothing here needs a worklist. |

## Next

Task 3 puts liquid in the picture for the first time: one aspirate and one
dispense, channels A01-H01 on and the other 88 off. It settles the open question
above about labware in the map, and the one from lesson 00 about whether a
pipetting step logs per-channel volumes.
