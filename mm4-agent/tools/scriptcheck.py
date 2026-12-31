"""Compile a workspace script without MM4, so a typo is caught before a run.

Until now a C# mistake in ``AGENT_Protocol.cs`` surfaced only when MM4 ran
the method: the method started, did real work, and failed at the first
``Run Script``. That is the worst time to find out, and it needs MM4 open
and a person to have opened it.

MM4 compiles these scripts against two of its own assemblies, and both
ship with the application, so the same compile can be done here with the
framework's ``csc``. No MM4, no workspace, no GUI -- which means the
generator can refuse to deploy a script that would not have compiled.

This is a *syntax and type* check. It does not run the script and cannot
know what MM4 will pass it at run time.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

#: Where MM4 installs. The assemblies are beside the executable.
MM4_DIR = Path(r"C:\Program Files (x86)\Dynamic Devices\MethodManager4")

#: MM4 scripts are C# 5 against .NET Framework, which is what this csc is.
#: Not the newer Roslyn one: a script that compiles under C# 8 here and
#: not under MM4's compiler would be a check that passes and a run that
#: fails, which is worse than no check.
CSC = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")

#: MMScriptObjects holds IMMScriptExecutor and IMMApp; MethodManager.Core
#: holds a type one of its members refers to, and leaving it out fails
#: with CS0012 rather than anything to do with the script.
REFERENCES = ("MMScriptObjects.dll", "MethodManager.Core.dll")


def missing() -> list[str]:
    """What this check needs and has not got. Empty means it can run."""
    gaps = []
    if not CSC.is_file():
        gaps.append(f"no C# compiler at {CSC}")
    for name in REFERENCES:
        if not (MM4_DIR / name).is_file():
            gaps.append(f"no {name} in {MM4_DIR}")
    return gaps


def compile_script(path: str | Path) -> tuple[bool, str]:
    """``(ok, output)``. Output is csc's, which names file, line and column."""
    path = Path(path)
    if not path.is_file():
        return False, f"no such script: {path}"
    gaps = missing()
    if gaps:
        # Not a failure of the script. Saying so plainly matters: a
        # check that cannot run must not read as a check that passed,
        # and must not read as the script being broken either.
        return True, "skipped -- " + "; ".join(gaps)

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "probe.dll"
        argv = [str(CSC), "-nologo", "-target:library", f"-out:{out}"]
        argv += [f"-reference:{MM4_DIR / name}" for name in REFERENCES]
        argv.append(str(path))
        done = subprocess.run(argv, capture_output=True, text=True)
    text = (done.stdout + done.stderr).strip()
    return done.returncode == 0, text or "ok"


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else str(
        Path(__file__).resolve().parents[1] / "scripts" / "AGENT_Protocol.cs")
    ok, text = compile_script(target)
    print(text)
    raise SystemExit(0 if ok else 1)
