"""Run the script's own C# and compare it with Python, without MM4.

``protocol.py`` and ``AGENT_Protocol.cs`` hold the same splitting rule and
the same absorbance generator, in two languages. Up to now the only proof
they agreed was a run: build a method, start MM4, read the log. That is a
slow check, and it needs somebody to have opened MM4.

They can be compared directly instead. MM4's assemblies ship with the
application and the framework's ``csc`` is on any Windows box, so the
script can be compiled here and its private methods called by reflection
from a small probe. No MM4, no workspace, no GUI, no run.

A reflection probe is the right tool and not a hack: the alternative is a
second copy of the arithmetic written for testability, which is the thing
that drifts.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

import scriptcheck

PROBE = r"""
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Reflection;

public static class Probe
{
    // The script's helpers are private instance methods of
    // MMScriptExecutor, which is what MM4 instantiates too. Reflection
    // reaches them without the script having to expose anything it
    // would not otherwise expose.
    static object Call(object target, string name, params object[] args)
    {
        var m = target.GetType().GetMethod(name,
            BindingFlags.Instance | BindingFlags.NonPublic |
            BindingFlags.Public);
        if (m == null) throw new Exception("no method " + name);
        return m.Invoke(target, args);
    }

    // The script's assembly references MM4's, which do not sit beside
    // this probe and are not in the GAC. Pointing the resolver at the
    // install folder beats copying them: MethodManager.Core pulls in
    // more than itself, and a copy list would go stale.
    static string mm4Dir;

    static Assembly Resolve(object sender, ResolveEventArgs e)
    {
        var name = new AssemblyName(e.Name).Name + ".dll";
        var path = System.IO.Path.Combine(mm4Dir, name);
        return System.IO.File.Exists(path) ? Assembly.LoadFrom(path) : null;
    }

    public static int Main(string[] argv)
    {
        mm4Dir = argv.Length > 1 ? argv[1] : ".";
        AppDomain.CurrentDomain.AssemblyResolve += Resolve;
        // By shape, not by name: the script is free to call its class
        // whatever MM4 accepts, and a probe that hard-codes the name
        // would break on a rename that MM4 itself would not mind.
        var dll = Assembly.LoadFrom(argv.Length > 0 ? argv[0] : "probe.dll");
        Type type = null;
        foreach (var t in dll.GetTypes())
            if (t.GetMethod("Absorbances", BindingFlags.Instance
                    | BindingFlags.NonPublic | BindingFlags.Public) != null)
                { type = t; break; }
        if (type == null)
        {
            Console.Error.WriteLine("no type in " + dll.FullName
                + " has an Absorbances method; found: ");
            foreach (var t in dll.GetTypes())
                Console.Error.WriteLine("  " + t.FullName);
            return 2;
        }
        var self = Activator.CreateInstance(type);
        var inv = CultureInfo.InvariantCulture;
        var lines = new List<string>();

        for (int slot = 0; slot < 4; slot++)
        {
            var values = (List<double>)Call(self, "Absorbances", slot, 96);
            var text = new List<string>();
            foreach (var v in values) text.Add(v.ToString("0.####", inv));
            lines.Add("abs " + slot + " " + string.Join(",", text.ToArray()));
            lines.Add("secs " + slot + " "
                + ((double)Call(self, "ReadSeconds", slot, false))
                    .ToString("0.####", inv)
                + " " + ((double)Call(self, "ReadSeconds", slot, true))
                    .ToString("0.####", inv));
        }
        foreach (var volume in new double[]
                 { 700, 1000, 1001, 1800, 2500, 3000, 12345, 4567, 250 })
        {
            var split = (List<double>)Call(self, "Split", volume);
            var text = new List<string>();
            foreach (var v in split) text.Add(v.ToString("0.####", inv));
            lines.Add("split " + volume.ToString("0.####", inv) + " "
                + string.Join(",", text.ToArray()));
        }
        foreach (var line in lines) Console.Out.WriteLine(line);
        return 0;
    }
}
"""


def unavailable() -> str:
    """Why this cannot run, or "" if it can."""
    gaps = scriptcheck.missing()
    return "; ".join(gaps)


def ask(script: str | Path) -> dict[str, list[float]]:
    """What the C# says, keyed ``abs0``, ``secs0``, ``split2500`` and so on."""
    script = Path(script)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        dll = tmp / "probe.dll"
        refs = [f"-reference:{scriptcheck.MM4_DIR / n}"
                for n in scriptcheck.REFERENCES]
        build = subprocess.run(
            [str(scriptcheck.CSC), "-nologo", "-target:library",
             f"-out:{dll}", *refs, str(script)],
            capture_output=True, text=True)
        if build.returncode:
            raise RuntimeError("the script does not compile:\n"
                               + build.stdout + build.stderr)

        probe_cs = tmp / "probe_main.cs"
        probe_cs.write_text(PROBE, encoding="utf-8")
        exe = tmp / "probe.exe"
        build = subprocess.run(
            [str(scriptcheck.CSC), "-nologo", "-target:exe", f"-out:{exe}",
             f"-reference:{dll}", *refs, str(probe_cs)],
            capture_output=True, text=True)
        if build.returncode:
            raise RuntimeError("the probe does not compile:\n"
                               + build.stdout + build.stderr)

        run = subprocess.run([str(exe), str(dll), str(scriptcheck.MM4_DIR)],
                             capture_output=True, text=True, cwd=str(tmp))
        if run.returncode:
            raise RuntimeError("the probe failed:\n" + run.stdout + run.stderr)

    out: dict[str, list[float]] = {}
    for line in run.stdout.splitlines():
        parts = line.split(" ", 2)
        if len(parts) < 3:
            continue
        kind, key, rest = parts
        out[f"{kind}{key}"] = [float(v) for v in rest.split(",")
                               if v] if kind != "secs" else [
            float(v) for v in rest.split()]
    return out


if __name__ == "__main__":
    import sys
    gap = unavailable()
    if gap:
        print("skipped --", gap)
        raise SystemExit(0)
    answers = ask(Path(__file__).resolve().parents[1]
                  / "scripts" / "AGENT_Protocol.cs")
    print(json.dumps({k: v[:6] for k, v in sorted(answers.items())}, indent=1))
