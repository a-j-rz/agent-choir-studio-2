"""The offline proof that the Writer asks first, and of the mends that came with it (V2.1). The app itself over a local
socket, on scripts.writer_probe's fakes; the page's own code in a JavaScript engine.

    source guard.sh; python -m scripts.ask_first_probe --offline [PART ...]     # free to run side by side

    checks    each check on the sorting, the to-do list and the questions, both ways; more than one gap; a gap in a title
    run       asked, then drafted: what each call is sent; answered, skipped and all skipped; nothing to rewrite; what is
              refused; no run held up while it waits; the to-do list on paper; a draft from before the Writer asked
    page      the questions, the to-do list and what was praised; Stop, leaving and thirty minutes; HTML is text
    quotes    a quote that runs on to the next piece, and two pieces that aren't neighbours
    top       what the report and the paper say first of a quote that is elsewhere, and of one that is nowhere
    colours   a mark under light words and under dark ones, Word and PowerPoint
    labels    a slide with no title box, known by its largest words; render, the ids and the hashes as they were
"""

import argparse
import asyncio
import io
import json
import os
import re
import sys
import tempfile
from pathlib import Path

from lxml import etree

import scripts.document_probe as dp
import scripts.document_run_probe as drp
import scripts.redraft_probe as rp
import scripts.writer_probe as wp
from scripts import offline_traces

RESULTS, check = drp.RESULTS, drp.check
EVIL = "<img src=x onerror=alert(1)>"


# ---------------------------------------------------------------- the checks

def part_checks() -> None:
    from choir.writer import Source, WriterOutput, check as judged
    from choir.writer_asks import AskingOutput, check_asking, places_in
    asked, own = {"C1": None, "C2": "twelve", "C3": None}, {"S1": "", "S1.1": "Words", "S2": "Title"}
    good = {"sorted": [{"id": "C1", "kind": "rewrite"}, {"id": "C2", "kind": "to_do"}, {"id": "C3", "kind": "keep"}],
            "to_do": [{"do": "Take it out", "places": ["S2"], "comments": ["C2"]}], "questions": [{"asks": "Who?", "places": ["S1.1"], "comments": ["C1"]}]}

    def got(**change):
        return check_asking(AskingOutput.model_validate({**good, **change}), asked, own)
    fine = got()
    check(fine == {"faults": [], "slips": [], "sorted": {"C1": "rewrite", "C2": "to_do", "C3": "keep"}, "to_do": good["to_do"], "questions": good["questions"], "unsaid": []}, "checks: a good sorting is kept as it is", fine)
    q, t = good["questions"][0], good["to_do"][0]
    again = {"C1": "rewrite", "C2": "to_do", "C3": "keep"}
    for name, change, said, differs in (
            ("a comment lost in the sorting counts as rewrite", {"sorted": good["sorted"][:2]}, ["C3 is not sorted"], {"sorted": {**again, "C3": "rewrite"}}),
            ("a comment sorted twice counts as rewrite", {"sorted": [*good["sorted"], {"id": "C3", "kind": "keep"}]}, ["C3 is sorted 2 times"], {"sorted": {**again, "C3": "rewrite"}}),
            ("a sorted comment that isn't there is dropped", {"sorted": [*good["sorted"], {"id": "C9", "kind": "keep"}]}, ["C9 is sorted, and is not one of the comments"], {}),
            ("a question's place that isn't there is dropped, and the question stays", {"questions": [{**q, "places": ["S7.1", "S1.1"]}]}, ["question 1 names S7.1, which is no place in the document"], {}),
            ("a to-do's only place isn't there: the to-do stays", {"to_do": [{**t, "places": ["slide 9"]}]}, ["to-do 1 names slide 9, which is no place in the document"], {"to_do": [{**t, "places": []}]}),
            ("a question's comment that isn't there is dropped, and the question stays", {"questions": [{**q, "comments": ["C7", "C1"]}]}, ["question 1 names C7, which is not one of the comments"], {}),
            ("a question left with no comment is dropped", {"questions": [{**q, "comments": ["C7"]}, q]}, ["question 1 names C7, which is not one of the comments", "question 1 is dropped: it is for no comment"], {}),
            ("a to-do left with no comment is dropped, and its comment kept in sight", {"to_do": [{**t, "comments": []}]}, ["to-do 1 is dropped: it is for no comment"], {"to_do": [], "unsaid": ["C2"]}),
            ("an empty question is dropped", {"questions": [{**q, "asks": " "}, q]}, ["question 1 is dropped: it says nothing"], {}),
            ("of seven questions the first six are kept", {"questions": [{**q, "asks": f"Who {n}?"} for n in range(7)]}, ["7 questions: the first 6 are kept"], {"questions": [{**q, "asks": f"Who {n}?"} for n in range(6)]})):
        bad = got(**change)
        check(bad == {**fine, "slips": said, **differs}, f"checks: {name}; it is recorded, and all else stands", bad)
    check(got(questions=[q] * 6)["slips"] == [], "checks: six questions may be asked")
    check(got(to_do=[])["unsaid"] == ["C2"] and got(to_do=[])["slips"] == [], "checks: one for the author that no to-do names is kept in sight")
    check(check_asking(None, asked, own) == {"faults": ["the answer could not be read"], "slips": [], "sorted": dict.fromkeys(asked, "rewrite"), "to_do": [], "questions": [], "unsaid": []}, "checks: only an answer that can't be read is put aside whole")

    # a place, as a person would write it
    deck, word = {i: "" for n in range(1, 13) for i in (f"S{n}", f"S{n}.1")}, {"D1": "", "D2": "", "D3": "", "D3.1": "", "D4": ""}
    three = ["S9", "S10", "S11"]
    reads = [("S9", deck, ["S9"]), ("[S9]", deck, ["S9"]), ("slide 9", deck, ["S9"]), ("Slide 9", deck, ["S9"]), ("S9.1", deck, ["S9.1"]), ("[S9.1]", deck, ["S9.1"]),
             *((x, deck, three) for x in ("slides 9–11", "slides 9-11", "slides 9 to 11", "Slides 9 to 11", "S9–S11", "slides 9, 10 and 11", "[S9], [S10], [S11]", "[S9] [S10] [S11]", "slide 9 to slide 11")),
             ("slides 9 and 11", deck, ["S9", "S11"]), ("section 3", word, ["D3"]), ("Sections 2 to 4", word, ["D2", "D3", "D4"]), ("[D3.1]", word, ["D3.1"])]
    wrong = [(x, places_in(x, o)) for x, o, want in reads if places_in(x, o) != (want, [])]
    check(not wrong, "checks: a place is read as a person would write it", wrong)
    none = [(x, o) for x, o in (("slide 13", deck), ("S9.7", deck), ("slide 3", word), ("section 3", deck), ("9", deck), ("the last slide", deck), ("", deck), ("slides 11 to 9", deck), ("slide 9 apples", deck))]
    check(all(places_in(x, o) == ([], [x]) for x, o in none), "checks: and what names no place gives none, and is told", [(x, places_in(x, o)) for x, o in none])
    check(places_in("slides 11 to 99999999999", deck) == (["S11", "S12"], ["slides 11 to 99999999999"]), "checks: a range that runs out gives what is there, and is told")
    check(places_in("slide 9, slide 40", deck) == (["S9"], ["slide 40"]), "checks: one of two that isn't there costs only itself")

    text = "# S1 (no title)\n[S1.1] kicker\n[S1.2] The large words\n\n# S2 A title\n[S2.1] Small words\n"
    source = Source("r", text, {"C1": {"where": []}}, {}, {"S1": ["S1.2"]})

    def drafted(place, words, kind="replace", answers=()):
        out = WriterOutput.model_validate({"changes": [{"place": place, "kind": kind, "text": words, "comments": ["C1"], "why": "x"}], "not_changed": []})
        return judged(out, source, {"C1": None}, answers)["changes"][0]
    check([drafted("S2.1", x)["many_gaps"] for x in ("Words [who?] and [when?]", "Words [who?]", "Words")] == [True, False, False], "checks: two gaps in a piece are marked, and one isn't")
    check([drafted(p, "Words [who?]", k)["gap_in_title"] for p, k in (("S2", "replace"), ("S1.2", "replace"), ("S1", "replace"), ("S1.1", "replace"), ("S2.1", "replace"), ("S2", "insert_after"))]
          == [True, True, True, False, False, False] and not drafted("S2", "Words")["gap_in_title"], "checks: a gap in a title, or in the large words that stand for one, is marked, and no other")
    part_drafted()
    answers = [{"question": "Is it 77?", "answer": "Lydia has 12"}, {"question": "Who?", "answer": None}]
    facts = [f["text"] for f in drafted("S2.1", "Say that Lydia has 12 of 77.", answers=answers)["facts"]]
    check(facts == ["77"] and [f["text"] for f in drafted("S2.1", "Say that Lydia has 12.")["facts"]] == ["Lydia", "12"], "checks: an answer is a source of facts; a question's own number isn't, and one in neither is flagged", facts)


def part_drafted() -> None:
    """The three checks on a draft, each both ways."""
    from choir.writer import Source, WriterOutput, check as judged
    label, head = "One team. Six connected capabilities.", "Money"
    text = (f"# S1 (no title)\n[S1.1] kicker\n[S1.2] {label}\n[S1.3] The team keeps the lamps lit at night.\n\n# S2 {head}\n[S2.1] Small words\n[S2.2] Other words\n\n"
            "# S3 Third\n[S3.1] Lines here\n")

    def about(place, found_in=None):
        return {"place": place, "checks": {"found_in": found_in}}
    notes = {"C1": [about("S1", "S1.2")], "C2": [about("S2")], "C3": [about("S3.1")], "C4": [about("S1.2"), about("S1.3")]}
    source = Source("r", text, {i: {"where": [], "points": p} for i, p in notes.items()}, {}, {"S1": ["S1.2"]})

    def got(*changes):
        out = {"changes": [{"kind": "replace", "why": "x", "place": p, "text": x, "comments": c, **(more[0] if more else {})} for p, x, c, *more in changes], "not_changed": []}
        return judged(WriterOutput.model_validate(out), source, dict.fromkeys(["C1", "C2", "C3"]))
    one = lambda *c: got(c)["changes"][0]  # noqa: E731
    new = {"kind": "insert_after"}
    grew = lambda place, words, *more: one(place, words, ["C1"], *more)["grew"]  # noqa: E731
    check(grew("S1.2", label + "x" * 19) and not grew("S1.2", label + "x" * 18), "checks: a slide's label more than half as long again is marked, and one of half as long again isn't")
    check(grew("S2", head + "x" * 16) and not grew("S2", head + "x" * 15), "checks: a heading over by more than 15 characters is marked, and by 15 isn't")
    check(not grew("S1.3", "x" * 300) and not grew("S1.1", "x" * 300) and not grew("S1.2", "x" * 300, new) and not grew("S2", "x" * 300, new), "checks: a line that is no headline may grow, and a new piece has no old one")
    nobody = lambda place, comments, *more: one(place, "Words.", comments, *more)["unmentioned"]  # noqa: E731
    check(nobody("S1.3", ["C1"]) and not nobody("S1.2", ["C1"]), "checks: a line none of its comments is about is marked; the one a quote was found in isn't")
    check(not any(nobody(p, ["C2"]) for p in ("S2", "S2.1", "S2.2")), "checks: a point about a whole part is about every piece in it")
    check(nobody("S1.3", ["C4"]) and nobody("S3.1", ["C2"]) and not nobody("S3.1", ["C2", "C3"]) and nobody("S3.1", []), "checks: only the comments it answers count, and only those that were chosen")
    check(not nobody("S1.3", ["C1"], new) and not nobody("S9.9", ["C1"]), "checks: a new piece replaces no line, and a place that isn't there has its own mark")

    fact = "Keep clients, shorten the time to hire"
    also = lambda *c: [x["also"] for x in got(*c)["changes"]]  # noqa: E731
    check(also(("S1.2", f"This year: {fact}.", ["C1"]), ("S2.1", f"We must KEEP clients; shorten the time.", ["C2"]), ("S3.1", "Nothing of it", ["C3"])) == [[1], [0], []], "checks: five words the same in two changes are marked in both, whatever the capitals and the commas, and in no third")
    check(also(("S1.2", "We keep clients, shorten the queue", ["C1"]), ("S2.1", "They keep clients, shorten the wait", ["C2"])) == [[], []], "checks: four words the same aren't")
    check(also(("S1.3", "The team keeps the lamps lit for all.", ["C1"]), ("S2.1", "Here the team keeps the lamps lit.", ["C2"])) == [[], []], "checks: nor words that one of the two old pieces had")
    check(also(("S1.2", fact, ["C1"], new), ("S3.1", fact, ["C3"], new)) == [[1], [0]], "checks: and two new pieces count as any others")
    counts = got(("S1.2", f"{label} {fact} {fact}", ["C1"]), ("S1.3", fact, ["C1"]))["counts"]
    check((counts["grew"], counts["unmentioned"], counts["said_again"]) == (1, 1, 2), "checks: each is counted in the record", counts)


# ---------------------------------------------------------------- the two runs

async def part_run() -> None:
    import app as server_module
    from choir import writer_asks
    from choir.scorecard import build_scorecard
    from scripts.run_pdf import render_pdf
    held = drp.held()
    money = drp.place_of(held.given.text, "One gift pays")
    model = wp.Model(drp.HUB, drp.good_points(held.given.text), drp.alone, writer=wp.writes(text="Forty crowns from Lydia, and 77 more."))
    async with wp.serving(model) as (server, http):
        run_id = await wp.source_run(server, http, model)
        was, url = wp.hashes(run_id), f"/view/runs/{run_id}"
        ids = [n["id"] for n in (await http.get(f"{url}/comments")).json()["notes"]]
        a, b, c, *rest = ids
        ask = [{"asks": f"Who gives it? {EVIL}", "places": [f"[{money}]", "section 99"], "comments": [a]}, {"asks": "Is it 77?", "places": [], "comments": [a]}]
        do = [{"do": f"Take out the last part {EVIL}", "places": [f'section {money.split(".")[0][1:]}'], "comments": [b]}]  # as the real one wrote them
        model.asker, model.sent = wp.sorts({b: "to_do", c: "keep"}, ask, do), []
        notes = [{"id": i, "adds": "ninety" if i == a else None} for i in ids]
        status, rings, detail = await wp.follow(http, f"{url}/asking", {"notes": notes})
        asking = rings[0]["run_id"]
        summary = await wp.ended(asking)
        sent = json.loads(model.sent[0]["input"][0]["content"])
        events = wp.events_of(asking)
        check(status == 200 and len(model.sent) == 1 and summary["status"] == "complete" and summary["annotations"]["asks_for"] == run_id and summary["annotations"]["run_cap_usd"] == 0.10, "run: first one call, in a run of its own that names its source", (detail, summary))
        check(model.sent[0]["instructions"] == (wp.REPO / "prompts" / "document_ask.md").read_text(encoding="utf-8") and list(sent) == ["document", "comments"] and [x["id"] for x in sent["comments"]] == ids
              and sent["comments"][0]["author_adds"] == "ninety" and sent["document"] == held.given.text, "run: it is sent the document, the ticked comments and what was typed, and the frozen prompt")
        check(wp.payload(events, "asking_input")["message"] == model.sent[0]["input"][0]["content"] and wp.payload(events, "asking_checks")["sorted"][b] == "to_do", "run: the trace has what was sent, and the sorting")
        checks = wp.payload(events, "asking_checks")
        check(checks["slips"] == ["question 1 names section 99, which is no place in the document"] and checks["questions"][0]["places"] == [money] and checks["to_do"][0]["places"] == [money.split(".")[0]]
              and summary["annotations"]["asking"]["slips"] == 1 and checks["faults"] == [], "run: places written as a person would are read; one that isn't there is dropped and recorded, and nothing else goes", checks)
        told = (await http.get(f"{url}/asking/{asking}")).json()
        check([x["asks"] for x in told["questions"]] == [x["asks"] for x in ask] and told["questions"][0]["where"][0]["heading"] and 1700 < told["left_s"] <= 1800, "run: the page is given the questions, where each belongs, and how long there is", told)
        before = (await http.get(f"{url}/comments")).json()
        check(before["draft"] is None and before["asking"] is None and not server._asking, "run: while it waits nothing is drafted, and no place is held")
        other, more, _ = await wp.follow(http, "/ask", {"question": "q"}, until=lambda r: r["type"] == "run_started")
        for _ in range(200):
            if not server._asking:
                break
            await asyncio.sleep(0.02)
        check(other == 200, "run: another run may begin while it waits", other)

        async def draft(answers, asking_id=asking):
            model.sent.clear()
            status, rings, detail = await wp.follow(http, f"{url}/write", {"asking": asking_id, "answers": answers})
            return status, rings, detail, [json.loads(r["input"][0]["content"]) for r in model.sent]
        status, rings, _, (one,) = await draft(["Lydia", None])
        draft_id = rings[0]["run_id"]
        made = (await http.get(f"{url}/comments")).json()
        check([x["id"] for x in one["comments"]] == [a, *rest], "run: only what is sorted as rewrite goes to the Writer: nothing praised, and nothing for the author", [x["id"] for x in one["comments"]])
        check(one["answers"] == [{"question": ask[0]["asks"], "answer": "Lydia"}, {"question": ask[1]["asks"], "answer": None}] and one["comments"][0]["author_adds"] == "ninety", "run: the answer is sent, and a skipped question as skipped", one["answers"])
        check(made["draft"]["changes"][0]["flagged"] == ["77"], "run: the answer is a source of facts; a number in neither is flagged", made["draft"]["changes"][0]["flagged"])
        check(made["draft"]["run_id"] == draft_id and made["asking"]["run_id"] == asking and (await wp.ended(draft_id))["annotations"]["asking_run"] == asking, "run: the draft names the run that asked, and the tab has both")
        _, _, _, (none,) = await draft([None, ""])
        check([x["answer"] for x in none["answers"]] == [None, None], "run: all skipped: each goes as skipped", none["answers"])
        bad = [(await draft(x, i))[0] for x, i in ((["x"], asking), (["a\nb", None], asking), (["x" * 501, None], asking), ([None, None], run_id), ([None, None], draft_id))]
        check(bad == [422] * 5 and not model.sent and not server._asking, "run: too few answers, two lines, too long, and a run that didn't ask are refused", bad)
        late = writer_asks.ASKING_WAIT_S
        writer_asks.ASKING_WAIT_S = 0
        status, _, detail, sent_ = await draft([None, None])
        writer_asks.ASKING_WAIT_S = late
        check((status, detail, sent_) == (422, writer_asks.TOO_LATE, []), "run: after thirty minutes it is refused, in a sentence", detail)

        # the to-do list on paper
        page = rp.paper((await http.get(f"{url}/pdf")).content)
        card = build_scorecard(offline_traces.root() / run_id)
        check("For you to do" in page and "☐ Take out the last part <img" in page and page.index("For you to do") < page.index("Recommendations"), "run: the to-do list is on paper, before the recommendations, as text")
        check("For you to do" not in rp.paper(render_pdf(card)), "run: and where there is none, nothing is said of it")

        # nothing to rewrite
        model.asker, model.sent = wp.sorts({i: "keep" if i == c else "to_do" for i in ids}, [], do), []
        status, rings, _ = await wp.drafted(http, run_id, [{"id": i} for i in ids])
        now = (await http.get(f"{url}/comments")).json()
        check(status == 422 and [drp.seat(r) for r in model.sent] == ["writer_asking"], "run: nothing to rewrite: one call, and the server makes no second", status)
        check(now["asking"]["run_id"] != asking and set(now["asking"]["sorted"].values()) == {"keep", "to_do"} and now["draft"]["run_id"] != draft_id, "run: its to-do list is the one shown, and the earlier draft stays")
        check(a in now["asking"]["unsaid"] and b not in now["asking"]["unsaid"], "run: and what nothing was said of is named")

        # a sorting that can't be read
        for name, asker in (("can't be read", lambda m: {"sorted": "none"}),):
            model.asker, model.sent = asker, []
            status, rings, _ = await wp.drafted(http, run_id, [{"id": i} for i in ids])
            asks = (await http.get(f"{url}/comments")).json()["asking"]
            got = json.loads(model.sent[-1]["input"][0]["content"])
            check(status == 200 and rings[-1]["type"] == "run_complete" and [x["id"] for x in got["comments"]] == ids and got["answers"] == [] and len(asks["faults"]) == 1, f"run: a sorting that {name}: the draft goes on with everything, and the fault is kept", asks["faults"])

        # a draft from before the Writer asked: the same run without what is new in it
        folder = offline_traces.root() / draft_id
        old = offline_traces.root() / (draft_id[:8] + "T235959Z-" + draft_id[-8:])
        old.mkdir()
        lines = [json.loads(x) for x in (folder / "events.jsonl").read_text().splitlines()]
        for e in lines:
            if e["type"] == "writer_input":
                message = json.loads(e["payload"]["message"])
                del message["answers"], e["payload"]["asking_run_id"]
                e["payload"]["message"] = json.dumps(message)
            if e["type"] == "writer_checks":
                for x in e["payload"]["changes"]:
                    del x["many_gaps"], x["gap_in_title"], x["grew"], x["unmentioned"], x["also"]
        (old / "events.jsonl").write_text("\n".join(map(json.dumps, lines)) + "\n")
        last = json.loads((folder / "summary.json").read_text())
        del last["annotations"]["asking_run"]
        (old / "summary.json").write_text(json.dumps({**last, "started_at": "2999-01-01T00:00:00.000Z"}))
        then = (await http.get(f"{url}/comments")).json()
        file = await http.post(f"{url}/document", json={"document": wp.b64(drp.village()), "draft": old.name, "form": "clean"})
        check(then["draft"]["run_id"] == old.name and then["asking"] is None and file.status_code == 200, "run: a draft from before still opens, and still goes into the file", (then["asking"], file.status_code))
        check("Forty crowns from" in wp.shown(wp.tab_html(then)), "run: and is drawn")
        check(wp.hashes(run_id) == was and server_module is server, "run: the source run is never written to")


# ---------------------------------------------------------------- the page

async def part_page() -> None:
    held = drp.held()
    model = wp.Model(drp.HUB, drp.good_points(held.given.text), drp.alone, writer=wp.writes(text="Words [one?] and [two?]."))
    money = drp.place_of(held.given.text, "One gift pays")
    async with wp.serving(model) as (server, http):
        run_id = await wp.source_run(server, http, model)
        plain = (await http.get(f"/view/runs/{run_id}/comments")).json()
        a, b, c, *rest = [n["id"] for n in plain["notes"]]
        model.asker = wp.sorts({b: "to_do", c: "keep"}, [{"asks": f"Who gives it? {EVIL}", "places": [money], "comments": [a]}, {"asks": "How much?", "places": [], "comments": [a]}],
                               [{"do": f"Take it out {EVIL}", "places": [money], "comments": [b]}])
        _, rings, _ = await wp.follow(http, f"/view/runs/{run_id}/asking", {"notes": [{"id": n["id"]} for n in plain["notes"]]})
        asked = (await http.get(f"/view/runs/{run_id}/asking/{rings[0]['run_id']}")).json()
        await wp.follow(http, f"/view/runs/{run_id}/write", {"asking": rings[0]["run_id"], "answers": ["x", None]})
        data = (await http.get(f"/view/runs/{run_id}/comments")).json()
    went = "let n = 0; eachRing = async (r, heard) => heard({type: 'run_complete', run_id: 'w' + n++}); "
    begin = went + f"ticks.r = {{{a}: {{on: true, adds: ''}}}}; answers = [said(200, {{}}), said(200, {json.dumps(asked)})]; await draft(); const first = PANE.comments(); "
    more = ("toDoText", "copy")
    got = rp.page(begin + "return {first, calls, drafting, ticks};", plain, more)
    first = got["first"]
    order = [first.index(x) for x in ("Who gives it?", "How much?", 'id="unask"', 'id="writeit"')]
    check(order == sorted(order) and first.count("data-answer=") == 2 and "Skip the rest." in first and not any(x in first for x in ('data-k="todo"', 'class="note"')), "page: the questions, and under them the way to stop and the button, in place of the recommendations", order)
    check("<img" not in first and "Who gives it? &#60;img" in first, "page: HTML in a question is text")
    check(money in first[first.index("Who gives it?"):first.index("How much?")], "page: a question says which places it is about")
    check(got["drafting"] is None and len(got["calls"]) == 2, "page: while it waits nothing is going, and nothing more was asked of the server", got["calls"])
    check("data-tick" not in first and 'id="draft"' not in first and 'id="unask"' in first, "page: nothing can be ticked while it waits, and it can be stopped")
    typed = rp.page(begin + f"posed.r.typed[0] = ' Lydia \"{EVIL} '; const mid = PANE.comments(); answers = [said(200, {{}}), said(200, {json.dumps(data)})]; await write('r', posed.r, answered(posed.r)); return {{mid, calls, after: PANE.comments(), posed}};", plain, more)
    check("<img" not in typed["mid"] and "&#34;&#60;img" in typed["mid"], "page: what is typed is kept over a redraw, as text")
    check(typed["calls"][2][0] == "/view/runs/r/write" and json.loads(typed["calls"][2][1]["body"]) == {"asking": asked["run_id"], "answers": [f'Lydia "{EVIL}', None]}, "page: an answer goes as it was typed, and an empty one as skipped", typed["calls"][2])
    after = typed["after"]
    check(typed["posed"] == {} and "data-answer" not in after and after.index('class="new1"') < after.index('data-k="todo" open') < after.index("Take it out &#60;img") < after.index("because it was praised" if "because it was praised" in after else "It was praised") and "<img" not in after and "Copy the list" in after, "page: after the draft come the to-do list, open, as text and with its Copy button, and then what was praised")
    check("There is more than one gap in this piece." in after and "There is a gap in a headline." not in after and "It was praised, so it was left alone." in after, "page: two gaps are said beside the piece, and what was praised is among what wasn't changed")
    titled = json.loads(json.dumps(data))
    titled["draft"]["changes"][0]["checks"].update(many_gaps=False, gap_in_title=True)
    html = rp.page("return PANE.comments();", titled, more)
    check("There is a gap in a headline." in html and "more than one gap" not in html, "page: and so is a gap in a headline")
    LONG, NOBODY = "This headline is much longer than the old one. It may not fit.", "No recommendation is about this line."
    three = json.loads(json.dumps(titled))
    first_, beside = three["draft"]["changes"][0], json.loads(json.dumps(titled["draft"]["changes"][0]))
    third = json.loads(json.dumps(beside))
    beside["place"], third["place"], third["kind"] = "D1.1", "D3.1", "insert_after"
    for x, also in ((first_, [1, 2]), (beside, [0, 2]), (third, [0, 1])):
        x["checks"].update(gap_in_title=False, outside=False, unmentioned=False, grew=False, also=also)
        x.update(gaps=0, facts=0)
    three["draft"]["changes"] = [first_, beside, third]
    bar = lambda d, code="": wp.shown(rp.page(code + "return recsBar();", d, more))  # noqa: E731
    html = rp.page("return PANE.comments();", three, more)
    check("This is also said at D1.1, and in the new piece after D3.1." in html and f"This is also said at {first_['place']}, and in the new piece after D3.1." in html and LONG not in html and NOBODY not in html, "page: a fact said twice says where else, and no other line is said")
    check("No gaps to fill, and no facts to check. 3 changes to look at again: the reason is beside each." in bar(three), "page: and is counted beside Download", bar(three))
    out_ = "leftOut[notes.data.draft.run_id] = {1: true, 2: true}; "
    check("look at again" not in bar(three, out_) and rp.page(out_ + "return PANE.comments();", three, more).count("also said") == 2, "page: with the others left out it is said once: it isn't counted, nor told beside the one that stays", bar(three, out_))
    for key, said in (("grew", LONG), ("unmentioned", NOBODY)):
        only = json.loads(json.dumps(three))
        only["draft"]["changes"] = [only["draft"]["changes"][0]]
        only["draft"]["changes"][0]["checks"].update(also=[], outside=key == "unmentioned")
        clean = bar(only)
        only["draft"]["changes"][0]["checks"][key] = True
        html = rp.page("return PANE.comments();", only, more)
        check(said in html and "look at again" not in clean and "1 change to look at again: the reason is beside it." in bar(only), f"page: “{said}” is beside the piece, and counted", bar(only))
    done = rp.page(f"didIt[notes.data.asking.run_id] = {{0: true}}; const sent = []; globalThis.navigator = {{clipboard: {{writeText: async t => sent.push(t)}}}}; await copy({{id: 'copytodo', dataset: {{}}, textContent: 'Copy the list'}}); return {{html: PANE.comments(), calls, sent}};", data, more)
    check(re.search(r'data-did="0" checked', done["html"]) and done["calls"] == [] and done["sent"][0].startswith(f"- Take it out {EVIL} ("), "page: a to-do is ticked in the page alone, and the list is copied as plain text", done["sent"])
    same = f"const had = JSON.stringify(ticks); "
    stop = rp.page(begin + same + "unask('r', posed.r, 'Stopped, so there is no new wording.'); return {told: toldOf.r, same: had === JSON.stringify(ticks), posed, calls: calls.length, html: PANE.comments()};", plain, more)
    check(stop["same"] and stop["posed"] == {} and stop["calls"] == 2 and "Stopped, so there is no new wording. Your ticks are still there." in stop["html"] and "data-answer" not in stop["html"], "page: Stop while it waits: nothing is drafted, and the ticks stay", stop["told"])
    time_ = rp.page(begin + same + "tooLate('r', posed.r); const early = !!posed.r; posed.r.until = 0; tooLate('r', posed.r); return {early, told: toldOf.r, same: had === JSON.stringify(ticks), posed, calls: calls.length};", plain, more)
    check(time_["early"] and time_["same"] and time_["posed"] == {} and time_["calls"] == 2 and time_["told"].startswith("The thirty minutes are over"), "page: thirty minutes end it too, and not a moment before", time_)
    source = wp.PAGE.read_text(encoding="utf-8")
    check("setTimeout(() => tooLate(mine.run, A), A.left_s * 1000 + 500)" in source and not re.search(r"localStorage[^\n]*(?:posed|didIt)", source), "page: its clock is set, and leaving the page leaves nothing behind")
    nothing = {**asked, "sorted": {a: "to_do", b: "to_do", c: "keep"}, "questions": []}
    none = rp.page(went + f"ticks.r = {{{a}: {{on: true, adds: ''}}}}; answers = [said(200, {{}}), said(200, {json.dumps(nothing)}), said(200, {json.dumps({**plain, 'asking': nothing})})]; await draft(); return {{calls: calls.map(c => c[0]), html: PANE.comments()}};", plain, more)
    check("None of these can be answered with new words, so nothing was drafted." in none["html"] and not any(x.endswith("/write") for x in none["calls"]) and 'data-k="todo" open' in none["html"], "page: nothing to rewrite: it says so, and makes no second call", none["calls"])
    straight = rp.page(went + f"ticks.r = {{{a}: {{on: true, adds: ''}}}}; answers = [said(200, {{}}), said(200, {json.dumps({**asked, 'questions': []})}), said(200, {{}}), said(200, {json.dumps(data)})]; await draft(); return calls.map(c => c[0]);", plain, more)
    check(straight[2] == "/view/runs/r/write", "page: with no questions it goes straight on to the draft", straight)


# ---------------------------------------------------------------- the mends

def part_quotes() -> None:
    from choir.contribution import Point
    from choir.points import check_points
    from document.read import places, render
    text = ("# S1 A heading\n[S1.1] Bring us the problem.\n[S1.2] We will shape the answer together.\n[S1.3] Start early.\n[S1.n1] Say it slowly.\n"
            "[S1.p1] A picture, described by a model, not the author's words: A red field.\n\n# S2 Next one\n[S2.1] Another day begins.\n")

    class Given:
        pass
    Given.text = text

    def got(place, quote):
        made = check_points([Point(**drp.point(place, quote, "x"))], Given, set(), {})[0]
        return made["quote"], made["found_in"]
    line = "Bring us the problem. We will shape the answer together."
    check([got(p, line) for p in ("S1", "S1.1", "S1.2")] == [("found", "S1.1")] * 3, "quotes: one that runs on to the next piece is found, in the first", [got(p, line) for p in ("S1", "S1.1", "S1.2")])
    check(got("S1", f"the problem. We will shape the answer together. Start") == ("found", "S1.1"), "quotes: and over three in a row")
    check(got("S1", "A heading Bring us the problem.") == ("found", "S1"), "quotes: a heading and the piece after it are neighbours")
    check(got("S1", "Bring us the problem. Start early.") == ("not_found", None), "quotes: two pieces that aren't neighbours are not one quote")
    check([got("S1", q) for q in ("Start early. Say it slowly.", "Say it slowly. A red field.", "Start early. A red field.", "Start early. Next one Another")] == [("not_found", None)] * 4, "quotes: nor a slide and its notes, a picture's description, or two slides")
    check(got("S2", line) == ("elsewhere", None) and got("S1.3", line) == ("elsewhere", None), "quotes: one that runs on in another place is elsewhere")
    check(got("S1", "shape the answer together") == ("found", "S1.2"), "quotes: one inside a single piece is found there, as ever")
    check(list(places(text)) and render is not None, "quotes: the text is read as the panel's is")


async def part_top() -> None:
    from choir.findings import findings
    from choir.scorecard import build_scorecard
    from scripts.run_pdf import render_pdf, serious
    from scripts.run_report import render
    held = drp.held()
    money = drp.place_of(held.given.text, "One gift pays")
    pages = {}
    for name, quote in (("elsewhere", "opens on two evenings each week"), ("nowhere", "words that are nowhere in it")):
        model = drp.Model(drp.HUB, lambda fid, round, opened, quote=quote: [drp.point(money, quote, "Quotes it.")], drp.alone)
        with drp.faked(model):
            _, folder, _ = await drp.run(model, document=held)
        card = build_scorecard(folder)
        found = findings(card)
        pages[name] = [c["text"] for c in serious(found)], [c["text"] for c in found["top"]["cards"]], rp.paper(render_pdf(card)), wp.shown(render(card))
    away, nowhere = pages["elsewhere"], pages["nowhere"]
    about = lambda x: [t for t in x if "quote" in t or "cited" in t]  # noqa: E731
    check(not about(away[0]) and not about(away[1]), "top: words that are merely in another place are not said first, on paper or in the report", away[:2])
    said = "These words aren’t in that place. They are elsewhere in the document."
    check(said in away[2] and said in away[3], "top: they are said beside the recommendation, in both")
    check(about(nowhere[0]) and about(nowhere[1]) and "aren’t in the document" in nowhere[0][0] + nowhere[1][0], "top: words that are nowhere in it still are", nowhere[:2])


def marks(data: bytes) -> list[str]:
    return [e.get(rp.tag("w:val")) or next(iter(e)).get("val") for n, x in rp.parts(data).items() if re.search(r"document\.xml|slides/slide\d+\.xml", n)
            for e in etree.fromstring(x).iter(rp.tag("w:highlight"), rp.tag("a:highlight"))]


def part_colours() -> None:
    from document.read import read_document
    from document.redraft import redrafted

    def marked(data, form="clean", kind="replace"):
        block = next(b for p in read_document(data).parts for b in p.blocks if "Some words" in b.text)
        new = block.text.replace("words", "[which?]")
        got = redrafted(data, [{"place": block.id, "kind": kind, "text": new, "old": block.text, "marks": [(new.index("["), new.index("]") + 1)]}], form, rp.WHEN)
        return marks(got.data) if got.put_in else got.not_in
    t = lambda colour="": dp.p(dp.t("Some words", f'<w:color w:val="{colour}"/>' if colour else ""))  # noqa: E731
    dark = '<w:shd w:val="clear" w:color="auto" w:fill="1F2A44"/>'
    styled = lambda shade: dp.p(dp.t("Some words"), props=shade)  # noqa: E731
    for name, body, want in (("dark words", t("202020"), "yellow"), ("words with no colour", t(), "yellow"), ("white words", t("FFFFFF"), "darkRed"), ("pale words", t("FFE08A"), "darkRed"),
                             ("no colour on a dark ground", styled(dark), "darkRed"), ("no colour in a dark cell", dp.tbl(dp.row(dp.cell(t(), dark))), "darkRed"),
                             ("dark words on a dark ground", dp.p(dp.t("Some words", '<w:color w:val="202020"/>'), props=dark), "yellow")):
        data = dp.word(body)
        check([marked(data, f) for f in ("clean", "tracked")] == [[want], [want]], f"colours, Word: {name}: {want}", marked(data))
    check(marked(dp.word(t("FFFFFF")), kind="insert_after") == ["darkRed"], "colours, Word: a new piece after white words")

    def slide(run="", shape="", ground="", style=""):
        box = dp.sp(f"<a:p><a:r><a:rPr>{run}</a:rPr><a:t>Some words</a:t></a:r></a:p>", props=shape)
        if style:
            box = box.replace("<p:txBody>", f"{style}<p:txBody>")

        def change(s):
            s.shapes._spTree.append(dp.xml(box, dp.parse_slide_xml))
            if ground:
                s.background.fill.solid()
                from pptx.dml.color import RGBColor
                s.background.fill.fore_color.rgb = RGBColor.from_string(ground)
        return dp.deck(("", [change], "", False))
    fill = lambda x: f'<a:solidFill><a:{"schemeClr" if x[:2] in ("bg", "tx") else "srgbClr"} val="{x}"/></a:solidFill>'  # noqa: E731
    fade = '<a:gradFill><a:gsLst><a:gs pos="0"><a:srgbClr val="FFFFFF"/></a:gs><a:gs pos="100000"><a:srgbClr val="EEEEEE"/></a:gs></a:gsLst></a:gradFill>'
    shape_style = ('<p:style><a:lnRef idx="1"><a:schemeClr val="accent1"/></a:lnRef><a:fillRef idx="1"><a:schemeClr val="accent1"/></a:fillRef><a:effectRef idx="0"><a:schemeClr val="accent1"/></a:effectRef>'
                   '<a:fontRef idx="minor"><a:schemeClr val="lt1"/></a:fontRef></p:style>')
    for name, data, want in (("white words", slide(fill("FFFFFF")), "8B0000"), ("dark words", slide(fill("102030")), "FFFF00"), ("the theme's own words", slide(), "FFFF00"), ("the theme's light colour", slide(fill("bg1")), "8B0000"),
                             ("white by the shape's style", slide(style=shape_style), "8B0000"), ("a fade on a dark slide", slide(fade, ground="101828"), "8B0000"), ("a fade on a white slide", slide(fade), "FFFF00"),
                             ("a fade in a dark shape", slide(fade, fill("101828")), "8B0000"), ("dark words on a dark slide", slide(fill("102030"), ground="101828"), "FFFF00")):
        check(marked(data) == [want], f"colours, PowerPoint: {name}: {want}", marked(data))

    def table(s):
        t = s.shapes.add_table(2, 1, 0, 0, 999999, 999999).table
        t.cell(0, 0).text, t.cell(1, 0).text = "Some words", "Other lines"
    check(marked(dp.deck(("", [table], "", False))) == ["8B0000"], "colours, PowerPoint: the head of a table in PowerPoint's usual style, which is white")


def sized(*boxes) -> bytes:
    """One slide without a title. Each box: (how far down in inches, [(text, points), …])."""
    import pptx
    from pptx.util import Inches, Pt
    d = pptx.Presentation()
    s = d.slides.add_slide(d.slide_layouts[6])
    for top, lines in boxes:
        frame = s.shapes.add_textbox(Inches(1), Inches(top), Inches(6), Inches(1)).text_frame
        for n, (text, size) in enumerate(lines):
            p = frame.paragraphs[0] if not n else frame.add_paragraph()
            r = p.add_run()
            r.text = text
            r.font.size = Pt(size) if size else None
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


def part_labels() -> None:
    import hashlib
    from choir.writer import Source
    from document.carry import given
    from document.read import Document, labelled, read_document, render
    body = (4, [("Ordinary words that fill the slide, and go on for a while.", 14)])
    deck = sized((0.3, [("01 / KICKER", 11)]), (0.8, [(f"The large words {EVIL}", 30)]), body, (5, [("42%", 60)]))
    record = read_document(deck)
    text = render(record)
    check(record.labels == {"S1": ("S1.2",)} and labelled(record) == {"S1": f"The large words {EVIL}"}, "labels: a slide with no title is known by its largest words near the top, whatever is larger below", record.labels)
    check("# S1 (no title)" in text and text.count("The large words") == 1, "labels: render doesn't have it", text[:200])
    bare = Document.model_validate({k: v for k, v in record.model_dump(mode="json").items() if k != "labels"})
    said = json.dumps([[p.model_dump(mode="json") for p in record.parts], [n.model_dump(mode="json") for n in record.not_read]], ensure_ascii=False, sort_keys=True)
    check(render(bare) == text and given(bare) == given(record) and record.text_sha256 == hashlib.sha256(said.encode()).hexdigest() and bare.text_sha256 == record.text_sha256, "labels: the ids and the hashes are what they are without it")
    check(labelled(bare) == {} and "labels" not in bare.model_dump(mode="json"), "labels: a record from before has none, and reads as it did")
    for name, boxes in (("all one size", [(0.3, [("One line", 14)]), (1, [("Another line", 14)]), body]), ("two boxes as large", [(0.5, [("One card", 30)]), (0.5, [("Two card", 30)]), body]),
                        ("large words only below", [body, (5, [("Low down", 40)])]), ("a long paragraph", [(0.5, [("word " * 40, 30)]), body])):
        check(read_document(sized(*boxes)).labels == {}, f"labels: nothing stands out: {name}", read_document(sized(*boxes)).labels)
    check(read_document(sized((0.5, [("Technology that", 40), ("moves you", 40)]), body)).labels == {"S1": ("S1.1", "S1.2")}, "labels: a headline over two lines is both")
    titled = read_document(dp.deck(("A real title", [dp.sp(dp.ap("Large", "")), ], "", False)))
    check(titled.labels == {}, "labels: a slide with a title keeps it")
    check(Source("r", text, {}, {}).labels == {}, "labels: a run from before has none to check")

    async def shown() -> None:
        import app  # noqa: F401
        points = lambda fid, round, opened: [drp.point("S1", "Ordinary words that fill", "Too plain.")]  # noqa: E731
        model = wp.Model(drp.HUB, points, drp.alone)
        async with wp.serving(model) as (server, http):
            read = (await http.post("/document/read", content=deck)).json()
            run_id = await wp.source_run(server, http, model, deck)
            data = (await http.get(f"/view/runs/{run_id}/comments")).json()
            paper = rp.paper((await http.get(f"/view/runs/{run_id}/pdf")).content)
            from scripts.run_report import render_run
            report = render_run(offline_traces.root() / run_id)  # with the record of each turn, which the page shows itself
        sent = json.dumps(model.sent, ensure_ascii=False)
        check(read["parts"][0]["title"] == f"The large words {EVIL}" and data["notes"][0]["where"][0]["heading"] == f"The large words {EVIL}", "labels: the page has it, before and after")
        check(f"The large words {EVIL}" in paper, "labels: and the paper, as text")
        check("S1 The large words &lt;img" in report and "<img" not in report, "labels: and the report", re.findall(r".{60}Ordinary words that fill.{20}", report)[:2])
        check("# S1 (no title)" in sent and "# S1 The large" not in sent, "labels: no model is given it")
    asyncio.run(shown())


PARTS = {"checks": part_checks, "run": part_run, "page": part_page, "quotes": part_quotes, "top": part_top, "colours": part_colours, "labels": part_labels}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("parts", nargs="*", default=[])
    args = parser.parse_args()
    if os.environ.get("OPENAI_BASE_URL") != "http://127.0.0.1:9" or not args.offline:
        print("run it with --offline, under guard.sh")
        return 2
    with tempfile.TemporaryDirectory(prefix="ask-first-") as d, offline_traces.into(Path(d)):
        for part in args.parts or PARTS:
            try:
                got = PARTS[part]()
                if asyncio.iscoroutine(got):
                    asyncio.run(got)
            except Exception as e:  # noqa: BLE001 — a part that breaks is a failed check
                import traceback
                check(False, f"{part}: ran to its end", "".join(traceback.format_exception(e))[-390:])
    print(f"ask_first_probe: {sum(RESULTS)} of {len(RESULTS)} passed")
    return 0 if RESULTS and all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
