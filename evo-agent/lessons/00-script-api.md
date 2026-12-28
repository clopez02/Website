# Writing scripts through EVOware's API (2026-12-28, before task 0)

- **Tried:** reading and saving a script with `Evoapi.Script`, no sign-in.
- **Failed:** `ReadScript` with a full path returned "Error loading or saving the
  script". `SaveScript` with a full path never came back, because `Evoapi.exe`
  was showing a message box: `Cannot open file C`.
- **Cause:** the API puts EVOware's scripts folder in front of whatever name it is
  given. With names relative to that folder, both calls work.
- **Do next time:** pass relative names, put a time limit on every call, and stop
  only the `Evoapi.exe` that the call started.
- **Not checked:** whether the Script Editor opens the result (task 1).
