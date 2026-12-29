using System;
using System.Collections.Generic;
using System.IO;
using MMScriptObjects;

/*
** AGENT_Init -- clear the variables a run is about to use, so no run ever
** starts on a value left behind by the last one.
**
** Which variables to clear is read from AGENT_Init.txt in the workspace's
** Scripts folder, written in Cyrus's house style: entries delimited with
** '+', because it is the least common character in parsed files, and '&'
** meaning "skip this slot".
**
**     AgentDone+&+AgentVolume
**
** clears AgentDone and AgentVolume and leaves the middle slot alone.
**
** The list is a FILE rather than a variable on purpose. A workspace variable
** has to be created in MM4's editor first -- SetVariable over the remote API
** answers UnknownVariable for a name the workspace does not already have, and
** adding it to WorkspaceVariables.config by hand does nothing while the
** workspace is loaded. A file in the Scripts folder can be written from
** outside, so an agent can drive this without anyone opening the GUI.
**
** Everything the script does goes to the run log through OutputMsg, so the
** log is the evidence rather than the script's own say-so.
*/
public class MMScriptExecutor : IMMScriptExecutor
{
    public void Execute(IMMApp app)
    {
        string path = Path.Combine(app.WorkspaceScriptsPath, "AGENT_Init.txt");
        if (!File.Exists(path))
        {
            app.OutputMsg("AGENT_Init: no list at " + path, true);
            throw new Exception("AGENT_Init: no list at " + path);
        }

        string list = File.ReadAllText(path).Trim();

        // A script can tell Test mode from Execute mode. Nothing here touches
        // hardware, but saying which mode it ran in makes the log honest.
        app.OutputMsg("AGENT_Init: running in " +
                      (app.IsExecuteMode ? "Execute" : "Test") + " mode.", false);

        List<string> cleared = new List<string>();
        List<string> skipped = new List<string>();
        List<string> unknown = new List<string>();

        foreach (string raw in list.Split('+'))
        {
            string name = raw.Trim();
            if (name.Length == 0) continue;
            if (name == "&") { skipped.Add(name); continue; }

            // GetVariableValue THROWS for a name the workspace does not have,
            // rather than answering null. Catching it here means one bad name
            // is reported instead of killing the run.
            string before;
            try { before = (app.GetVariableValue(name) ?? "").ToString(); }
            catch (Exception) { unknown.Add(name); continue; }

            app.SetVariable(name, "");
            cleared.Add(name + " was '" + before + "'");
        }

        app.OutputMsg("AGENT_Init: cleared " + cleared.Count + " variable(s): " +
                      string.Join(", ", cleared.ToArray()), false);
        app.OutputMsg("AGENT_Init: skipped " + skipped.Count + " slot(s).", false);
        if (unknown.Count > 0)
            app.OutputMsg("AGENT_Init: no such variable: " +
                          string.Join(", ", unknown.ToArray()), true);
    }
}
