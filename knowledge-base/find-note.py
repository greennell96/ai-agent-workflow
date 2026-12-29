#!/usr/bin/env python3
"""
find-note.py: which note should I open?

Ranks the Markdown notes of a knowledge base for a few words and names the
best section. Put it in a SCRIPTS/ folder inside the knowledge base, or give
the folder with --root.

Usage:
    python3 SCRIPTS/find-note.py "card refund declined"
    python3 SCRIPTS/find-note.py "old supplier prices" --all --top 5

Matching is by whole word, ignoring case, accents and punctuation. Regular
plurals (s/es) match, and so do close word endings (deploy/deployment) at a
slightly lower weight. Common English and Spanish words are ignored.

A match in the file name counts 3, in tags or description 2, and in the text
(the first 60 lines or any heading) 1. Words found in many notes count less.

Folders in PARKED are left out, and named after the results, unless the query
has one of their trigger words, --all is given, or the note says
`parked: false`. ARCHIVE/ needs --include-archive.

A note with `context_gate: [word1, word2]` only appears when the query has one
of those words. Python standard library only.
"""

import os
import re
import math
import argparse
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

KB_ROOT = Path(__file__).resolve().parent.parent

SKIP_DIRS  = {".git", ".obsidian", "__pycache__", "node_modules"}
SKIP_FILES = {"CLAUDE.md", "AGENTS.md", "README.md"}

# Top-level folder -> words that bring its notes back into the results.
# Example: PARKED = {"Old Shop": {"shop", "supplier"}}
PARKED = {}
PARKED_SHOWN = 3  # paths named in the "Parked, not shown" line

BODY_LINES = 60  # lines of file body to scan (after frontmatter)
PREFIX_WEIGHT = 0.8  # a prefix match, against 1.0 for equal or plural
READ_THREADS = 16

STOPWORDS = set("""
    al como con cual cuando de del donde el en es esta este la las lo los mas me
    mi no para pero por que se si sin son su sus tu un una unas unos ya yo
    about an and are as at be by can do does for from go how if in is it its my
    of on or our so that the this to up was we what when where which who why
    with you
""".split())


def tokenize(text: str) -> list:
    """Lowercase words of letters and digits, accents stripped."""
    text = text.lower()
    if not text.isascii():
        text = "".join(c for c in unicodedata.normalize("NFKD", text)
                       if not unicodedata.combining(c))
    return re.findall(r"[^\W_]+", text)


def match_weight(a: str, b: str) -> float:
    """1.0 for equal words or regular plurals, PREFIX_WEIGHT for a close
    prefix, 0.0 otherwise. Both words must come from tokenize()."""
    if a == b:
        return 1.0
    short, long = (a, b) if len(a) <= len(b) else (b, a)
    if not long.startswith(short):
        return 0.0
    ending = long[len(short):]
    if len(short) >= 3 and ending in ("s", "es"):
        return 1.0
    if len(short) >= 4 and len(ending) <= (4 if len(short) >= 6 else 3):
        return PREFIX_WEIGHT
    return 0.0


def _headings(lines: list, first_line: int) -> list:
    """(heading, line number in the file) pairs, skipping fenced code blocks.
    The title (#) is left out: opening the note there saves no reading."""
    found, fence = [], None
    for number, line in enumerate(lines, first_line):
        marker = re.match(r'\s*(`{3,}(?=[^`]*$)|~{3,})(.*)$', line)
        if fence:
            if marker and marker.group(1).startswith(fence) and not marker.group(2).strip():
                fence = None
        elif marker:
            fence = marker.group(1)
        else:
            heading = re.match(r' {0,3}#{2,6}\s+(.+?)(?:\s+#+)?\s*$', line)
            if heading:
                found.append((heading.group(1), number))
    return found


def parse_file(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return {}

    tags, desc, gate, unparked = [], "", [], False
    body_text, first_line = text, 1

    if text.startswith("---"):
        end = text.find("---", 3)
        if end != -1:
            fm = text[3:end]

            tag_match = re.search(r'^tags:\s*(.+)$', fm, re.MULTILINE)
            if tag_match:
                raw = tag_match.group(1).strip().strip("[]")
                tags = [t.strip().lower() for t in raw.split(",") if t.strip()]

            desc_match = re.search(r'^description:\s*(.+)$', fm, re.MULTILINE)
            if desc_match:
                desc = desc_match.group(1).strip().lower()

            # For a note that would match too many unrelated searches
            gate_match = re.search(r'^context_gate:\s*(.+)$', fm, re.MULTILINE)
            if gate_match:
                raw = gate_match.group(1).strip().strip("[]")
                gate = [t.strip().lower() for t in raw.split(",") if t.strip()]

            unparked = bool(re.search(r'^parked:[ \t]*false[ \t]*$', fm,
                                      re.MULTILINE | re.IGNORECASE))

            body_text = text[end + 3:]
            first_line = text.count("\n", 0, end + 3) + 1

    lines = body_text.split("\n")
    headings = _headings(lines, first_line)
    ends = [line for _, line in headings[1:]] + [first_line + len(lines)]
    sections = [(heading, line, " ".join(lines[line - first_line:end - first_line]))
                for (heading, line), end in zip(headings, ends)]

    return {"tags": tags, "desc": desc, "body": " ".join(lines[:BODY_LINES]).lower(),
            "gate": gate, "unparked": unparked,
            "sections": sections}


def _note_paths(include_archive: bool):
    for folder, dirs, files in os.walk(KB_ROOT):
        skip = SKIP_DIRS
        if not include_archive and Path(folder) == KB_ROOT:
            skip = SKIP_DIRS | {"ARCHIVE"}
        dirs[:] = [d for d in dirs if d not in skip]
        for name in files:
            if name.endswith(".md") and name not in SKIP_FILES:
                yield Path(folder, name)


def load_notes(include_archive: bool = False) -> list:
    """Read and tokenise every searchable note once, in path order."""
    paths = sorted(_note_paths(include_archive),
                   key=lambda p: p.relative_to(KB_ROOT).as_posix())
    with ThreadPoolExecutor(max_workers=READ_THREADS) as pool:
        metas = list(pool.map(parse_file, paths))

    notes = []
    for path, meta in zip(paths, metas):
        sections = [(heading, line, set(tokenize(heading)), set(tokenize(text)))
                    for heading, line, text in meta.pop("sections", [])]
        text_words = set(tokenize(meta.get("body", "")))
        for _, _, heading_words, _ in sections:
            text_words |= heading_words
        rel = path.relative_to(KB_ROOT)
        notes.append({
            "path": path,
            "meta": meta,
            "folder": rel.parts[0] if len(rel.parts) > 1 else "",
            "name": set(tokenize(path.stem)),
            "tags": set(tokenize(" ".join(meta.get("tags", [])) + " " + meta.get("desc", ""))),
            "text": text_words,
            "sections": sections,
            "gate": set(tokenize(" ".join(meta.get("gate", [])))),
        })
    return notes


def rank(notes: list, task: str, top_n: int = 3, *, include_parked: bool = False) -> tuple:
    """Return (matches, parked): both lists of (score, path, meta). `parked`
    holds the left-out notes that would have entered the top `top_n`."""
    words = [w for w in tokenize(task) if len(w) >= 2]
    keywords = list(dict.fromkeys([w for w in words if w not in STOPWORDS] or words))

    vocabulary = set()
    for note in notes:
        vocabulary.update(note["name"], note["tags"], note["text"], note["gate"],
                          *(words for _, _, _, words in note["sections"]))

    # keyword -> {note word it matches: weight}
    variants = {}
    for kw in keywords:
        variants[kw] = {w: weight for w in vocabulary if (weight := match_weight(kw, w))}

    def hit(kw: str, note_words: set) -> float:
        return max((variants[kw][w] for w in variants[kw].keys() & note_words), default=0.0)

    # IDF: log((N+1) / (df+1)) + 1 — suppresses keywords that hit many files
    idf = {}
    for kw in keywords:
        df = max(sum(1 for note in notes if hit(kw, note[field]))
                 for field in ("name", "tags", "text"))
        idf[kw] = math.log((len(notes) + 1) / (df + 1)) + 1

    triggered = {folder for folder, triggers in PARKED.items()
                 if any(match_weight(t, w) == 1.0 for t in triggers for w in words)}

    hits = []
    for note in notes:
        if note["gate"] and not any(hit(kw, note["gate"]) for kw in keywords):
            continue  # task doesn't touch any trigger word — file stays dormant
        total = sum(idf[kw] * (3.0 * hit(kw, note["name"])
                               + 2.0 * hit(kw, note["tags"])
                               + 1.0 * hit(kw, note["text"]))
                    for kw in keywords)
        if total > 0:
            left_out = (not include_parked
                        and note["folder"] in PARKED
                        and note["folder"] not in triggered
                        and not note["meta"].get("unparked"))
            hits.append((total, note, left_out))

    hits.sort(key=lambda h: -h[0])  # stable: ties stay in path order

    def result(total: float, note: dict) -> tuple:
        best, heading = 0.0, None
        wanted = [kw for kw in keywords if not hit(kw, note["name"])]
        for text, line, heading_words, words in note["sections"]:
            value = sum(idf[kw] * (hit(kw, heading_words) + hit(kw, words)) for kw in wanted)
            if value > best:
                best, heading = value, (text, line)
        return total, note["path"], dict(note["meta"], heading=heading)

    matches = [result(s, n) for s, n, left_out in hits if not left_out][:top_n]
    parked = [result(s, n) for s, n, left_out in hits[:top_n] if left_out][:PARKED_SHOWN]
    return matches, parked


def find_context(task: str, top_n: int = 3, *, include_archive: bool = False,
                 include_parked: bool = False) -> list:
    return rank(load_notes(include_archive), task, top_n, include_parked=include_parked)[0]


def main() -> None:
    global KB_ROOT
    parser = argparse.ArgumentParser(description="Find which note to open")
    parser.add_argument("task", nargs="+", help="Task keywords to search for")
    parser.add_argument("--top", type=int, default=3, help="Number of results to return (default: 3)")
    parser.add_argument("--include-archive", action="store_true", help="Include notes under ARCHIVE/")
    parser.add_argument("--all", action="store_true", help="Include notes in parked folders")
    parser.add_argument("--root", type=Path, default=KB_ROOT, help="Knowledge base folder")
    args = parser.parse_args()
    KB_ROOT = args.root.resolve()

    task = " ".join(args.task)
    matches, parked = rank(load_notes(args.include_archive), task, args.top,
                           include_parked=args.all)

    print(f"\nTask: {task}")
    print(f"{'Score':>6}  {'File'}")
    print("-" * 70)
    if not matches:
        print("No matches found. Try broader keywords or the index note.")
    for s, path, meta in matches:
        rel  = path.relative_to(KB_ROOT)
        desc = meta.get("desc", "") or ", ".join(meta.get("tags", [])[:6]) or "(no description)"
        print(f"{s:>6.2f}  {str(rel)}")
        print(f"         {desc}")
        if meta.get("heading"):
            heading, line = meta["heading"]
            print(f"         § {heading} (line {line})")
    if parked:
        paths = ", ".join(path.relative_to(KB_ROOT).as_posix() for _, path, _ in parked)
        trigger = parked[0][1].relative_to(KB_ROOT).parts[0].lower()
        print(f'Parked, not shown: {paths} (add "{trigger}" or --all)')
    print()


if __name__ == "__main__":
    main()
