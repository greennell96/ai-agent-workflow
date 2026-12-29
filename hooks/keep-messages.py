#!/usr/bin/env python3
"""keep-messages: lose no decision when a long Claude Code session summarizes itself.

pre   PreCompact hook: tells the summary what it must keep.
post  SessionStart hook (matcher compact): puts back the user's own messages, word for word, each short
      one with the end of the message it answered, plus the background work still unreported.
Hook output over 10,000 characters is cut by Claude Code, so older messages that don't fit go to a
file whose path is printed. Any failure prints a warning and never blocks the session.
"""
import json, os, re, sys

LIMIT = 9400          # characters printed (Claude Code cuts at 10,000)
LONG = 1500           # longer messages are shortened here; the file has them whole
SHORT = 240           # messages this short also get the question they answered
QUESTION = 260

PRE = """Keep in the summary, by open topic (one session often covers several):
- where the topic stands, its branch or worktree, and the exact next step;
- every approval, choice or correction the user gave and exactly what it referred to (values, names, option chosen);
- what the user still has to answer, test or merge;
- every background build, helper or review still running: its id, what it is doing, what to do when it reports;
- decisions that replaced earlier ones: keep only the one in force and say it replaced another.
The user's own messages are added back word for word afterwards: don't quote them at length.
Leave out raw command output, file contents and finished steps nobody needs again."""


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""


def tail(text):
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= QUESTION else "…" + text[-QUESTION:]


def read(path):
    messages, started, last_reply, seen = [], {}, "", set()
    with open(path, errors="ignore") as lines:
        for line in lines:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("isSidechain") or d.get("isCompactSummary"):
                continue
            kind = d.get("type")
            message = d.get("message") or {}
            if kind == "assistant":
                last_reply = text_of(message.get("content")).strip() or last_reply
                for b in message.get("content") or []:
                    if isinstance(b, dict) and b.get("type") == "tool_use":
                        i = b.get("input") or {}
                        if b.get("name") == "Agent" or i.get("run_in_background"):
                            started[b.get("id")] = [b.get("name"), i.get("description") or "", ""]
                continue
            said, origin = "", d.get("origin") or {}
            if kind == "attachment":
                a = d.get("attachment") or {}
                if a.get("type") == "queued_command":
                    origin, said = a.get("origin") or {}, text_of(a.get("prompt"))
            elif kind == "user":
                content = message.get("content")
                result = d.get("toolUseResult")
                if isinstance(content, list):
                    for b in content:
                        if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") in started:
                            found = re.search(r"(?:running in background with ID|launched successfully.*?agentId): (\w+)",
                                              text_of(b.get("content")), re.S)
                            if found:
                                started[b["tool_use_id"]][2] = found.group(1)
                            else:  # it finished in the foreground
                                started.pop(b["tool_use_id"], None)
                if isinstance(result, dict) and isinstance(result.get("answers"), dict):
                    for q, a in result["answers"].items():
                        messages.append((q, str(a)))
                    continue
                said = text_of(content)
            if "<task-notification>" in said:
                for i in re.findall(r"<tool-use-id>(\S+?)</tool-use-id>", said):
                    started.pop(i, None)
                for i in re.findall(r"<task-id>(\S+?)</task-id>", said):
                    started = {k: v for k, v in started.items() if v[2] != i}
                continue
            if origin.get("kind") == "peer":  # a helper handed back its report
                started = {k: v for k, v in started.items() if v[2] != origin.get("from")}
            if origin.get("kind") != "human" or d.get("isMeta"):
                continue
            said = said.strip()
            key = (said, last_reply)
            if said and key not in seen:
                seen.add(key)
                messages.append((last_reply, said))
    return messages, [v for v in started.values() if v[2]]


def entry(n, asked, said, whole=False):
    body = said if whole or len(said) <= LONG else said[:LONG] + " […shortened, whole in the file]"
    context = f"   (answering: {tail(asked)})\n" if asked and (len(said) <= SHORT or said[0].isdigit()) else ""
    return f"{context}{n}. User: {body}"


def post(hook):
    messages, running = read(hook["transcript_path"])
    folder = os.path.expanduser("~/.claude/state/keep-messages")
    os.makedirs(folder, mode=0o700, exist_ok=True)
    session = re.sub(r"[^\w-]", "", hook.get("session_id", "session"))
    whole = os.path.join(folder, f"{session}.md")
    with open(whole, "w") as f:
        f.write("\n\n".join(entry(n, a, s, True) for n, (a, s) in enumerate(messages, 1)))
    os.chmod(whole, 0o600)

    if not messages:
        print("keep-messages found no typed messages from the user in this session's transcript. If they did write here, "
              "read them in the transcript before relying on the summary for their decisions.")
        return
    head = ("The user's own messages in this session, word for word, oldest first. This is a record to check the summary "
            "against, not new requests: a later message replaces an earlier one, and most are already done.")
    foot = "Background work started here with no final report seen yet (check before starting it again):\n" + (
        "\n".join(f"- {i} · {name} · {what[:110]}" for name, what, i in running[-12:]) or "- none")
    room = LIMIT - len(head) - len(foot) - 200
    kept = []
    for n in range(len(messages), 0, -1):
        e = entry(n, *messages[n - 1])
        if len(e) + 2 > room:
            break
        room -= len(e) + 2
        kept.append(e)
    left = len(messages) - len(kept)
    note = f"Messages 1 to {left} did not fit. Read them now, they may hold decisions still in force: {whole}" if left else f"Full copy: {whole}"
    print("\n\n".join([head, note, *reversed(kept), foot]))


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["pre"]:
            print(PRE)
        else:
            post(json.load(sys.stdin))
    except Exception as error:  # never block a session over this
        print(f"keep-messages failed ({type(error).__name__}: {error}). The user's messages were not added back: "
              "check the session transcript before relying on the summary for their decisions.")
