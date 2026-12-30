# MM4 agent

What an agent needs to know to write Dynamic Devices Method Manager 4 methods,
kept as plain text. The model does not remember earlier sessions, so this folder
is its memory: read it before writing a method, and update it after every task.
It works the same way as `venus-agent/` and `evo-agent/`.

| Path | What it holds |
| --- | --- |
| [PLAYBOOK.md](PLAYBOOK.md) | Rules, facts about MM4 and how each is known, open questions |
| [TASKS.md](TASKS.md) | The practice tasks, their pass criteria and status |
| [MACHINE.md](MACHINE.md) | Everything tied to this PC |
| [reference/commands.md](reference/commands.md) | The 48-command step vocabulary, generated from MM4's own methods |
| [reference/scripting.md](reference/scripting.md) | The C# surface a `Run Script` step can call, from MM4's shipped XML docs |
| [tools/](tools/) | `met.py` reads and writes `.met`; the other two generate the references |
| [examples/](examples/) | Methods written so far, and what has been checked |
| [lessons/](lessons/) | One note per task: what failed and why |

The worklist code is `local/mm4_helper/`, described in
[`local/README.md`](../local/README.md).

## Working order

1. Read `PLAYBOOK.md`, `MACHINE.md` and the lessons that match the job.
2. Ask for what is missing. Do not fill in a labware type, tip type or deck
   location that nobody chose.
3. Pick the output -- a native `.met`, a worklist, or both -- and say why.
4. Write the expected results before running anything.
5. Simulate only. MM4's run log is the judge, not the agent's reading of its own
   method.
6. Save the example and the lesson. Move anything general into the playbook.

## Two rules that come from Cyrus

- **Do not copy the LO5042 methods' structure** (2026-12-29). They are reference
  for what the machine can do, not for how to build a method: a block per
  transfer where a loop would do. Take command ids and parameter names from
  them; take the shape from `TASKS.md`.
- **The dynamic Protocol architecture is the last task, not the first.** Cyrus
  has already written it himself, and the same design is meant for every
  platform agent. Basics first.
