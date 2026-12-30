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
using MMScriptObjects;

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

            // The priority sweep runs from the highest priority down to
            // the lowest. MM4 cannot count down -- it accepts a step of
            // -1 and does not honour it -- so the method counts a
            // counter up across the range and works the priority out by
            // subtraction. Both ends come from here.
            var prios = batch.Where(p => p != null)
                             .SelectMany(p => p).Select(s => s.Priority)
                             .ToList();
            int top = prios.Count == 0 ? 0 : prios.Max();
            int bottom = prios.Count == 0 ? 0 : prios.Min();
            Set(app, "PrioMax", top.ToString());
            Set(app, "PrioRange", (top - bottom + 1).ToString());
            app.OutputMsg("AGENT_Protocol init: maxSteps=" + longest
            + " activeSlots=" + batch.Count(p => p != null)
            + " prioMax=" + top + " prioRange=" + (top - bottom + 1), false);
            return;
        }

        // Every mode below works on one priority's worth of the batch.
        // Filtering here rather than at each use means k indexes the
        // steps at this priority, which is what the method's loop
        // counts, instead of the written step numbers.
        int prio = ParsePrio(app);
        var atPrio = Filter(batch, prio);

        if (mode == "prio")
        {
            // How many steps the busiest slot has at this priority.
            // Zero is a real answer: the sweep covers a contiguous
            // range, so a priority nobody uses still comes round. The
            // method has to skip the loop rather than run it once,
            // because an MM4 loop is do-while.
            int most = atPrio.Max(p => p == null ? 0 : p.Count);
            Set(app, "Cur_StepsAtPrio", most.ToString());
            app.OutputMsg("AGENT_Protocol prio=" + prio
                + " steps=" + most
                + (most == 0 ? " (nobody at this priority; skipped)" : ""),
                false);
            return;
        }

        if (mode == "vi")
        {
            // Called inside the p loop, once Cur_Volume is parsed out.
            // A skipped slot has no volume and no VI; the driver has
            // already branched away by then, so this is belt and braces.
            string vol = Get(app, "Cur_Volume");
            if (vol == SKIP || vol.Length == 0)
            {
                app.OutputMsg("AGENT_Protocol vi: slot skipped", false);
                return;
            }
            double v = double.Parse(vol);
            Set(app, "AspVI", Vi("VI", v));
            Set(app, "DispVI", Vi("VI", v));
            app.OutputMsg("AGENT_Protocol vi: " + v + " uL to all 96 wells, "
                + Get(app, "AspVI").Length + " chars", false);
            return;
        }

        // k counts from 0 in the method; step numbers count from 1.
        int k = int.Parse(Get(app, "k")) + 1;

        Set(app, "Cur_Reagents", Field(atPrio, k, s => s.Reagent));
        Set(app, "Cur_VacProfs", Field(atPrio, k, s => s.Vacuum));
        Set(app, "Cur_Cycles", Field(atPrio, k, s => s.Cycles.ToString()));

        // The most cycles any slot wants at this step. Slots with no step
        // k are left out rather than counted as zero: an absent slot is
        // not a slot that wants no cycles, and counting it would drag the
        // maximum down and cut the loop short for everyone else.
        var present = Steps(atPrio, k).Where(s => s != null).ToList();
        int maxCycles = present.Count == 0 ? 0 : present.Max(s => s.Cycles);
        Set(app, "Cur_CyclesMax", maxCycles.ToString());

        // The VI strings for this step. One per slot would need one
        // variable per slot; instead the driver asks for the slot it is
        // on, so the script emits the list and the method parses it the
        // same way it parses everything else.
        Set(app, "Cur_Volumes", Field(atPrio, k, s => s.Volume.ToString()));

        app.OutputMsg("AGENT_Protocol prio=" + prio + " k=" + k
            + " reagents=" + Get(app, "Cur_Reagents")
            + " vacuums=" + Get(app, "Cur_VacProfs")
            + " cycles=" + Get(app, "Cur_Cycles")
            + " maxCycles=" + maxCycles
            + " volumes=" + Get(app, "Cur_Volumes"), false);
    }

    // VI;<columns>;<rows>,<vol>;<airgap>;<trailing>,... one group per
    // well, in landscape order. Every well is named: a VI has no way to
    // leave one out, so a well that should not be pipetted gets 0.
    string Vi(string code, double volume)
    {
        var parts = new List<string>();
        parts.Add(code + ";12;8");
        for (int i = 0; i < 96; i++)
            parts.Add(Num(volume) + ";0;0");
        return string.Join(",", parts);
    }

    // "700" not "700.0", and never a comma for the decimal point -- the
    // comma is not the separator inside a group, but a decimal comma
    // would still split a group in two on a machine with that locale.
    string Num(double v)
    {
        return v.ToString("0.####",
            System.Globalization.CultureInfo.InvariantCulture);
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

    // One priority's worth of the batch: each slot keeps only its steps
    // at this priority, in the order they were written. A slot with none
    // keeps its place as an empty list rather than being dropped, so the
    // slot numbering the method parses out stays put.
    List<List<Step>> Filter(List<List<Step>> batch, int prio)
    {
        return batch.Select(p => p == null ? null
                : p.Where(s => s.Priority == prio).ToList()).ToList();
    }

    // The method holds the priority as a number it worked out by
    // subtraction, so it can arrive as "-1" or as "0".
    int ParsePrio(IMMApp app)
    {
        string v = Get(app, "Cur_Prio");
        return v.Length == 0 ? 0 : int.Parse(v.Trim());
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
        var v = app.GetVariableValue(name);
        return v == null ? "" : v.ToString();
    }

    void Set(IMMApp app, string name, string value)
    {
        app.SetVariable(name, value);
    }
}
