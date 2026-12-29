# EVO agent

What an agent needs to know to write Tecan Freedom EVOware methods, kept as
plain text. The model does not remember earlier sessions, so this folder is its
memory: read it before writing a method, and update it after every task. It
works the same way as `venus-agent/`.

| Path | What it holds |
| --- | --- |
| [PLAYBOOK.md](PLAYBOOK.md) | Rules, facts about EVOware and how each is known, open questions |
| [TASKS.md](TASKS.md) | The practice tasks, their pass criteria and status. Run on 2026-12-28, with results |
| [MACHINE.md](MACHINE.md) | Everything tied to this PC |
| [examples/](examples/README.md) | Outputs written so far, and what has been checked |
| [lessons/](lessons/README.md) | One note per task: what failed and why |

The code is `local/evo_helper/`, described in
[its README](../local/evo_helper/README.md).

## Working order

1. Read `PLAYBOOK.md`, `MACHINE.md` and the lessons that match the job.
2. Ask for what is missing (`check_spec`). Do not fill in a tip, liquid class or
   worktable that nobody chose.
3. Pick the output, or let `recommend_output` pick it and say why.
4. Write the expected results before running anything.
5. Simulate only, and let a script compare the log with the expected results.
6. Save the example and the lesson. Move anything general into the playbook.

The expected result is worked out from the request each time, so there is no
`expected/` folder. EVOware keeps the run logs itself; TASKS.md names them.
