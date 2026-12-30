"""Task 8: a C# Run Script step, doing Cyrus's init-and-clear.

Run Script has exactly one parameter that matters, Filename, relative to the
workspace's Scripts folder. The script is a class implementing
IMMScriptExecutor with one Execute(IMMApp app) method; MM4 compiles it at run
time, so a mistake shows up as a failing step rather than at build time.
"""
import sys, os
sys.path.insert(0, r"C:\dev\Website\mm4-agent\tools")
from met import Method, Step, METHOD_DEFAULTS, TYPE_STRING, TYPE_BOOL

WS      = r"C:\MethodManager4\Workspaces\LO5042"
LOGIC   = "05fb9ae8-0bef-44ae-939d-9bcda4238c84"
COMMENT = "b373a8f8-2f99-4c10-aece-1b9a9273f5f1"
SCRIPT  = "d0c5a4f4-d8f0-496c-a957-3231fec42ea9"
MARKER  = "AGENT TASK8 MARKER 4d81ac"


def comment(text):
    return Step("Comment", COMMENT, LOGIC,
                {"Comment": (TYPE_STRING, text), "OutputLog": (TYPE_BOOL, "True")})


def run_script(filename):
    return Step("Run Script", SCRIPT, LOGIC, {
        "Filename": (TYPE_STRING, filename),
        "FilenameVariable": (TYPE_STRING, "")})


m = Method(steps=[comment(MARKER), run_script("AGENT_Init.cs")],
           properties=dict(METHOD_DEFAULTS))
m.properties["UserPermission"] = "True"
m.properties["Description"] = "Task 8: clear this run's variables from C#."
print("settle:", m.settle())
name = sys.argv[1] if len(sys.argv) > 1 else "AGENT Task8 Init.met"
m.write(os.path.join(WS, "Methods", name))
print("wrote", name, "(%d steps)" % len(m.steps))
