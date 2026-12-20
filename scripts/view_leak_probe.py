"""Prove scripts.view_leak_check offline on synthetic trace directories (6e; K8). No model calls.

    python -m scripts.view_leak_probe --offline

Each case builds a trace directory in a temporary folder: events.jsonl with a view answer, a
raw request whose input is a JSON document held as a string (as the Editor's is), an
editor_input.json and a ring.json, none holding the answer unless the case plants it.

    1  clean: asked, no hits, exit 0
    2  planted in a raw request, inside the JSON-in-a-string input, case and line breaks changed,
       non-ASCII escaped: caught, in raw/, exit 1
    3  planted in editor_input.json: caught, exit 1
    4  no view event: "not asked", exit 0
    5  an empty answer: "skipped", exit 0
    6  a short answer planted: caught, with the weak-evidence warning
    7  the answer in events.jsonl only: not a hit (the event log is where it belongs)
"""

import argparse
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile

from scripts import view_leak_check as vlc

VIEW = "I think a person should rest before deciding — and say so plainly."
SHORT = "Rest first."


def build(root: Path, name: str, answer=VIEW, asked=True, plant=None, plant_answer=None) -> Path:
    """A synthetic trace. plant: None, "raw" or "editor_input"."""
    d = root / name
    (d / "raw").mkdir(parents=True)
    events = [{"seq": 1, "type": "run_started", "payload": {}}]
    if asked:
        events.append({"seq": 2, "type": "user_response",
                       "payload": {"kind": "view", "answer": answer, "via": "terminal"}})
    (d / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
    planted = plant_answer if plant_answer is not None else answer
    editor_input = {"question": {"canonical_question": "How should one decide?"},
                    "figures": [{"figure_id": "plato", "position": "Deliberate first."}]}
    sent = json.dumps(editor_input, ensure_ascii=False, indent=2)  # the request: clean
    if plant == "raw":  # inside the input document, with a line break and changed case
        doc = dict(editor_input, note="said earlier: " + planted.replace(" ", "\n", 1).swapcase())
        sent = json.dumps(doc, ensure_ascii=False, indent=2)
    if plant == "editor_input":  # in the file only, so the case isolates a non-raw file
        editor_input["figures"][0]["position"] += " " + planted.upper()
    (d / "editor_input.json").write_text(json.dumps(editor_input, ensure_ascii=False, indent=2))
    request = {"request": {"model": "m", "input": [{"role": "user", "content": sent}]},
               "response": {"output": []}}
    (d / "raw" / "0003-editor-rt1.json").write_text(json.dumps(request, indent=2))  # ASCII-escaped
    (d / "ring.json").write_text(json.dumps({"rounds": [], "cast": ["plato"]}))
    return d


def run_main(*dirs) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = vlc.main([str(d) for d in dirs])
    return code, out.getvalue()


def offline() -> int:
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        def case(label, cond, detail):
            rows.append((label, cond, detail))

        d = build(root, "clean")
        r, (code, _) = vlc.check_trace(d), run_main(d)
        case("1  clean: asked, no hits, exit 0", r["asked"] and not r["hits"] and code == 0
             and r["files"] == 3, f"{r} exit {code}")

        d = build(root, "raw", plant="raw")
        r, (code, printed) = vlc.check_trace(d), run_main(d)
        case("2  planted in raw/ (escaped JSON in a string): caught",
             code == 1 and any(f.startswith("raw/") for f, _ in r["hits"])
             and "HIT      raw/0003-editor-rt1.json" in printed, f"hits {r['hits']} exit {code}")

        d = build(root, "input", plant="editor_input")
        r, (code, _) = vlc.check_trace(d), run_main(d)
        case("3  planted in editor_input.json: caught",
             code == 1 and [f for f, _ in r["hits"]] == ["editor_input.json"],
             f"hits {r['hits']} exit {code}")

        d = build(root, "not_asked", asked=False)
        r, (code, printed) = vlc.check_trace(d), run_main(d)
        case("4  no view event: not asked", not r["asked"] and code == 0
             and "view     not asked" in printed, f"{r} exit {code}")

        d = build(root, "skipped", answer="  ")
        r, (code, printed) = vlc.check_trace(d), run_main(d)
        case("5  empty answer: skipped", r["skipped"] and code == 0
             and "skipped" in printed, f"{r} exit {code}")

        d = build(root, "short", answer=SHORT, plant="editor_input")
        r, (code, printed) = vlc.check_trace(d), run_main(d)
        case("6  short answer: caught, weak-evidence warning", code == 1 and r["hits"]
             and "WARNING" in printed and "weak evidence" in printed, f"{printed!r}")

        d = build(root, "events_only")
        r = vlc.check_trace(d)
        case("7  in events.jsonl only: no hit", r["asked"] and not r["hits"], f"{r}")

    for label, ok, detail in rows:
        print(f"{'PASS' if ok else 'FAIL'}  {label}")
        if not ok:
            print(f"      {detail}")
    failed = [" ".join(label.split()) for label, c, _ in rows if not c]  # P11-A: say how many, and which
    print(f"\n{len(rows)} cases · " + (f"{len(failed)} of {len(rows)} failed: {'; '.join(failed)}"
                                      if failed else "all checks passed") + " · 0 model calls")
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    parser.parse_args()
    sys.exit(offline())
