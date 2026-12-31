// The protocol library, and the per-step lists the task 11 driver runs on.
//
// Cyrus, 2026-12-30: "Write out your protocols in C# following some sort
// of class structure I gave you initially for this task. In your input
// file, have plates (1-4) with a column for protocol and if it exists in
// C#, run it with this driver."
//
// So the protocols live HERE, as C# objects built with S(...) in his
// schema, and the input file is only the deck: which protocol is on
// which plate. A plate naming a protocol this file does not define is
// an empty slot, reported by name so the operator can see which one was
// not found rather than wondering why a plate sat out.
//
// Earlier he also said: "we can parse lists in MM4, but emit the list
// from C# - makes troubleshooting a bit easier". One script that logs
// what it emitted beats thirty String Builder steps behind an If chain
// that log nothing.
//
// Modes, set in Cur_ProtocolMode:
//   init  maxSteps, Cur_ActiveSlots, VacStatus0..3, PrioMax, PrioRange
//   step  the per-slot lists for the current k, including the VIs
//   readplan  the read queue: which plates, in what order, which sub
//         runs each read, and which plate is prepped during it
//   read  one plate's result, at the end of its read: the duration it
//         waited and 96 GENERATED absorbances, logged and emitted
//
// Nothing is read from a previous run: init writes every variable the
// driver goes on to read.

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

    // A second delimiter, inside a slot's entry, for the passes one
    // step takes when its volume will not fit in a tip. The slot list
    // is still "+"-joined, so "a~b+c" is slot 1 with two passes and
    // slot 2 with one. It has to be a character the VI string cannot
    // contain, which rules out "," and ";".
    const string PASS = "~";

    // What one tip holds. The boxes here are DDX-96-1250F, so 1250 uL
    // of tip, and this sits under that: a tip filled to the brim drips
    // on the way across the deck and leaves no air for the blowout.
    //
    // PLACEHOLDER. Cyrus, 2026-12-31: "I think DD has a cap below 1250
    // even if the tip says it - not sure which, probably a function of
    // airgaps. 1000 blanket is fine for now - can optimize it later."
    // So the real figure is not 1250 either, and is not yet known.
    // Python's protocol.TIP_CAPACITY holds the same number and the
    // checks derive from it, so the two change together.
    const double TIP_CAPACITY = 1000;

    // ---------------------------------------------------------------
    // The protocol library. Cyrus's schema:
    //     s(<reagent>, <volume>, <cycles>, <sub vacuum profile>, <priority>)
    // Priority is optional and defaults to 0. Wells is an addition, not
    // part of his schema: a 96-character mask, '1' for a well that gets
    // the volume and '0' for one that does not, so two plates can run
    // the same protocol with different wells on. Left out, every well
    // is on.
    // ---------------------------------------------------------------
    List<Protocol> Library()
    {
        return new List<Protocol>
        {
            new Protocol("M1",
                S("01", 700, 3, "Standard_Vac"),
                S("02", 700, 3, "Standard_Vac"),
                S("02", 700, 3, "Standard_Vac")),

            new Protocol("M2",
                S("01", 700, 3, "Standard_Vac"),
                S("03", 700, 3, "Standard_Vac"),
                S("02", 700, 3, "Pulse_Vac"),
                S("04", 700, 3, "Standard_Vac")),

            new Protocol("M3",
                S("01", 700, 3, "Pulse_Vac"),
                S("02", 700, 3, "Standard_Vac"),
                S("08", 700, 3, "Standard_Vac", 2),
                S("02", 700, 3, "Standard_Vac", 1)),

            new Protocol("M4",
                S("05", 700, 3, "Pulse_Vac"),
                S("02", 700, 3, "Standard_Vac"),
                S("07", 700, 3, "Standard_Vac", -1),
                S("07", 700, 3, "Pulse_Vac", 2),
                S("06", 700, 3, "Standard_Vac")),

            // Not one of Cyrus's four. A protocol with a wells mask, so
            // the empty-group VI has something to produce: without it
            // every well is on and every group is "700;0;0", which
            // exercises none of that path.
            // A deliberately broken one, kept so the init validation
            // has something to refuse. Zero cycles is a fault the
            // generator cannot see -- it builds a perfectly good
            // method -- so it is the honest test of the script's own
            // check rather than of the generator's.
            new Protocol("BROKEN",
                S("01", 700, 0, "Standard_Vac")),

            // Task 12. Volumes that will not fit in a tip, so the
            // driver's pass loop has something to split. The two are
            // deliberately out of phase with each other: at step 1
            // plate 1 needs three passes and plate 2 one, and at step
            // 3 it is the other way round. A pass loop bounded by the
            // wrong slot's count, or one whose counter is not reset on
            // the way back into the slot body, gets step 3 wrong while
            // step 1 still looks perfect.
            new Protocol("BIG1",
                S("01", 2500, 2, "Standard_Vac"),
                S("02", 700, 1, "Standard_Vac"),
                S("03", 1800, 1, "Pulse_Vac")),

            new Protocol("BIG2",
                S("01", 700, 1, "Standard_Vac"),
                // Exactly one tipful: the boundary, where an off-by-one
                // in the split gives a second pass of 0 uL.
                S("04", 1000, 2, "Standard_Vac"),
                S("03", 2500, 1, "Standard_Vac")),

            new Protocol("MASK8",
                S("01", 700, 1, "Standard_Vac", 0, "111111110000000000000000000000000000000000000000000000000000000000000000000000000000000000000000")),
        };
    }

    public void Execute(IMMApp app)
    {
        string mode = Get(app, "Cur_ProtocolMode");
        var batch = ReadDeck(app, Get(app, "Cur_ProtocolFile"));

        if (mode == "init")
        {
            // Validate before any work is done. Cyrus: "having the C#
            // validate protocols ... before we execute steps in init is
            // a good catch so we don't perform work just to have an
            // error". A bad vacuum profile used to surface as a missing
            // submethod file nine minutes in, with tips on the head and
            // a plate half processed.
            var faults = Validate(batch);
            if (faults.Count > 0)
            {
                foreach (var f in faults)
                    app.OutputMsg("AGENT_Protocol INVALID: " + f, true);
                throw new Exception("AGENT_Protocol: "
                    + faults.Count + " problem(s) with the protocols; "
                    + "nothing has been run. See the lines above.");
            }
            foreach (var n in Notes)
                app.OutputMsg("AGENT_Protocol note: " + n, false);

            int longest = batch.Max(p => p == null ? 0 : p.Steps.Count);
            Set(app, "maxSteps", longest.ToString());
            Set(app, "Cur_ActiveSlots", batch.Count(p => p != null).ToString());
            // The p loop counts PLATE POSITIONS, not live plates. The
            // lists are indexed by position -- "01+&+01+&" puts plate 3
            // at index 2 -- so bounding the loop by the number of live
            // plates stops short and silently drops the last ones. With
            // a full deck the two numbers are equal, which is why it
            // took a deck with a hole in it to show: plate 3 ran not one
            // transfer and the method reported Success.
            Set(app, "Cur_SlotCount", SLOTS.ToString());
            for (int s = 0; s < SLOTS; s++) Set(app, "VacStatus" + s, "Idle");

            // The sweep runs from the highest priority down to the
            // lowest, but MM4 accepts a StepSize of -1 and does not
            // honour it, so the method counts a counter up across the
            // range and derives the priority by subtraction.
            var prios = batch.Where(p => p != null)
                             .SelectMany(p => p.Steps).Select(s => s.Priority)
                             .ToList();
            int top = prios.Count == 0 ? 0 : prios.Max();
            int bottom = prios.Count == 0 ? 0 : prios.Min();
            Set(app, "PrioMax", top.ToString());
            Set(app, "PrioRange", (top - bottom + 1).ToString());

            app.OutputMsg("AGENT_Protocol init: "
                + string.Join(", ", batch.Select((p, i) =>
                    "plate " + (i + 1) + "=" + (p == null ? "(none)" : p.Name))
                    .ToArray())
                + " | maxSteps=" + longest
                + " activeSlots=" + batch.Count(p => p != null)
                + " prioMax=" + top + " prioRange=" + (top - bottom + 1), false);

            // The whole plan, written out once before anything runs.
            // Not used by the method -- it is for the person reading
            // the log afterwards, who otherwise has to reconstruct it
            // from the per-step lines.
            for (int i = 0; i < batch.Count; i++)
            {
                var p = batch[i];
                if (p == null) continue;
                app.OutputMsg("AGENT_Protocol plan: plate " + (i + 1)
                    + " " + p.Name + " = " + string.Join(", ",
                    p.Steps.Select((s, n) => (n + 1) + ":" + s.Reagent
                        + " " + s.Volume + "uL"
                        + (Split(s.Volume).Count == 1 ? "" :
                           " in " + Split(s.Volume).Count + " passes ("
                           + string.Join("+", Split(s.Volume)
                               .Select(v => Num(v)).ToArray()) + ")")
                        + " x" + s.Cycles
                        + " " + s.Vacuum
                        + (s.Priority == 0 ? "" : " p" + s.Priority)
                        + (s.Wells == null ? "" : " " + s.WellsOn() + "w")
                        ).ToArray()), false);
            }
            return;
        }

        if (mode == "readplan")
        {
            // The read queue, in slot order. Only live slots: an empty
            // slot has no plate to read, and unlike the step lists these
            // are indexed by QUEUE POSITION, not by slot, because the
            // reader takes them one after another and a gap would be a
            // move to nowhere.
            var queue = new List<int>();
            for (int s = 0; s < SLOTS; s++)
                if (batch[s] != null) queue.Add(s);

            var locs = new List<string>();
            var nums = new List<string>();
            var preps = new List<string>();
            for (int i = 0; i < queue.Count; i++)
            {
                locs.Add(SLOT_LOCATION[queue[i]]);
                // The slot NUMBER, not a path. The driver builds the
                // submethod path from it with a String Builder, as it
                // already does for the vacuum subs -- the generator's
                // tag and the Submethods folder are the driver's to
                // know, not the script's.
                nums.Add(queue[i].ToString());
                // What gets prepped while THIS plate reads: the next
                // plate in the queue, which is the whole point of the
                // task. The last read has nothing left to prep, and SKIP
                // rather than an empty entry keeps the list parseable.
                preps.Add(i + 1 < queue.Count
                    ? ElutionPlate(queue[i + 1]) : SKIP);
            }

            Set(app, "Read_Count", queue.Count.ToString());
            Set(app, "Read_Locs", string.Join(SEP, locs.ToArray()));
            Set(app, "Read_Slots", string.Join(SEP, nums.ToArray()));
            Set(app, "Read_Preps", string.Join(SEP, preps.ToArray()));
            Set(app, "Read_Reader", READER_LOCATION);
            var parks = new List<string>();
            for (int i = 0; i < queue.Count; i++)
                parks.Add(PARK_LOCATION[queue[i]]);
            Set(app, "Read_Parks", string.Join(SEP, parks.ToArray()));

            // One mix VI, every well, used on whichever plate is being
            // prepped. Aspirate and dispense take the same string: a mix
            // puts back what it took.
            var mix = new List<string>();
            mix.Add("VI;12;8");
            for (int i = 0; i < 96; i++) mix.Add(MIX_UL + ";0;0");
            Set(app, "Read_MixVI", string.Join(",", mix.ToArray()));

            app.OutputMsg("AGENT_Protocol readplan count=" + queue.Count
                + " locs=" + string.Join(SEP, locs.ToArray())
                + " preps=" + string.Join(SEP, preps.ToArray())
                + " reader=" + READER_LOCATION, false);
            return;
        }

        if (mode == "read")
        {
            // One plate's result, at the end of its read.
            int slot = int.Parse(Get(app, "Cur_ReadSlot"));
            var values = Absorbances(slot, 96);
            var text = new List<string>();
            foreach (var v in values) text.Add(Num(v));
            string joined = string.Join(SEP, text.ToArray());

            Set(app, "Read_Abs", joined);
            Set(app, "Read_AbsSlot", slot.ToString());

            // "GENERATED" is in the line on purpose. Nobody reading this
            // log, and no later agent parsing it, should be able to
            // mistake these for a measurement.
            app.OutputMsg("AGENT_Protocol read slot=" + slot
                + " plate=" + ElutionPlate(slot)
                + " secs=" + Num(ReadSeconds(slot, false))
                + " simsecs=" + Num(ReadSeconds(slot, true))
                + " GENERATED abs=" + joined, false);
            return;
        }

        // k counts from 0 in the method; step numbers count from 1.
        int k = int.Parse(Get(app, "k")) + 1;

        Set(app, "Cur_Reagents", Field(batch, k, s => s.Reagent));
        Set(app, "Cur_VacProfs", Field(batch, k, s => s.Vacuum));
        Set(app, "Cur_Cycles", Field(batch, k, s => s.Cycles.ToString()));
        Set(app, "Cur_Priorities", Field(batch, k, s => s.Priority.ToString()));
        Set(app, "Cur_Volumes", Field(batch, k, s => s.Volume.ToString()));

        // Splitting, task 12. A volume larger than a tip becomes
        // several passes of the same transfer; the slot's entry holds
        // the count, and the driver's innermost loop runs that many
        // times. The count is per slot and NOT a maximum across slots:
        // the passes of one step happen back to back with the same
        // tips on the same plate, so there is nothing for another slot
        // to be kept in step with, and bounding the loop by this slot's
        // own count is what keeps a 3-pass slot from dragging a 1-pass
        // slot through two empty rounds.
        Set(app, "Cur_Passes", Field(batch, k,
            s => Split(s.Volume).Count.ToString()));
        Set(app, "Cur_PassVols", Field(batch, k, s => string.Join(PASS,
            Split(s.Volume).Select(v => Num(v)).ToArray())));

        // The VIs, one per slot, emitted and parsed like every other
        // list. Cyrus: "I would emit Cur_AspVIs and parse for Cur_AspVI
        // (same for dispense) just to keep execution strategy similar
        // (and if plates have different wells on/off), also easier for
        // operators to recover if all structured the same".
        //
        // Building them here rather than in a second script call inside
        // the p loop also takes one call per slot per cycle out of the
        // run, and it is what lets a slot carry its own well mask.
        // Two delimiters now: "+" between slots, "~" between a slot's
        // passes. The driver parses the slot out with one and the pass
        // out of that with the other.
        Set(app, "Cur_AspVIs", Field(batch, k, s => Vis(s)));
        Set(app, "Cur_DispVIs", Field(batch, k, s => Vis(s)));

        // The most cycles any slot wants at this step. Slots with no
        // step k are left out rather than counted as zero: an absent
        // slot is not a slot that wants no cycles, and counting it
        // would drag the maximum down and cut the loop short for
        // everyone else.
        var present = Steps(batch, k).Where(s => s != null).ToList();
        int maxCycles = present.Count == 0 ? 0 : present.Max(s => s.Cycles);
        Set(app, "Cur_CyclesMax", maxCycles.ToString());

        // The VI itself, so the format can be checked from the log
        // rather than taken on trust. Truncated: 96 groups is far more
        // than a log line wants, and the head shows the shape.
        app.OutputMsg("AGENT_Protocol VI: " + Field(batch, k, s =>
        {
            var v = Vi("VI", s, Split(s.Volume)[0]);
            var groups = v.Split(',');
            // head, then how the string actually ends and how many
            // wells were left empty rather than sent a zero.
            return Split(s.Volume).Count + "x "
                 + v.Substring(0, Math.Min(40, v.Length))
                 + "...[" + v.Substring(Math.Max(0, v.Length - 12)) + "]"
                 + " empty=" + groups.Skip(1).Count(g => g.Length == 0)
                 + "/" + (groups.Length - 1);
        }), false);

        // The length matters on its own. Four slots x three passes x 96
        // groups is a long string, and a variable that is silently
        // truncated gives a VI that parses and pipettes the wrong wells
        // rather than an error.
        app.OutputMsg("AGENT_Protocol VI chars: Cur_AspVIs="
            + Get(app, "Cur_AspVIs").Length
            + " Cur_DispVIs=" + Get(app, "Cur_DispVIs").Length, false);

        app.OutputMsg("AGENT_Protocol k=" + k
            + " reagents=" + Get(app, "Cur_Reagents")
            + " vacuums=" + Get(app, "Cur_VacProfs")
            + " cycles=" + Get(app, "Cur_Cycles")
            + " priorities=" + Get(app, "Cur_Priorities")
            + " maxCycles=" + maxCycles
            + " volumes=" + Get(app, "Cur_Volumes")
            + " passes=" + Get(app, "Cur_Passes")
            + " passVols=" + Get(app, "Cur_PassVols")
            + " wellsOn=" + Field(batch, k, s => s.WellsOn().ToString()), false);
    }

    // Everything that would stop the run later, found before it
    // starts. The vacuum profiles are checked against the submethod
    // names the driver builds, which is the pair that actually has to
    // line up.
    List<string> Validate(List<Protocol> batch)
    {
        var faults = new List<string>();
        var notes = Notes;
        var profiles = new[] { "Standard_Vac", "Pulse_Vac" };

        if (!batch.Any(p => p != null))
            faults.Add("no plate carries a protocol this script defines");

        for (int i = 0; i < batch.Count; i++)
        {
            var p = batch[i];
            if (p == null) continue;
            string where = "plate " + (i + 1) + " (" + p.Name + ")";
            if (p.Steps.Count == 0)
                faults.Add(where + " has no steps");
            for (int n = 0; n < p.Steps.Count; n++)
            {
                var s = p.Steps[n];
                string at = where + " step " + (n + 1);
                if (!profiles.Contains(s.Vacuum))
                    faults.Add(at + ": no vacuum profile '" + s.Vacuum
                        + "'. Known: " + string.Join(", ", profiles));
                if (s.Cycles < 1)
                    faults.Add(at + ": cycles is " + s.Cycles
                        + "; a step that runs no cycles is not a step");
                if (s.Volume <= 0)
                    faults.Add(at + ": volume is " + s.Volume);
                // Not a fault: a volume over one tip is the whole
                // point of the splitting. The note is kept because an
                // even split still has a floor -- a volume just over
                // the capacity gives two passes of about half a tip,
                // which is fine, but a capacity someone has lowered
                // far enough would not be.
                else
                {
                    var split = Split(s.Volume);
                    if (split.Count > 1 && split[split.Count - 1] < TIP_CAPACITY / 10)
                        notes.Add(at + ": " + s.Volume + "uL splits into "
                            + split.Count + " passes of only about "
                            + Num(split[split.Count - 1]) + "uL");
                }
                if (s.Reagent == null || s.Reagent.Length == 0)
                    faults.Add(at + ": no reagent");
                if (s.Wells != null && s.Wells.Length != 96)
                    faults.Add(at + ": wells mask is " + s.Wells.Length
                        + " characters, not 96");
            }
        }
        return faults;
    }

    // Things worth saying that are not reasons to refuse the run.
    // Collected during Validate and written to the log after it, so a
    // warning never stops a protocol an operator meant to write.
    readonly List<string> Notes = new List<string>();

    // ---------------------------------------------------------------
    // The deck file: one line per plate, "<plate> <protocol>".
    // ---------------------------------------------------------------
    List<Protocol> ReadDeck(IMMApp app, string path)
    {
        var library = Library().ToDictionary(p => p.Name, p => p);
        var deck = new Protocol[SLOTS];
        var missing = new List<string>();

        foreach (var raw in File.ReadAllLines(path))
        {
            var line = raw.Trim();
            if (line.Length == 0 || line.StartsWith("#")) continue;
            var f = line.Split(new[] { ' ', '\t', ',' },
                               StringSplitOptions.RemoveEmptyEntries);
            if (f.Length < 2) continue;

            int plate;
            if (!int.TryParse(f[0], out plate)) continue;      // a header row
            if (plate < 1 || plate > SLOTS) continue;

            var name = f[1].Trim('"');
            if (name == SKIP || name.Length == 0) continue;
            if (library.ContainsKey(name)) deck[plate - 1] = library[name];
            // "if it exists in C#, run it": a name the library does not
            // have leaves the plate empty. Named in the log, because a
            // typo and a deliberately empty plate look identical on the
            // deck and only one of them is a mistake.
            else missing.Add("plate " + plate + " asks for '" + name + "'");
        }

        if (missing.Count > 0)
            app.OutputMsg("AGENT_Protocol: no such protocol -- "
                + string.Join("; ", missing.ToArray())
                + ". Defined: " + string.Join(", ",
                    library.Keys.ToArray()), false);

        return deck.ToList();
    }

    // ---------------------------------------------------------------
    // VI;<columns>;<rows>,<vol>;<airgap>;<trailing>,... one group per
    // well, in landscape order. Every well is named: a VI has no way to
    // leave one out, so a well that should not be pipetted gets 0.
    // ---------------------------------------------------------------
    // One step's volume as the tipfuls it takes, shared out EVENLY.
    // Cyrus, 2026-12-31: "we should always aim for even splits".
    // 2500 uL at a 1000 uL tip is 833.3 + 833.3 + 833.4, not
    // 1000 + 1000 + 500 -- full-tips-first would make 1001 uL a full
    // tip and then 1 uL, and an even split keeps every pass in the
    // middle of the tip's range where it meters best. Same number of
    // passes either way, so it costs nothing.
    //
    // Counting the passes by subtracting rather than dividing: a float
    // division of 3000/1000 can be 2.9999999999999996, and the ceiling
    // of that is 3 only by luck. The epsilon keeps a volume exactly at
    // the capacity to one pass instead of a second pass of ~0 uL.
    //
    // Counted in whole tenths of a microlitre (PRECISION), so the
    // passes add up to the volume exactly and no two differ by more
    // than one tenth. The same arithmetic is in protocol.split_volume
    // and a test holds the two constants to each other.
    const int PRECISION = 1;

    List<double> Split(double volume)
    {
        int passes = 0;
        double left = volume;
        while (left > TIP_CAPACITY + 1e-9) { passes++; left -= TIP_CAPACITY; }
        passes++;

        // Shared out in whole tenths of a microlitre, so the passes
        // add up to the volume exactly AND no two differ by more than
        // one tenth. Putting the whole rounding error on the last pass
        // looks even and is not: 12345 uL over 13 passes came to
        // twelve of 949.6 and one of 949.8.
        long step = (long)Math.Pow(10, PRECISION);
        long tenths = (long)Math.Round(volume * step,
            MidpointRounding.AwayFromZero);
        long each = tenths / passes;
        long over = tenths % passes;

        var split = new List<double>();
        for (int i = 0; i < passes; i++)
            split.Add((i < over ? each + 1 : each) / (double)step);
        return split;
    }

    // ----------------------------------------------------------------
    // The plate reader (task 13)
    //
    // There is no reader on this workspace and no instrument at all. The
    // reader is a free deck LOCATION that one plate at a time may sit on,
    // and the values are generated here and said to be generated on the
    // line that carries them. Nothing pretends an instrument answered.
    //
    // protocol.py holds the same constants and the same generator, and a
    // test reads both out of these two files and compares them. They have
    // to match, because Python predicts what the log should say.
    // ----------------------------------------------------------------
    const string READER_LOCATION = "Loc_49";
    static readonly string[] SLOT_LOCATION =
        { "Loc_38", "Loc_33", "Loc_40", "Loc_35" };
    // Move Plate moves the TOP-MOST plate at a location -- MM4's own
    // words for the command -- and the elution plate sits under its RPC
    // column plate. So the column plate is lifted to a park location
    // first. One park per slot, never shared: a shared park is a second
    // resource two slots can want at once, and this task is about a
    // pipeline that does not block on the wrong thing.
    static readonly string[] PARK_LOCATION =
        { "Loc_50", "Loc_51", "Loc_52", "Loc_53" };
    const int READ_SECONDS_MIN = 60, READ_SECONDS_MAX = 300;
    const double ABS_MIN = 0.1, ABS_MAX = 2.5;
    const double READ_SIM_SCALE = 0.12;
    const int MIX_UL = 100;

    // A plain LCG, Numerical Recipes' constants, because this script and
    // protocol.py have to produce the SAME numbers and neither language's
    // library random would. Integer arithmetic until the final divide, so
    // there is no float for the two to diverge on.
    const long LCG_A = 1103515245, LCG_C = 12345, LCG_M = 2147483648;

    long Next(ref long state)
    {
        state = (LCG_A * state + LCG_C) % LCG_M;
        return state;
    }

    long ReadSeed(int slot) { return 7919 * (slot + 1); }

    // 60 to 300 s on the instrument, scaled down here for the same reason
    // the vacuum waits are: five minutes proves nothing six seconds does
    // not, and the overlap check still needs the reads to differ.
    double ReadSeconds(int slot, bool simulated)
    {
        long state = ReadSeed(slot);
        long span = READ_SECONDS_MAX - READ_SECONDS_MIN + 1;
        double seconds = READ_SECONDS_MIN + Next(ref state) % span;
        return simulated ? Math.Round(seconds * READ_SIM_SCALE, 1) : seconds;
    }

    List<double> Absorbances(int slot, int wells)
    {
        long state = ReadSeed(slot);
        long steps = (long)Math.Round((ABS_MAX - ABS_MIN) * 1000) + 1;
        Next(ref state);   // the first draw is the duration's
        var values = new List<double>();
        for (int i = 0; i < wells; i++)
            values.Add(Math.Round(ABS_MIN + (Next(ref state) % steps) / 1000.0, 3));
        return values;
    }

    string ElutionPlate(int slot) { return "Elution_0" + (slot + 1); }

    // Every pass of one step, as the VIs the driver will parse one at a
    // time. Joined with PASS, so the whole step is one entry in the
    // slot list and the two-dimensional shape stays one variable.
    string Vis(Step s)
    {
        return string.Join(PASS,
            Split(s.Volume).Select(v => Vi("VI", s, v)).ToArray());
    }

    string Vi(string code, Step s)
    {
        return Vi(code, s, s.Volume);
    }

    string Vi(string code, Step s, double volume)
    {
        var parts = new List<string>();
        parts.Add(code + ";12;8");
        for (int i = 0; i < 96; i++)
            // Cyrus, 2026-12-30: "we don't have to write 0 for MM4
            // specifically, we can write nothing for that well (instead
            // of ...,0,... we write ....,,....)". An empty group is a
            // channel that does not pipette; "0;0;0" is a channel asked
            // to move nothing, which still carries the tip through the
            // motion. The string is shorter too, which matters at 96
            // groups per slot and four slots in one variable.
            parts.Add(s.On(i) ? Num(volume) + ";0;0" : "");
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

    Step S(string reagent, int volume, int cycles, string vacuum)
    {
        return S(reagent, volume, cycles, vacuum, 0, null);
    }

    Step S(string reagent, int volume, int cycles, string vacuum, int priority)
    {
        return S(reagent, volume, cycles, vacuum, priority, null);
    }

    Step S(string reagent, int volume, int cycles, string vacuum,
           int priority, string wells)
    {
        // Reagent stays a STRING. "01" as a number becomes Buffer_1,
        // which is a different plate and not an error.
        return new Step
        {
            Reagent = reagent, Volume = volume, Cycles = cycles,
            Vacuum = vacuum, Priority = priority, Wells = wells,
        };
    }

    class Step
    {
        public string Reagent, Vacuum, Wells;
        public int Cycles, Volume, Priority;

        public bool On(int well)
        {
            return Wells == null || well >= Wells.Length || Wells[well] == '1';
        }

        public int WellsOn()
        {
            int n = 0;
            for (int i = 0; i < 96; i++) if (On(i)) n++;
            return n;
        }
    }

    class Protocol
    {
        public string Name;
        public List<Step> Steps;
        public Protocol(string name, params Step[] steps)
        {
            Name = name;
            Steps = steps.ToList();
        }
    }

    List<Step> Steps(List<Protocol> batch, int k)
    {
        return batch.Select(p => p != null && p.Steps.Count >= k
                                 ? p.Steps[k - 1] : null).ToList();
    }

    string Field(List<Protocol> batch, int k, Func<Step, string> pick)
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
