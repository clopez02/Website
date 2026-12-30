// Emits the per-step lists for the task 11 driver.
//
// Cyrus, 2026-12-30: "we can parse lists in MM4, but emit the list from
// C# - makes troubleshooting a bit easier". MM4 parses with ListParser;
// this builds. The gain is that one script logs what it emitted and why,
// where thirty String Builder steps behind an If chain log nothing and
// have to be read in the editor one at a time.
//
// Reads the protocol file and the current k, and sets:
//     Cur_Reagents  Cur_VacProfs  Cur_Cycles  Cur_CyclesMax
// Call once per pass of loop k, before the c and p loops.
//
// Mode "init" instead sets maxSteps, Cur_ActiveSlots and VacStatus0..3,
// so nothing is read stale from a previous run.

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using MethodManager.Scripting;

public class MMScriptExecutor : IMMScriptExecutor
{
    const string SEP = "+";
    const string SKIP = "&";
    const int SLOTS = 4;

    public void Execute(IMMApp app)
    {
        string path = Get(app, "Cur_ProtocolFile");
        string mode = Get(app, "Cur_ProtocolMode");
        var batch = ReadBatch(path, Get(app, "Cur_ProtocolNames"));

        if (mode == "init")
        {
            int longest = batch.Max(p => p == null ? 0 : p.Count);
            Set(app, "maxSteps", longest.ToString());
            Set(app, "Cur_ActiveSlots", batch.Count(p => p != null).ToString());
            for (int s = 0; s < SLOTS; s++) Set(app, "VacStatus" + s, "Idle");
            app.WriteToOutput("AGENT_Protocol init: maxSteps=" + longest
                + " activeSlots=" + batch.Count(p => p != null));
            return;
        }

        // k counts from 0 in the method; step numbers count from 1.
        int k = int.Parse(Get(app, "k")) + 1;

        Set(app, "Cur_Reagents", Field(batch, k, s => s.Reagent));
        Set(app, "Cur_VacProfs", Field(batch, k, s => s.Vacuum));
        Set(app, "Cur_Cycles", Field(batch, k, s => s.Cycles.ToString()));

        // The most cycles any slot wants at this step. Slots with no step
        // k are left out rather than counted as zero: an absent slot is
        // not a slot that wants no cycles, and counting it would drag the
        // maximum down and cut the loop short for everyone else.
        var present = Steps(batch, k).Where(s => s != null).ToList();
        int maxCycles = present.Count == 0 ? 0 : present.Max(s => s.Cycles);
        Set(app, "Cur_CyclesMax", maxCycles.ToString());

        app.WriteToOutput("AGENT_Protocol k=" + k
            + " reagents=" + Get(app, "Cur_Reagents")
            + " vacuums=" + Get(app, "Cur_VacProfs")
            + " cycles=" + Get(app, "Cur_Cycles")
            + " maxCycles=" + maxCycles);
    }

    class Step
    {
        public string Reagent, Vacuum;
        public int Cycles, Volume, Priority;
    }

    // One slot's protocol, or null for a slot with no plate.
    List<List<Step>> ReadBatch(string path, string names)
    {
        var byName = new Dictionary<string, List<Step>>();
        string current = null;
        foreach (var raw in File.ReadAllLines(path))
        {
            var line = raw.Trim();
            if (line.Length == 0 || line.StartsWith("#")) continue;
            if (line.StartsWith("\"") && !line.Contains("s("))
            {
                current = line.Trim('"');
                byName[current] = new List<Step>();
            }
            else if (current != null)
            {
                foreach (var call in Calls(line))
                    byName[current].Add(Parse(call));
            }
        }

        var batch = new List<List<Step>>();
        foreach (var name in names.Split(new[] { SEP }, StringSplitOptions.None))
            batch.Add(name == SKIP || !byName.ContainsKey(name)
                      ? null : byName[name]);
        return batch;
    }

    IEnumerable<string> Calls(string line)
    {
        int i = 0;
        while ((i = line.IndexOf("s(", i)) >= 0)
        {
            int close = line.IndexOf(')', i);
            if (close < 0) yield break;
            yield return line.Substring(i + 2, close - i - 2);
            i = close + 1;
        }
    }

    Step Parse(string body)
    {
        var f = body.Split(',').Select(x => x.Trim().Trim('"')).ToArray();
        return new Step
        {
            // Reagent stays a STRING. "01" as a number becomes
            // Reagent_1, which is a different plate and not an error.
            Reagent = f[0],
            Volume = int.Parse(f[1]),
            Cycles = int.Parse(f[2]),
            Vacuum = f[3],
            Priority = f.Length > 4 && f[4].Length > 0 ? int.Parse(f[4]) : 0,
        };
    }

    List<Step> Steps(List<List<Step>> batch, int k)
    {
        return batch.Select(p => p != null && p.Count >= k ? p[k - 1] : null)
                    .ToList();
    }

    string Field(List<List<Step>> batch, int k, Func<Step, string> pick)
    {
        // SKIP holds the position of a slot that is empty or finished.
        // Dropping it instead would renumber every slot after it.
        return string.Join(SEP, Steps(batch, k)
            .Select(s => s == null ? SKIP : pick(s)).ToArray());
    }

    string Get(IMMApp app, string name)
    {
        var v = app.GetVariable(name);
        return v == null ? "" : v.ToString();
    }

    void Set(IMMApp app, string name, string value)
    {
        app.SetVariable(name, value);
    }
}
