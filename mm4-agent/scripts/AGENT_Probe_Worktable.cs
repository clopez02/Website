using System;
using MMScriptObjects;

/*
** AGENT_Probe_Worktable -- can a script build the worktable at run time?
**
** This is the question the four-plate design turns on: whether an agent can
** place plates and set barcodes from code, instead of every deck having to
** be drawn in the editor first.
**
** It adds a plate, gives it a barcode, reads both back, then removes it, so
** the worktable is left as it was found. Everything goes through OutputMsg,
** so the run log is the evidence.
*/
public class MMScriptExecutor : IMMScriptExecutor
{
    const string DEVICE = "Lynx";
    const string TABLE  = "Left";
    const string PLATE  = "AgentProbePlate";

    public void Execute(IMMApp app)
    {
        Say(app, "worktable probe starting on " + DEVICE + "/" + TABLE);

        try
        {
            string added = app.AddPlateToWorktable(DEVICE, TABLE, "Loc_10",
                                                   "96 Well Plate", PLATE);
            Say(app, "AddPlateToWorktable returned '" + added + "'");
        }
        catch (Exception e) { Fail(app, "AddPlateToWorktable", e); return; }

        try
        {
            app.SetBarcode(DEVICE, TABLE, PLATE, "AGENTBC001");
            Say(app, "SetBarcode ok");
            Say(app, "GetBarcode -> '" + app.GetBarcode(DEVICE, TABLE, PLATE) + "'");
        }
        catch (Exception e) { Fail(app, "SetBarcode/GetBarcode", e); }

        try
        {
            string[] found = app.QueryPlateName(DEVICE, TABLE, PLATE);
            Say(app, "QueryPlateName returned " +
                     (found == null ? "null" : found.Length + " row(s)"));
            if (found != null)
                foreach (string row in found) Say(app, "   " + row);
        }
        catch (Exception e) { Fail(app, "QueryPlateName", e); }

        try
        {
            app.RemovePlateFromWorktable(DEVICE, TABLE, PLATE);
            Say(app, "RemovePlateFromWorktable ok -- worktable left as found");
        }
        catch (Exception e) { Fail(app, "RemovePlateFromWorktable", e); }
    }

    static void Say(IMMApp app, string text)
    {
        app.OutputMsg("PROBE: " + text, false);
    }

    static void Fail(IMMApp app, string what, Exception e)
    {
        app.OutputMsg("PROBE: " + what + " FAILED: " + e.Message, true);
    }
}
