using System;
using System.Collections.Generic;
using System.Drawing;
using System.Text;
using System.Windows.Forms;
using MMScriptObjects;

/*
** AGENT_PlateVI -- pick wells on a plate, and turn the picks into a VI.
**
** Cyrus's shape for this: the operator sees the plate, not a number. A grid
** of A1-H12 is shown, the wells they click come back as a binary string, and
** the script builds the VI string from it and hands it to the pipetting
** steps through a variable. So the method is self-contained -- nothing has to
** be pushed in from outside.
**
** Well order is LANDSCAPE, A01..A12 then B01..B12, which is the order a VI
** string is written in and the order GenerateVIs.cs uses here. The run log
** reports channels in the other order, column by column, which is why a VI
** built in log order would misplace 88 of 96 wells. See lesson 06.
**
** The volume comes from the AgentVolume variable. Both the picks and the VI
** go to the run log through OutputMsg, so the run is checkable from outside.
*/
public class MMScriptExecutor : IMMScriptExecutor
{
    const int ROWS = 8, COLS = 12;
    const string ROW_LETTERS = "ABCDEFGH";

    bool[] picked = new bool[ROWS * COLS];
    Form form;

    public void Execute(IMMApp app)
    {
        double volume;
        if (!double.TryParse((app.GetVariableValue("AgentVolume") ?? "").ToString(),
                             out volume) || volume <= 0)
        {
            app.OutputMsg("AGENT_PlateVI: AgentVolume is not a volume.", true);
            throw new Exception("AGENT_PlateVI: set AgentVolume before running.");
        }

        ShowPlate(volume);

        string bits = Bits();
        int count = 0;
        foreach (bool on in picked) if (on) count++;
        if (count == 0)
        {
            app.OutputMsg("AGENT_PlateVI: no wells picked.", true);
            throw new Exception("AGENT_PlateVI: no wells picked.");
        }

        app.OutputMsg("AGENT_PlateVI: picked " + count + " well(s): " + Named(), false);
        // Both readings, because MM4 assigns landscape and most scientists
        // assign portrait. Position 2 is A02 to MM4 and B01 to a scientist.
        // A portrait string used as a landscape one is not an error: it just
        // pipettes the wrong wells. Saying which is which is the guard.
        app.OutputMsg("AGENT_PlateVI: bits landscape (what MM4 uses) " + bits, false);
        app.OutputMsg("AGENT_PlateVI: bits portrait  (how it reads down columns) "
                      + PortraitBits(), false);

        string vi = BuildVI(volume);
        app.SetVariable("AspVI", vi);
        app.SetVariable("DispVI", vi);
        app.OutputMsg("AGENT_PlateVI: VI set, " + vi.Length + " chars, " +
                      volume + " uL per picked well.", false);
    }

    /* A 96-well grid of toggles, laid out the way the plate looks. */
    void ShowPlate(double volume)
    {
        form = new Form();
        form.Text = "Pick the wells -- " + volume + " uL each";
        form.ClientSize = new Size(COLS * 46 + 60, ROWS * 34 + 90);
        form.FormBorderStyle = FormBorderStyle.FixedDialog;
        form.StartPosition = FormStartPosition.CenterScreen;

        for (int col = 0; col < COLS; col++)
        {
            Label head = new Label();
            head.Text = (col + 1).ToString();
            head.TextAlign = ContentAlignment.MiddleCenter;
            head.Location = new Point(46 + col * 46, 8);
            head.Size = new Size(44, 18);
            form.Controls.Add(head);
        }

        for (int row = 0; row < ROWS; row++)
        {
            Label side = new Label();
            side.Text = ROW_LETTERS[row].ToString();
            side.TextAlign = ContentAlignment.MiddleCenter;
            side.Location = new Point(14, 30 + row * 34 + 6);
            side.Size = new Size(26, 20);
            form.Controls.Add(side);

            for (int col = 0; col < COLS; col++)
            {
                CheckBox well = new CheckBox();
                well.Appearance = Appearance.Button;
                well.TextAlign = ContentAlignment.MiddleCenter;
                well.Location = new Point(46 + col * 46, 30 + row * 34);
                well.Size = new Size(44, 30);
                well.Tag = row * COLS + col;          // landscape index
                well.CheckedChanged += Toggled;
                form.Controls.Add(well);
            }
        }

        Button ok = new Button();
        ok.Text = "OK";
        ok.Size = new Size(90, 26);
        ok.Location = new Point(form.ClientSize.Width - 110, form.ClientSize.Height - 36);
        ok.Click += delegate { form.Close(); };
        form.Controls.Add(ok);

        Button all = new Button();
        all.Text = "All";
        all.Size = new Size(70, 26);
        all.Location = new Point(14, form.ClientSize.Height - 36);
        all.Click += delegate
        {
            foreach (Control c in form.Controls)
            {
                CheckBox box = c as CheckBox;
                if (box != null) box.Checked = true;
            }
        };
        form.Controls.Add(all);

        form.ShowDialog();
    }

    void Toggled(object sender, EventArgs e)
    {
        CheckBox box = (CheckBox)sender;
        picked[(int)box.Tag] = box.Checked;
        box.BackColor = box.Checked ? Color.LightSkyBlue : SystemColors.Control;
    }

    string Bits()
    {
        StringBuilder bits = new StringBuilder(picked.Length);
        foreach (bool on in picked) bits.Append(on ? '1' : '0');
        return bits.ToString();
    }

    /* The same picks read down each column first, which is how most people
    ** number a plate. For comparing against a list someone brought with them. */
    string PortraitBits()
    {
        StringBuilder bits = new StringBuilder(picked.Length);
        for (int col = 0; col < COLS; col++)
            for (int row = 0; row < ROWS; row++)
                bits.Append(picked[row * COLS + col] ? '1' : '0');
        return bits.ToString();
    }

    string Named()
    {
        List<string> names = new List<string>();
        for (int i = 0; i < picked.Length; i++)
            if (picked[i])
                names.Add(ROW_LETTERS[i / COLS].ToString() + (i % COLS + 1).ToString("00"));
        return string.Join(",", names.ToArray());
    }

    /* VI;12;8 then 96 groups, in landscape order. A picked well carries the
    ** volume, its air gap and its trailing air gap; an unpicked one is 0,
    ** which turns that channel off entirely rather than moving nothing. */
    string BuildVI(double volume)
    {
        string[] parts = new string[97];
        parts[0] = "VI;12;8";
        for (int i = 0; i < picked.Length; i++)
            parts[i + 1] = picked[i]
                ? volume.ToString() + ";10;5"
                : "0;10;5";
        return string.Join(",", parts);
    }
}
