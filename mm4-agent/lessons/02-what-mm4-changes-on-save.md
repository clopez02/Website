# Lesson 02 -- task 1: what MM4 changes when it saves our file

Run on 2026-12-29 in MM4 1.4.9557.23773, workspace LO5042. Tags are the
playbook's: **Ran**, **Read**, **Untested**.

**Task 1 passes.** MM4 opens a method `tools/met.py` wrote, runs it, and saves
it back with no change to what it means -- once the writer does two things MM4
does for itself.

## What was done

`Reagent Drain.met` was read with `tools/met.py`, written out under a new name,
opened in MM4's editor, saved from MM4 under a third name, and the three
compared. Then the two findings were fed back into the writer and the whole
thing repeated, which is the run that matters.

## Byte comparison is the wrong check, and not only because of MM4

**Ran, and this corrects a sloppy assumption of mine.** `tools/met.py` is
*semantically* faithful to all 51 workspace methods -- same steps, parameters,
properties, maps -- but it is **not byte-faithful**, and never was. Writing
`Reagent Drain.met` straight back out gives a file 8.5 KB larger. Two reasons:

- **`Capacity`.** SharpSerializer records each .NET list's allocated capacity
  (16, 128, 4 ...). Our writer emits the actual item count. It is an allocation
  hint and means nothing to the method.
- **Indentation.** The `WorktableResourceMaps` subtree is kept as elements and
  re-serialized by ElementTree, which indents it its own way.

MM4's own save does the same kind of thing. So "unchanged" has to mean *the
method means the same*, and comparing by eye or by `diff` will mislead. That is
what `tools/compare_met.py` is for: it compares properties, step headers, every
parameter **with its .NET type**, and the map count, and exits non-zero if
anything differs.

Whether to make the writer byte-faithful is left open. It would be a nicer
property -- "we never gratuitously change a customer's file" -- but nothing
needs it yet, and `Capacity` would have to be carried through.

## The two things MM4 changes

### 1. It fills in `VID`, always with the step's own `CommandId`

**Ran.** Of the 11 steps in `Reagent Drain.met`, 3 carried a `VID` parameter and
8 did not. After MM4 saved the file, all 11 had one -- and every value was
exactly that step's `CommandId`:

| step | command | VID before | VID after |
| --- | --- | --- | --- |
| 0 | Begin Loop | -- | `565c02ef-…02fcb7` = its CommandId |
| 2 | Expression | `b4f16c93-…53142` | unchanged |
| 3 | Method Control | -- | `a3cf16e9-…af9ae2` = its CommandId |
| 8, 9 | Method Control | `a3cf16e9-…af9ae2` | unchanged |

So `VID` is not a per-step unique id, as the name suggests -- two `Expression`
steps share one. It is the command's id, duplicated into the parameter bag.
Methods in this workspace carry it patchily, which is consistent with MM4
having started writing it at some version.

### 2. It clears `Name`

**Ran.** We wrote `Name = "AGENT Task1 Reagent Drain"`; MM4 saved it as `""`.

**A method's identity is its filename.** Every one of the 51 methods in LO5042
has `Name` empty, including those the editor shows with names, and `StartMethod`
takes a path relative to `Methods\`. Setting the property achieves nothing and
is undone at the first save.

**And nothing else changed.** Same 11 steps, same parameters, same 22
properties, same worktable map.

## Settling a method

`Method.settle()` does both and reports what it did:

```python
m = Method.read(src)
m.properties["UserPermission"] = "True"
print(m.settle())          # ['added VID to 8 step(s)']
m.write(dst)
```

It is deliberately **not** part of `write()`. Round-tripping someone else's file
must leave it alone, `VID` included; `settle` is for a method we author.

## The run that matters

**Ran, 2026-12-29 12:31.** A settled copy was written, opened in MM4, saved from
MM4, and compared:

```
$ python tools/compare_met.py d_settled_by_us.met e_settled_saved_by_mm4.met
0 difference(s)
```

Then MM4's own save of it was started remotely in Test mode:

```
StartMethod('AGENT Task1 Settled saved.met'): OK
GetLastMethodResult: OK  result=Success
```

**MM4's save of our file is a no-op, and the file MM4 wrote still runs.**

## The check can fail

Per the ladder's rule that a check which cannot fail has not been shown to work.
One parameter was changed in a copy -- `Loop Until`'s `VariableName`, from
`AutoFillVar` to `AutoFillVar9` -- and:

```
step 4 (Loop Until) VariableName: (…, 'AutoFillVar') vs (…, 'AutoFillVar9')
1 difference(s)                                                   # exit 1
```

Eight more failure cases are in `local/tests/test_met.py`, including a changed
.NET *type* with the same value, a dropped parameter, and a step flipped to
disabled.

## Against the ladder's checks

| Check | |
| --- | --- |
| 1. Expected result written down first | Yes: the file should come back unchanged. |
| 2. Opens with no resource-validation error | Yes, twice, and the log named no unknown labware. |
| 3. Runs to the end in Test mode, compared by script | Yes, remotely, `result=Success`. |
| 4. A wrong value must fail the comparison | Yes, shown above and in nine tests. |
| 5. Saved in MM4 and run again | Yes -- MM4's own save is what was run. |
| 7. Which output, and was it right | Native `.met`. Right: this task is about the format. |

## What is left

- **A method built from nothing** has still not been through MM4. Everything so
  far started from an existing file. That is task 2, and it is where an invented
  `WorktableResourceMaps` or a missing property would show up.
- **Byte fidelity**, if we ever want it.
- Four `AGENT *.met` files are now in the LO5042 workspace. Delete them when
  they stop earning their place.
