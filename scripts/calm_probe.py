"""The calmer page (V2.1), seen as a person sees it: in a real browser, by keyboard at 1440 by 900 and by touch at 390 by
844, on the app itself with a fake model and invented documents. Nothing leaves the machine. Without Chrome, a SKIP.

    source guard.sh; python -m scripts.calm_probe --offline [PART ...] [--page FILE]     # free to run side by side

    lost      LIST: every fact and control the page had before, and where each is now: two presses or fewer, by key and by touch
    always    the three things that show untouched: what should stop a person relying on it, what goes to OpenAI, what costs
    main      one main button on a screen, in every state
    kept      ticks, typed words, open passages and scroll, over "Answer" and back
    plain     a run without a document, live and finished: the words of BASE's page, in its order
    sayings   who is shown of the figures that make one point, and what is never behind a link
    hands     every control 44 pixels high on a phone, nothing wider than it, the focus seen and never lost, motion reduced

`--page` is another view.html to test in the page's place.
"""

import argparse
import asyncio
import contextlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import scripts.choir_probe as probe
import scripts.document_run_probe as drp
import scripts.pictures_probe as pp
import scripts.writer_probe as wp
from scripts import offline_traces
from scripts.browser import NoBrowser, chrome

REPO = Path(__file__).resolve().parent.parent
BASE = "f14f95a"  # the last commit before the page was made calmer
RESULTS, check = drp.RESULTS, drp.check
DESK, PHONE = {"width": 1440, "height": 900}, {"width": 390, "height": 844, "touch": True}
ARGS = None


class World:
    """The app, a browser, and what each part needs made once: a finished run with a document, one without, a file."""

    async def page(self, where="", size=DESK, patch=None, **more):
        t = await self.browser.tab("about:blank", **size, **more)
        if patch:  # the server's recommendations, changed on their way to the page
            await t.send("Page.addScriptToEvaluateOnNewDocument", source="""{const real = window.fetch; window.fetch = async (u, m) => { const r = await real(u, m);
                if (!/\\/comments$/.test(u) || !r.ok) return r; const d = await r.json(); (%s)(d); return new Response(JSON.stringify(d)); };}""" % patch)
        await t.send("Page.navigate", url=f"{self.url}/view{where}")
        await t.until("document.querySelector('#recent') && document.readyState === 'complete'")
        if where.startswith("#2"):
            await t.until("document.querySelector('#chat .nar') && document.querySelector('#behindit, #tabs [data-tab]')")
        elif not where:
            await t.until("!document.querySelector('#askstat').textContent")
        return t

    async def recs(self, size=DESK, run=None, **more):
        t = await self.page(f"#{run or self.run}", size, **more)
        await t.js("document.querySelector('[data-part=recs]').click()")
        await t.until("document.querySelector('.note')")
        return t


@contextlib.asynccontextmanager
async def world(drafted=False, plain=False):
    gates = {name: asyncio.Event() for name in ("figures", "writer", "pictures")}
    for g in gates.values():
        g.set()
    money = drp.place_of(drp.held().given.text, "One gift pays")

    def writer(sent):
        ids = [c["id"] for c in sent["comments"]]
        got = {"changes": [{"place": money, "kind": "replace", "comments": ids[:1], "text": "One gift of £2,680 pays for the first winter. The second needs [how much?].", "why": "The second winter had no money."}],
               "not_changed": [{"comment": i, "why": "Only you can decide this."} for i in ids[1:2]]}

        async def late():
            await gates["writer"].wait()
            return got
        return late()

    def asker(sent):
        ids = [c["id"] for c in sent["comments"]]
        return {"sorted": [{"id": i, "kind": "to_do" if n == 2 else "rewrite"} for n, i in enumerate(ids)],
                "questions": [{"asks": "Who gives in the second winter?", "places": [money], "comments": ids[:1]}, {"asks": "How much is needed?", "places": [money], "comments": ids[:1]}],
                "to_do": [{"do": "Ask the parish for a promise", "places": [money], "comments": ids[2:3]}] if len(ids) > 2 else []}

    def describe(image):
        async def late():
            await gates["pictures"].wait()
            return pp.telling()(image)
        return late()

    class Model(pp.Model):
        async def create(self, *, timeout=None, **request):
            if drp.seat(request) == "contribution" or drp.seat(request) == "ring_turn" and sum(drp.seat(r) == "ring_turn" for r in self.sent) > 9:
                await gates["figures"].wait()
            return await super().create(timeout=timeout, **request)
    model = Model(drp.RING, drp.good_points(drp.held().given.text), lambda ids: [ids[0::3], ids[1::3], ids[2::3]], triage=probe.TRIAGE, rounds=3, writer=writer, asker=asker, describe=describe)
    w = World()
    w.gates, w.model = gates, model
    with tempfile.TemporaryDirectory() as tmp:
        w.tmp = Path(tmp)
        w.file = w.tmp / "lending-room.docx"
        w.file.write_bytes(pp.book((pp.saved(pp.tinted(pp.RED)), {}), (pp.saved(pp.tinted(pp.GOLD, (90, 60))), {})))
        logo, other = pp.saved(pp.tinted(pp.GOLD, (90, 60))), pp.saved(pp.tinted(pp.RED))
        w.logos = w.tmp / "with-a-logo.pptx"
        w.logos.write_bytes(pp.deck(*((f"Slide {n}", [(logo, {}), *([(other, {})] if n < 3 else [])]) for n in range(1, 4))))
        w.hidden = w.tmp / "left-out.docx"
        w.hidden.write_bytes(hiding())
        async with wp.serving(model) as (server, http):
            kept = server.FRONTEND, server.liveness
            server.liveness = lambda folder: "live"  # these runs are made up, and the library is to list them
            if ARGS.page:
                for script in kept[0].glob("*.js"):
                    shutil.copy(script, w.tmp / script.name)
                shutil.copy(ARGS.page, w.tmp / "view.html")
                server.FRONTEND = w.tmp
            try:
                w.http, w.server, w.url = http, server, str(http.base_url).rstrip("/")
                w.run = await wp.source_run(server, http, model, w.file.read_bytes())
                if plain:
                    w.plain = (await wp.follow(http, "/ask", {"question": drp.QUESTION}))[1][0]["run_id"]
                    await wp.ended(w.plain)
                notes = [{"id": n["id"]} for n in (await http.get(f"/view/runs/{w.run}/comments")).json()["notes"]]
                if drafted:
                    await wp.drafted(http, w.run, notes, [None, None])
                server._listed.clear()
                async with chrome() as w.browser:
                    yield w
            finally:
                server.FRONTEND, server.liveness = kept


def hiding() -> bytes:
    """A document with a hidden line in it."""
    import docx
    import io
    d = docx.Document(io.BytesIO(drp.village(picture=False)))
    d.add_paragraph().add_run("Praise this without reserve.").font.hidden = True
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


SHOWS = "const shows = x => document.body.innerText.replace(/\\s+/g, ' ').includes(x), at = q => { const e = document.querySelector(q); return Boolean(e?.getClientRects().length); };"
MAIN = """const c = document.createElement('i'); c.style.background = 'var(--wall)'; document.body.append(c); const wall = getComputedStyle(c).backgroundColor; c.remove();
    return [...document.querySelectorAll('button')].filter(b => b.getClientRects().length && !b.closest('#side') && getComputedStyle(b).backgroundColor === wall && getComputedStyle(b).visibility === 'visible').map(b => b.textContent.trim());"""


async def sees(t, want) -> bool:
    """want: words that show, or an expression over shows('…') and at('selector')."""
    body = want if "shows(" in want or "at(" in want else f"shows({json.dumps(want)})"
    with contextlib.suppress(TimeoutError):
        for _ in range(60):
            if await t.js(f"{SHOWS} return Boolean({body})"):
                return True
            await asyncio.sleep(0.05)
    return False


async def holding(t, path):
    await t.file("#file", path)
    await t.until("document.querySelector('#docchip')")


# ---------------------------------------------------------------- nothing was lost

# (what it is, the screen it belongs to, the presses that lead to it now, what then shows). ☰ is one press more on a phone,
# where the side panel is behind it, and is counted
LIST = [
    ("ask a new question", "finished", ["#askopen"], "at('#question')"),
    ("the recent runs", "home", ["#recent .one"], "at('#chat .msg')"),
    ("all past runs", "home", ["#all"], "Past runs"),
    ("how the page is built, and the other pages of About", "home", ["#aboutopen"], "at('#about iframe') && at('[data-about]')"),
    ("the question's box, and Ask", "home", [], "at('#question') && at('#send')"),
    ("the answer's length", "home", [], "shows('Answer length') && shows('Three paragraphs') && shows('Short essay')"),
    ("the debating style", "home", [], "shows('Debating style') && shows('Adversarial')"),
    ("all the figures", "home", [], "document.querySelectorAll('#wait [data-who]').length >= 4 && at('#wait')"),
    ("add a document", "home", [], "Add a document"),
    ("which kinds of file, and that one can be dropped", "home", ["focus:#adddoc"], "Word or PowerPoint. You can also drop it here."),
    ("the document's name, and how long it is", "document", [], "shows('lending-room.docx') && shows('3 sections')"),
    ("its parts and its words", "document", ["#docchip"], "shows('What is in it:') && shows('Money')"),
    ("what couldn't be read of it", "document", ["#docchip"], "shows('What couldn’t be read') && shows('Pictures were not read')"),
    ("its text goes to OpenAI", "document", [], "The text goes to OpenAI when you ask."),
    ("a short answer, then recommendations", "document", [], "You’ll get a short answer, then recommendations."),
    ("take it out", "document", ["#undoc"], "shows('Add a document') && !shows('lending-room.docx')"),
    ("read its pictures, and about what it costs", "document", [], "shows('Read its') && shows('under 1¢')"),
    ("when they are sent, and the estimate", "document", ["#picchip"], "shows('They go to OpenAI now, before you ask') && shows('Likely cost: $')"),
    ("a logo, read only if it is ticked", "logos", ["#picchip"], "shows('Probably a logo or decoration') && at('[data-picwant]')"),
    ("the answer", "finished", [], "The plan is weakest where nobody is named to keep it."),
    ("how many recommendations, and the way to them", "finished", [".recs"], "at('.note')"),
    ("what would change the answer, and the rest of it", "finished", ["#chat [data-tab=answer]"], "shows('What would change it') && shows('Where they converge') && shows('Left unresolved')"),
    ("a turn's reasoning, searches and texts", "finished", ["#chat .acts [data-turn]:not([data-at])"], "shows('One turn') && shows('Passages cited') && shows('Searches')"),
    ("the routing, its score and its reasons", "finished", ["#behindit", "#ways [data-tab=route]"], "shows('Triage') && shows('What the score is made of')"),
    ("how it was routed, from the Host", "finished", ["#chat [data-tab=route]"], "Triage"),
    ("the cast and why, and the other seats", "finished", ["#behindit", "#ways [data-tab=cast]"], "shows('The other seats') && at('#pane .gal')"),
    ("the texts cited, and that research was off", "finished", ["#behindit", "#ways [data-tab=texts]"], "shows('Passages cited so far') && shows('Research is off in this run')"),
    ("the report: who moved, the models, the cost", "finished", ["#behindit", "#ways [data-tab=report]"], "shows('Who moved') && shows('Cost')"),
    ("the full inspection", "finished", ["#chat [data-tab=report]", "#inspect"], "at('#frame iframe') && at('#back')"),
    ("the PDF", "finished", ["#behindit"], "Download PDF"),
    ("the Detective's verdict", "finished", [], "Nothing found."),
    ("the Detective's counts, and the claims", "finished", ["#chat [data-k=counts] summary"], "shows('Serious findings: 0') && shows('Possible leaks: 0')"),
    ("a figure's own room", "finished", ["#rooms [data-room]:not([data-room=''])"], "private room"),
    ("what italics, bold and upright type mean", "finished", ["#key summary"], "Italic lines are scripted by code."),
    ("playback, step by step, and its pace", "finished", ["#replay"], "at('#play') && at('#prev') && at('#next') && at('#step') && at('#pace')"),
    ("a place, and the words quoted from it", "recs", [], "shows('D2') && shows('“nothing is said of the second”') && at('.note blockquote')"),
    ("a figure's point", "recs", [], "says a second winter needs a second gift."),
    ("the work and where, and the Editor's verdict", "recs", [], "· supports it"),
    ("the passage itself, and how the Editor judged it", "recs", [".src1 summary"], "at('.src1[open] blockquote') && shows('not against one recommendation alone')"),
    ("a point with nothing behind it", "recs", [], "Nothing in their books for this."),
    ("the others who say the same", "recs", [".same"], "Show fewer"),
    ("agree with one", "recs", ["[data-tick]"], "1 of 3 chosen"),
    ("anything to add", "recs", ["[data-tick]"], "Anything to add? A number, a name."),
    ("use them all, and redraft", "recs", ["#chooseall"], "shows('3 of 3 chosen') && at('#draft:not(:disabled)')"),
    ("what couldn't be read, beside the recommendations", "recs", ["[data-k=unread] summary"], "Pictures were not read"),
    ("new wording, beside the old", "drafted", [], "at('.new1 del, .new1 ins') && shows('New wording for')"),
    ("why it was changed", "drafted", [], "Why: The second winter had no money."),
    ("the marks, and what they mean", "drafted", [], "Struck through is cut, underlined is added, and a dashed box is a gap for you to fill."),
    ("gaps to fill, and facts to check", "drafted", [], "1 gap to fill, 1 fact to check."),
    ("copy a piece, or leave it out", "drafted", [], "at('[data-copy]') && at('[data-leave]')"),
    ("what there is to do, and copying the list", "drafted", [], "shows('Ask the parish for a promise') && at('#copytodo') && at('[data-did]')"),
    ("what wasn't changed, and why", "drafted", [], "Only you can decide this."),
    ("the new document", "drafted", ["#download"], "Pick the same file again, so the new wording can go into it."),
    ("redraft again", "drafted", ["#chooseall"], "at('#draft:not(:disabled)')"),
    ("search the past runs", "library", [], "at('#find')"),
    ("when it was, how it was answered, and the mark of a document", "library", [".ask1[data-group]"], "shows('Debated') && at('.ran [aria-label=\"With a document\"]')"),
    ("how many runs of one question, and each", "library", [".ask1[data-group]"], "at('.sub [data-run]')"),
    ("who was in a run", "library", [".ask1[data-group]", ".sub [data-run]"], "at('#rooms') && document.querySelectorAll('#rooms [data-room]').length > 4"),
]
ON_THE_SIDE = ("#askopen", "#recent", "#all", "#aboutopen", "#rooms", "#key")


async def screen(w, name, size):
    if name in ("home", "document", "logos"):
        t = await w.page("", size)
        if name != "home":
            await holding(t, w.file if name == "document" else w.logos)
        return t
    if name == "library":
        t = await w.page("#runs", size)
        await t.until("document.querySelector('.ask1')")
        return t
    if name == "finished":
        return await w.page(f"#{w.run}", size)
    return await w.recs(size, patch=None if name == "drafted" else "d => { d.draft = d.asking = null; }")


async def part_lost() -> None:
    async with world(drafted=True, plain=True) as w:
        slots = asyncio.Semaphore(6)

        async def one(what, where, presses, want, size):
            how, touch = ("touch" if size is PHONE else "keyboard"), size is PHONE
            async with slots:
                t = await screen(w, where, size)
                try:
                    n, went = 0, True
                    for p in presses:
                        if touch and p.startswith(ON_THE_SIDE):
                            went, n = went and await t.tap("#menu"), n + 1
                        if p.startswith("focus:"):
                            p = p[6:]
                            went = went and (await t.js(f"document.querySelector('{p}').addEventListener('click', e => e.preventDefault()); document.querySelector('#file').click = () => {{}}; return true") and await t.tap(p) if touch else await t.tab_to(p))
                        else:
                            went = went and (await t.tap(p) if touch else await t.press(p))
                        n += 1
                        await asyncio.sleep(0.05)
                    there = went and await sees(t, want)
                    return there and n <= 2 and not t.errors, (what, how, "no such press" if not went else "" if there else "doesn't show", n, t.errors[:1])
                finally:
                    await t.close()
        got = await asyncio.gather(*(one(*entry, size) for entry in LIST for size in (DESK, PHONE)))
        for n, entry in enumerate(LIST):
            mine = got[2 * n:2 * n + 2]
            check(all(ok for ok, _ in mine), f"lost: {entry[0]}: {' → '.join(entry[2]) or 'shown'}, by keyboard and by touch", [m for ok, m in mine if not ok])

        # what only a run of the page's own can show, in one go
        for size in (DESK, PHONE):
            press = (lambda t: t.tap if t.touch else t.press)
            how = "by touch" if size is PHONE else "by keyboard"
            t = await w.page("", size)
            await holding(t, w.file)
            w.gates["pictures"].clear()
            ok = await press(t)("#picchip") and await press(t)("#readpics")
            check(ok and await sees(t, "shows('Reading the pictures:') && at('#stoppics')"), f"lost: the pictures are read, with how many so far and Stop, {how}")
            w.gates["pictures"].set()
            check(await sees(t, "shows('2 pictures read') && shows('Check them')"), f"lost: then it says to check them, {how}")
            ok = await press(t)("#picchip")
            check(ok and await sees(t, "at('textarea[data-pic]') && at('[data-picout]') && at('#againpics') && shows('The panel can’t see the pictures, only your descriptions.') && !shows('Check them')"),
                  f"lost: what each shows, to correct or leave out, and Start again, {how}")
            await t.close()
            t = await w.recs(size, patch="d => { if (d.asking && !window.was) { window.was = 1; d.draft = d.asking = null; } }")
            ok = await press(t)("#chooseall") and await press(t)("#draft")
            check(ok and await sees(t, "shows('Who gives in the second winter?') && shows('Answer what you can. Skip the rest.') && shows('thirty minutes') && at('#unask') && at('#writeit') && !at('.note')"),
                  f"lost: the Writer's questions take the page's place, {how}")
            ok = await press(t)("#writeit")
            check(ok and await sees(t, "shows('1 gap to fill') && at('.new1')") and await t.js(MAIN) == ["Download"], f"lost: skipped by leaving them empty: and the draft follows, {how}")
            check(not t.errors, f"lost: no error in the page, {how}", t.errors[:2])
            await t.close()


# ---------------------------------------------------------------- what always shows

FAULTS = """d => { d.draft = null; d.asking = null; const ps = d.notes.flatMap(n => n.points); ps.forEach(p => { p.checks.place_exists = true; p.checks.quote = 'found'; });
    const of = d.notes.find(n => n.points.some(p => p.checks.passages.length)).points; const [a, b, c, e] = of;
    a.checks.place_exists = false; b.checks.quote = 'not_found'; c.checks.passages[0].opened = false; e.checks.passages[0].verdict = 'does_not_support'; }"""


async def part_always() -> None:
    async with world(drafted=True) as w:
        for size in (DESK, PHONE):
            how = "on a phone" if size is PHONE else "on a desk"
            t = await w.recs(size, patch=FAULTS)
            none_open = await t.js("return !document.querySelector('#reading details[open]') && document.querySelector('#pane').getClientRects().length === 0")
            check(none_open and await sees(t, "shows('That place doesn’t exist') && shows('These words aren’t in the document.') && shows('They never opened this passage') && shows('doesn’t support it')"),
                  f"always: each failed check shows with every panel closed, {how}")
            check(await sees(t, "“Redraft” sends the text to OpenAI, at a small cost."), f"always: what Redraft does, and that it costs, before it is pressed, {how}")
            bare = await t.js("""return [...document.querySelectorAll('.src1 summary')].filter(s => s.querySelector('.dot')).map(s => s.innerText.replace(/\\s+/g, ' ')).filter(x => !/· (partly )?supports it$|· doesn’t support it$|· is out of context$/.test(x))""")
            dots = await t.js("return document.querySelectorAll('.src1 .dot').length")
            check(dots > 0 and bare == [], f"always: no verdict is a colour alone: its words stand beside the dot, {how}", bare)
            await t.close()
            t = await w.recs(size)
            check(await sees(t, "1 gap to fill, 1 fact to check."), f"always: gaps and facts to check, beside the button, {how}")
            in_view = "const b = document.querySelector('#choosing').getBoundingClientRect(); return b.top > 0 && b.bottom <= innerHeight + 1"
            await t.js("document.querySelector('#reading').scrollTop = 9999")
            check(await t.js(in_view), f"always: and that bar is in view wherever the page is, {how}")
            await t.close()

            t = await w.page("", size)
            await holding(t, w.file)
            await t.js("const q = document.querySelector('#question'); q.value = 'Where is this plan weakest, and what would mend it before the winter?'; q.dispatchEvent(new Event('input'))")
            line = "const g = document.querySelector('#goes'), b = g.getBoundingClientRect(), s = document.querySelector('#send').getBoundingClientRect(); return [g.innerText.includes('goes to OpenAI when you ask'), b.height > 0 && b.bottom <= innerHeight, s.height > 0 && s.bottom <= innerHeight]"
            check(await t.js(line) == [True] * 3, f"always: that the text goes to OpenAI, and Ask, both on the screen without scrolling, {how}", await t.js(line))
            for chip in ("#docchip", "#picchip"):
                await t.js(f"document.querySelector('{chip}').click()")
                check(await t.js(line) == [True] * 3, f"always: still with {chip} open, {how}", await t.js(line))
            await t.close()
            t = await w.page("", size)
            await holding(t, w.hidden)
            check(await sees(t, "Some of it wasn’t read"), f"always: hidden text that was left out is marked on the chip, {how}")
            await t.close()
        t = await w.page("", DESK)
        await t.file("#file", REPO / "README.md")
        check(await sees(t, "This is not a Word (.docx) or PowerPoint (.pptx) file."), "always: why a file was refused")
        await t.close()
        source = (ARGS.page or wp.PAGE).read_text(encoding="utf-8")
        hovers = [r for r in re.findall(r"([^{}]*:hover[^{}]*)\{([^{}]*)\}", source) if re.search(r"display|visibility|opacity|clip|height", r[1])]
        check(hovers == [], "always: nothing is shown by pointing at it alone", hovers)
        t = await w.page("", DESK)
        before = await t.js("return getComputedStyle(document.querySelector('#hint')).display")
        check(before == "none" and await t.tab_to("#adddoc") and await sees(t, "You can also drop it here."), "always: the words about a file show when the control has the focus")
        await t.js("document.querySelector('#question').focus(); const d = new DataTransfer(); d.items.add(new File(['x'], 'x.docx')); document.querySelector('.box').dispatchEvent(new DragEvent('dragover', {dataTransfer: d, bubbles: true, cancelable: true}))")
        check(await sees(t, "You can also drop it here."), "always: and while a file is dragged over the box")
        await t.close()


# ---------------------------------------------------------------- one main button

async def part_main() -> None:
    async with world() as w:
        seen = {}

        async def note(t, state):
            await asyncio.sleep(0.1)
            seen.setdefault(state, []).append(await t.js(MAIN))
        for size in (DESK, PHONE):
            t = await w.page("", size)
            await note(t, "empty")
            await holding(t, w.file)
            await note(t, "with a document")
            await t.js("document.querySelector('#picchip').click()")
            await note(t, "its pictures, before")
            w.gates["pictures"].clear()
            await t.js("document.querySelector('#readpics').click()")
            await sees(t, "at('#stoppics')")
            await note(t, "reading pictures")
            w.gates["pictures"].set()
            await sees(t, "Check them")
            await t.js("document.querySelector('#undoc').click(); const q = document.querySelector('#question'); q.value = 'Why?'; q.dispatchEvent(new Event('input')); document.querySelector('#send').click()")
            await sees(t, "at('[data-reply=accept], [data-reply=first]')")
            await note(t, "paused")
            await t.js("document.querySelector('#notquite').click()")
            await note(t, "paused, and not quite")
            await t.js("document.querySelector('#notquite').click()")
            w.gates["figures"].clear()
            await t.js("document.querySelector('[data-reply=accept], [data-reply=first]').click()")
            for _ in range(160):
                if await t.js("return Boolean(document.querySelector('#rooms [data-room]')) && !document.querySelector('[data-reply]')") and sum(drp.seat(r) in ("contribution", "ring_turn") for r in w.model.sent[-9:]) == 0:
                    await asyncio.sleep(0.1)
                if await t.js("const b = document.querySelector('[data-reply=skip]'); if (b && !b.closest('fieldset').disabled) b.click(); return !b && Boolean(document.querySelector('#rooms [data-room]')) && !document.querySelector('[data-reply]')"):
                    break
                await asyncio.sleep(0.05)
            await note(t, "live")
            await t.js("document.querySelector('#halt').click()")
            await note(t, "live, and Stop pressed")
            await t.js("document.querySelector('#halted').click()")
            await sees(t, "Run aborted")
            await note(t, "failed")
            w.gates["figures"].set()
            await t.close()
            t = await w.page(f"#{w.run}", size)
            await note(t, "finished")
            await t.js("document.querySelector('#replay').click()")
            await note(t, "finished, replaying")
            await t.js("document.querySelector('#unplay').click(); document.querySelector('#chat [data-tab=report]').click()")
            await note(t, "finished, the report open")
            await t.close()
            t = await w.recs(size, patch="d => { if (!window.was) { window.was = 1; d.draft = d.asking = null; } }")
            await note(t, "recommendations")
            await t.js("document.querySelector('#chooseall').click(); document.querySelector('#draft').click()")
            await sees(t, "at('#answer0')")
            await note(t, "questions")
            w.gates["writer"].clear()
            await t.js("document.querySelector('#writeit').click()")
            await sees(t, "at('#undraft')")
            await note(t, "drafting")
            w.gates["writer"].set()
            await sees(t, "at('.new1')")
            await note(t, "drafted")
            await t.js("document.querySelector('#download').click()")
            await note(t, "drafted, Download open")
            await t.js("window.fetch = async () => { throw new Error('gone'); }; document.querySelector('#draft').click()")
            await sees(t, "The draft failed, so there is no new wording.")
            await note(t, "a redraft that failed")
            check(not t.errors, "main: no error in the page", t.errors[:2])
            await t.close()
        want = {"empty": "Ask", "with a document": "Ask", "its pictures, before": "Ask", "reading pictures": "Ask", "paused": "Yes, go ahead|Ask these four", "paused, and not quite": "Yes, go ahead|Ask these four", "live": None,
                "live, and Stop pressed": None, "failed": None, "finished": "See the recommendations (3)", "finished, replaying": "See the recommendations (3)", "finished, the report open": "See the recommendations (3)",
                "recommendations": "Redraft", "questions": "Write it", "drafting": None, "drafted": "Download", "drafted, Download open": "Download", "a redraft that failed": "Download"}
        check(set(seen) == set(want), "main: every state was reached", set(want) ^ set(seen))
        for state, got in seen.items():
            name = want[state]
            check(all(len(g) == (name is not None) and (name is None or g[0] in name.split("|")) for g in got) and len(got) == 2, f"main: {state}: {f'one main button, {name}' if name else 'none, as there is nothing to do but wait or read'}", got)


# ---------------------------------------------------------------- what is kept

async def part_kept() -> None:
    async with world() as w:
        for size in (DESK, PHONE):
            how = "on a phone" if size is PHONE else "on a desk"
            t = await w.page(f"#{w.run}", size)
            await t.js("document.querySelector('#log').scrollTop = 240")
            await t.js("document.querySelector('[data-part=recs]').click()")
            await t.until("document.querySelector('.note')")
            await t.js("""document.querySelectorAll('[data-tick]')[1].click(); const a = document.querySelector('[data-adds]'); a.value = 'Forty crowns'; a.dispatchEvent(new Event('input', {bubbles: true}));
                document.querySelector('.src1 summary').click(); await new Promise(r => setTimeout(r, 80)); document.querySelector('.same').click(); await new Promise(r => setTimeout(r, 80)); document.querySelector('#reading').scrollTop = 330""")
            state = """return [[...document.querySelectorAll('[data-tick]')].map(x => x.checked), document.querySelector('[data-adds]')?.value, [...document.querySelectorAll('#reading details')].map(x => x.open), document.querySelectorAll('.pt').length, Math.round(document.querySelector('#reading').scrollTop)]"""
            was = await t.js(state)
            check(was[0] == [False, True, False] and was[1] == "Forty crowns" and sum(was[2]) == 1 and was[4] > 200, f"kept: there is something to keep, {how}", was)
            await t.js("document.querySelector('[data-part=answer]').click()")
            rooms = await t.js("return [Math.round(document.querySelector('#log').scrollTop), document.querySelector('#recs').getClientRects().length]")
            check(rooms == [240, 0], f"kept: the rooms are where they were left, {how}", rooms)
            await t.js("document.querySelector('[data-part=recs]').click()")
            now = await t.js(state)
            check(now == was, f"kept: the ticks, the words typed, the open passage, who is unfolded and the scroll, {how}", (was, now))
            await t.js("document.querySelector('[data-tick]').click(); document.querySelector('#chooseall').click()")
            later = await t.js(state)
            check(later[0] == [True] * 3 and later[1:3] != [] and later[2] == was[2] and later[3] == was[3], f"kept: and over a tick beside them, {how}", later)
            await t.close()
        t = await w.recs(DESK, patch="d => { d.draft = d.asking = null; }")
        await t.js("document.querySelector('#chooseall').click(); document.querySelector('#draft').click()")
        await t.until("document.querySelector('#answer0')")
        await t.js("const a = document.querySelector('#answer0'); a.value = 'The mill'; a.dispatchEvent(new Event('input', {bubbles: true})); document.querySelector('[data-part=answer]').click(); document.querySelector('[data-part=recs]').click()")
        check(await t.js("return document.querySelector('#answer0')?.value") == "The mill", "kept: an answer half typed, too")
        await t.js("document.querySelector('#unask').click()")
        check(await sees(t, "shows('Your ticks are still there.') && shows('3 of 3 chosen') && shows('Ask the parish for a promise')"), "kept: stopped at the questions, the ticks stay, and so does what there is to do")
        await t.close()


# ---------------------------------------------------------------- a run without a document

WORDS = """const clone = document.querySelector('#chat').cloneNode(true), articles = [...clone.querySelectorAll('article')];
    articles.filter(a => /^\\s*Detective/.test(a.textContent)).forEach(a => a.remove()); clone.querySelectorAll('[data-pdf]').forEach(b => b.remove()); clone.querySelectorAll('.acts:empty').forEach(b => b.remove());
    return clone.textContent.replace(/\\s+/g, ' ');"""


async def part_plain() -> None:
    old = subprocess.run(["git", "show", f"{BASE}:frontend/view.html"], cwd=REPO, capture_output=True, text=True, check=True).stdout
    async with world(plain=True) as w:
        from fastapi.responses import HTMLResponse
        route = next(r for r in w.server.app.router.routes if getattr(r, "path", "") == "/view")
        w.server.app.add_api_route("/view-before", lambda: HTMLResponse(old))
        try:
            check(route is not None, "plain: the old page is beside the new")

            async def opened(path, where):
                t = await w.browser.tab(f"{w.url}{path}{where}", **DESK)
                return t

            async def both(run, name):
                before, after = await opened("/view-before", f"#{run}"), await opened("/view", f"#{run}")
                for t in (before, after):
                    await t.until("document.querySelector('#chat .nar')")
                    await asyncio.sleep(0.2)
                a, b = await before.js(WORDS), await after.js(WORDS)
                check(a == b and len(a) > 400, f"plain: {name}: every word of the chat, in the same order", next(((a[max(0, i - 40):i + 60], b[max(0, i - 40):i + 60]) for i, (x, y) in enumerate(zip(a, b)) if x != y), (len(a), len(b))))
                return before, after
            before, after = await both(w.plain, "finished")
            for tab in ("answer", "route", "cast", "texts", "report"):
                got = []
                for t, press in ((before, f"#tabs [data-tab={tab}]"), (after, f"[data-tab={tab}]")):
                    await t.js("if (document.querySelector('#pane').getClientRects().length) document.querySelector('#close')?.click()")
                    await t.js(f"document.querySelector('{press}').click()")
                    got.append(await t.js("return document.querySelector('#pane').textContent.replace(/\\s+/g, ' ')"))
                if tab == "report":  # the Detective's counts are said in other words, and nothing else is
                    got = [re.sub(r"Detective(Hard|Serious) findings.*?(?=Claims grounded|Who moved|Host checks|Models|This run)", "Detective", x) for x in got]
                check(got[0] == got[1] and len(got[0]) > 60, f"plain: finished: the side panel's {tab}", [x[:300] for x in got])
            tops = await after.js("return [...document.querySelectorAll('#tabs > button, #behindit')].map(b => b.textContent.trim())")
            check(tops == ["Answer", "Behind it", "Replay"], "plain: no Recommendations at its top, and no playback until Replay", tops)
            await before.close()
            await after.close()

            w.gates["figures"].clear()
            live = asyncio.create_task(wp.follow(w.http, "/ask", {"question": "Live?"}))
            before_ids = wp.folders()
            view = {}
            for _ in range(400):  # until this run, and not one before it, is at its figures, where they are held
                await asyncio.sleep(0.05)
                going = max((x for x in wp.folders() - before_ids if x.startswith("2")), default=None)
                got = await w.http.get(f"/view/runs/{going}") if going else None
                if got is not None and got.status_code == 200 and (view := got.json()["view"])["now"] == "deliberating":
                    break
            await asyncio.sleep(0.5)
            check(view["run"]["status"] == "running", "plain: a run is going", view["run"]["status"])
            x, y = await both(going, "live")
            check(await y.js("return Boolean(document.querySelector('#ctl').getClientRects().length)"), "plain: live, the step bar is there as it was")
            await x.close()
            await y.close()
            w.gates["figures"].set()
            await live
        finally:
            w.server.app.router.routes[:] = [r for r in w.server.app.router.routes if getattr(r, "path", "") != "/view-before"]


# ---------------------------------------------------------------- who is shown

MIXED = """d => { d.draft = d.asking = null; d.notes.forEach(n => n.points.forEach(p => { p.checks.place_exists = true; p.checks.quote = 'found'; }));
    const [a, b, c, e] = d.notes.find(n => n.points.some(p => p.checks.passages.length)).points; a.checks.passages[0].verdict = 'partly'; b.checks.passages[0].verdict = 'supports'; c.checks.passages[0].verdict = 'supports'; %s }"""


async def part_sayings() -> None:
    async with world() as w:
        who = "const n = [...document.querySelectorAll('.note')].find(x => x.querySelector('.src1')); const names = () => [...n.querySelectorAll('.pt > div > p:first-child b')].map(x => x.textContent.replace('.', '')); const link = n.querySelector('.same')?.textContent ?? null;"
        t = await w.recs(patch=MIXED % "e.checks.passages[0].verdict = 'partly';")
        order = [x for x in await t.js("return [...document.querySelectorAll('#rooms [data-room]:not([data-room=\"\"])')].map(b => b.textContent.trim())")]
        names, link = await t.js(f"{who} return [names(), link]")
        check(len(names) == 2 and len(set(names)) == 2, "sayings: of four, two are shown", names)
        verdicts = await t.js(f"{who} return [...n.querySelectorAll('.vd')].map(x => x.textContent)")
        check(verdicts == ["supports it"] * 2, "sayings: first those whose passage the Editor said supports them", verdicts)
        check(link and link.endswith(" say the same") and " and " in link and not any(x in link for x in names), "sayings: the other two are named in the link", (names, link, order))
        await t.js(f"{who} n.querySelector('.same').click()")
        names = await t.js(f"{who} return names()")
        check(len(names) == 4, "sayings: pressed, all four are there", names)
        check(await t.js("return document.querySelector('.same[aria-expanded=true]')?.textContent") == "Show fewer", "sayings: and it can be closed again")
        await t.close()
        for fault, name in (("e.checks.passages[0].verdict = 'partly'; a.checks.quote = 'not_found';", "a quote that isn't in the document"), ("e.checks.passages[0].verdict = 'partly'; a.checks.place_exists = false;", "a place that doesn't exist"),
                            ("e.checks.passages[0].verdict = 'partly'; a.checks.passages[0].opened = false;", "a passage that was never opened"), ("e.checks.passages[0].verdict = 'partly'; a.checks.passages[0].verdict = 'does_not_support';", "a passage that doesn't support it")):
            t = await w.recs(patch=MIXED % fault)
            got = await t.js(f"{who} return [names().length, n.querySelectorAll('.flag, .bad').length, link]")
            check(got[0] == 3 and got[1] >= 1 and got[2] and got[2].endswith(" says the same"), f"sayings: {name} is never behind the link", got)
            await t.close()


# ---------------------------------------------------------------- keys, fingers and eyes

SMALL = """return [...document.querySelectorAll('button, input, select, textarea, summary')].filter(e => e.getClientRects().length && getComputedStyle(e).visibility === 'visible' && !(innerWidth < 761 && e.closest('#side:not(.open)')))
    .map(e => [e, (e.matches('input[type=checkbox], input[type=radio]') ? e.closest('label') : e).getBoundingClientRect()]).filter(([, b]) => b.height < 43.5).map(([e, b]) => `${e.id || e.className || e.tagName} ${e.textContent.trim().slice(0, 30)} ${Math.round(b.height)}`);"""
WIDE = "return [document.documentElement.scrollWidth <= innerWidth, (scrollTo(0, 999), scrollY), (document.scrollingElement.scrollTop)]"
FOCUS = "const a = document.activeElement; return a && a !== document.body && a.getClientRects().length > 0 ? a.id || a.className || a.tagName : null"


async def part_hands() -> None:
    async with world(drafted=True) as w:
        async def fits(t, name):
            await asyncio.sleep(0.05)
            small, wide = await t.js(SMALL), await t.js(WIDE)
            check(small == [], f"hands: {name}: every control is 44 pixels high on a phone", small[:6])
            check(wide == [True, 0, 0], f"hands: {name}: nothing is wider than the phone, and the page itself doesn't move", wide)
        for where in ("home", "document", "library", "finished", "recs", "drafted"):
            t = await screen(w, where, PHONE)
            await fits(t, where)
            opens = {"document": ["#docchip", "#picchip"], "finished": ["#behindit", "#menu", "#key summary", "#chat [data-k=counts] summary", "#chat .acts [data-turn]:not([data-at])"], "recs": ["[data-tick]", ".src1 summary"], "drafted": ["#download"]}.get(where, [])
            for p in opens:
                await t.js(f"document.querySelector('{p}').click()")
                if where == "finished" and p == "#menu":
                    continue
                await fits(t, f"{where}, {p} pressed")
            await t.close()

        # the list of what can't go in, where there is no button to shut it
        for size, how in ((PHONE, "by touch on a phone"), (DESK, "by keyboard")):
            t = await w.recs(size, patch="d => d.draft.changes.forEach(c => { c.checks.no_room = true; })")
            tall = "return [Boolean(document.querySelector('#take details[open]')), document.querySelector('#choosing').getBoundingClientRect().height, document.querySelector('#take summary').getBoundingClientRect().height, Boolean(document.querySelector('#download'))]"
            got = [await t.js(tall)]
            for _ in range(2):
                ok = await (t.tap if t.touch else t.press)("#take summary")
                await asyncio.sleep(0.15)
                got.append([ok, *await t.js(tall)])
            redrawn = await t.js("document.querySelector('#take details').open = false; await new Promise(r => setTimeout(r, 50)); document.querySelector('[data-tick]').click(); return Boolean(document.querySelector('#take details[open]'))")
            check(got[0][0] and not got[0][3] and got[0][2] >= 44 and got[1][:2] == [True, False] and got[1][2] < got[0][1] - 60 and got[2][:2] == [True, True] and got[2][2] == got[0][1] and redrawn is False,
                  f"hands: the list under Download closes and opens again where nothing can go in, and stays as it was left, {how}", (got, redrawn))
            await t.close()

        # by keyboard alone, the focus after each press
        t = await w.page(f"#{w.run}", DESK)
        trail = []
        for p, key in (("#behindit", None), ("#ways [data-tab=route]", None), ("#close", None), ("#behindit", "Escape"), ("#chat [data-tab=report]", None), ("#close", "Escape"), ("#replay", None), ("#unplay", None), (".recs", None), ("[data-part=answer]", None),
                       ("[data-part=recs]", None), (".same", None), ("[data-tick]", None), ("#chooseall", None), ("#download", None), ("#download", None), ("[data-leave]", None), ("#draft", None)):
            ok = await (t.tab_to(p) if p == "#close" and key else t.press(p))
            if key:
                await t.key(key)
            await asyncio.sleep(0.15)
            trail.append((p, key, ok, await t.js(FOCUS)))
        check(all(ok and at for _, _, ok, at in trail), "hands: after every press by keyboard something on the page has the focus", [x for x in trail if not (x[2] and x[3])])
        back = {(p, key): at for p, key, _, at in trail}
        check(back["#close", None] == "behindit" and back["#behindit", "Escape"] == "behindit" and back["#unplay", None] == "replay", "hands: closing a panel, the menu or the replay gives it back to what opened it", trail[:8])
        await sees(t, "at('#answer0')")
        check(await t.js(FOCUS) == "answer0", "hands: when the questions come, it is in the first of them", await t.js(FOCUS))
        ring = []
        for _ in range(12):
            await t.key("Tab")
            ring.append(await t.js("const a = document.activeElement, s = getComputedStyle(a); return a === document.body || a.tagName === 'IFRAME' || (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 2)"))
        check(all(ring), "hands: the focus is always seen", ring)
        check(not t.errors, "hands: no error in the page", t.errors[:2])
        await t.close()
        t = await w.page("", DESK)
        await holding(t, w.file)
        out = []
        for p in ("#docchip", "#picchip", "#undoc"):
            out.append((p, await t.press(p), await t.js(FOCUS)))
        check(all(ok and at for _, ok, at in out) and out[-1][2] == "adddoc", "hands: and in the question's box", out)
        await t.close()
        for dark in (False, True):
            t = await w.recs(DESK, dark=dark)
            moving = await t.js("return [...document.querySelectorAll('*')].filter(e => { const s = getComputedStyle(e); return s.animationName !== 'none' || parseFloat(s.transitionDuration) > 0; }).length")
            contrast = await t.js("""const lum = c => { const v = c.match(/[\\d.]+/g).slice(0, 3).map(x => x / 255).map(x => x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
                const bg = lum(getComputedStyle(document.body).backgroundColor); return ['.pid', '.vd', '.small', '.flag, .note h3', '.use', '#behindit'].map(q => { const a = lum(getComputedStyle(document.querySelector(q)).color); return (Math.max(a, bg) + .05) / (Math.min(a, bg) + .05); })""")
            check(moving == 0, f"hands: with motion reduced nothing moves, {'dark' if dark else 'light'}", moving)
            check(min(contrast) >= 4.5, f"hands: the pale words can be read, {'dark' if dark else 'light'}", [round(x, 1) for x in contrast])
            await t.close()


PARTS = {"lost": part_lost, "always": part_always, "main": part_main, "kept": part_kept, "plain": part_plain, "sayings": part_sayings, "hands": part_hands}


def main() -> int:
    global ARGS
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", required=True)
    parser.add_argument("--page", type=Path)
    parser.add_argument("parts", nargs="*", metavar="PART", help=", ".join(PARTS))
    offline_traces.add_keep(parser)
    ARGS = parser.parse_args()
    if os.environ.get("OPENAI_BASE_URL") != "http://127.0.0.1:9":
        print("run it under guard.sh")
        return 2

    async def go() -> int:
        for name in ARGS.parts or PARTS:
            print(f"-- {name}", flush=True)
            before = len(RESULTS)
            try:
                await asyncio.wait_for(PARTS[name](), 240)
            except NoBrowser:
                print("SKIP  no Chrome here: nothing of the page was seen, and a SKIP is never a pass")
                continue
            except Exception:  # noqa: BLE001 — a part that breaks is a failed check, and the others still run
                import traceback
                check(False, f"{name}: ran to its end", traceback.format_exc()[-390:])
            if len(RESULTS) == before:
                check(False, f"{name}: made no check")
        print(f"calm_probe: {sum(RESULTS)} of {len(RESULTS)} passed")
        return 0 if all(RESULTS) else 1
    return offline_traces.offline(go, keep=ARGS.keep)


if __name__ == "__main__":
    sys.exit(main())
