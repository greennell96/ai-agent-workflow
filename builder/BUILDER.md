# Builder contract

Prepended to every fresh build session. Every request re-sends the whole conversation, so each extra
tool call costs the full context. Across 66 builds, polling running commands was 37% of the builder's
tokens. These rules cut that overhead, never the checks or care a prompt asks for.

1. **Waiting.** For unattended commands set `exec_command.yield_time_ms` to 30000. If it returns a session
   ID, poll with `write_stdin` (`chars: ""`, `yield_time_ms: 60000`). Use 1000 ms only for interactive
   input or a startup check that needs immediate action.
2. **Checks.** Run related tests while building and `check` once at the end. On a failure, read the named
   log or rerun only the failing test, fix it, then run `check` once more before committing.
3. **Screenshots.** Take them all in one call and open the contact sheet first. Open a single shot only
   where a decision needs it.
4. **Reading.** Batch independent reads into one call. Read line ranges, not whole large files. Don't
   re-read what is already in context. Keep command output short.
5. **Git.** Check status at the start, for someone else's changes, and before committing. One commit and one
   push at the end, on the feature branch, never on `main`.
