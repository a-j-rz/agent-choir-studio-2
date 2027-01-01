"""A headless Chrome for the probes that must see the page as a person does: what shows, what has the focus, what a key or
a finger does. It speaks Chrome's own protocol over a local socket, and nothing else: no driver, no package of its own.

    async with chrome() as browser:          # raises NoBrowser where there is none
        tab = await browser.tab(url, 390, 844, touch=True)
        await tab.js("return document.title")
"""

import asyncio
import base64
import contextlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

PLACES = ("google-chrome", "chromium", "chromium-browser", "chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
KEYS = {"Tab": ("Tab", 9, ""), "Enter": ("Enter", 13, "\r"), " ": ("Space", 32, " "), "Escape": ("Escape", 27, "")}


class NoBrowser(Exception):
    pass


class Browser:
    def __init__(self, socket):
        self.socket, self.waits, self.n, self.tabs = socket, {}, 0, {}

    async def listen(self):
        async for raw in self.socket:
            m = json.loads(raw)
            if "id" in m:
                self.waits.pop(m["id"]).set_result(m)
            elif m.get("sessionId") in self.tabs:
                self.tabs[m["sessionId"]].heard(m["method"], m["params"])

    async def send(self, method, session=None, **params):
        self.n += 1
        wait = self.waits[self.n] = asyncio.get_running_loop().create_future()
        await self.socket.send(json.dumps({"id": self.n, "method": method, "params": params, **({"sessionId": session} if session else {})}))
        got = await asyncio.wait_for(wait, 60)
        if "error" in got:
            raise RuntimeError(f"{method}: {got['error']}")
        return got["result"]

    async def tab(self, url, width=1440, height=900, touch=False, dark=False, still=True, downloads=None):
        """A page of its own, with nothing kept from another."""
        context = (await self.send("Target.createBrowserContext"))["browserContextId"]
        target = (await self.send("Target.createTarget", url="about:blank", browserContextId=context))["targetId"]
        session = (await self.send("Target.attachToTarget", targetId=target, flatten=True))["sessionId"]
        t = self.tabs[session] = Tab(self, session, context, touch)
        for domain in ("Page", "Runtime", "DOM", "Log"):
            await t.send(f"{domain}.enable")
        await t.send("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=1, mobile=touch)
        await t.send("Emulation.setTouchEmulationEnabled", enabled=touch)
        await t.send("Emulation.setFocusEmulationEnabled", enabled=True)
        await t.send("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": "dark" if dark else "light"},
                                                             {"name": "prefers-reduced-motion", "value": "reduce" if still else "no-preference"}])
        if downloads:
            await self.send("Browser.setDownloadBehavior", behavior="allow", browserContextId=context, downloadPath=str(downloads))
        await t.send("Page.navigate", url=url)
        await t.until("document.readyState === 'complete'")
        return t


class Tab:
    def __init__(self, browser, session, context, touch):
        self.browser, self.session, self.context, self.touch, self.errors = browser, session, context, touch, []

    def heard(self, method, params):
        if method == "Runtime.exceptionThrown":
            d = params["exceptionDetails"]
            self.errors.append((d.get("exception") or {}).get("description") or d["text"])

    async def send(self, method, **params):
        return await self.browser.send(method, self.session, **params)

    async def js(self, body):
        """What an async function with this body returns in the page."""
        got = await self.send("Runtime.evaluate", expression=f"(async () => {{ {body} }})()", awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in got:
            raise RuntimeError(got["exceptionDetails"]["exception"].get("description", "")[:500] + f" in {body[:200]}")
        return got["result"].get("value")

    async def until(self, expression, seconds=8):
        for _ in range(int(seconds / 0.05)):
            if await self.js(f"return Boolean({expression})"):
                return
            await asyncio.sleep(0.05)
        raise TimeoutError(f"never true: {expression}")

    async def key(self, name, shift=False):
        code, number, text = KEYS[name]
        base = {"key": name, "code": code, "windowsVirtualKeyCode": number, "modifiers": 8 if shift else 0}
        await self.send("Input.dispatchKeyEvent", type="keyDown" if text else "rawKeyDown", **base, **({"text": text} if text else {}))
        await self.send("Input.dispatchKeyEvent", type="keyUp", **base)

    async def type(self, text):
        await self.send("Input.insertText", text=text)

    async def spot(self, selector):
        """The middle of an element once it is scrolled to; None when it isn't there or something lies over it."""
        return await self.js(f"""const el = document.querySelector({json.dumps(selector)}); if (!el || !el.getClientRects().length) return null;
            el.scrollIntoView({{block: 'center'}}); await new Promise(r => requestAnimationFrame(r)); const b = el.getBoundingClientRect(), x = b.left + b.width / 2, y = b.top + b.height / 2, top = document.elementFromPoint(x, y);
            return top && (el.contains(top) || top.contains(el) || top.closest('label')?.contains(el)) ? [x, y] : null;""")

    async def tap(self, selector):
        at = await self.spot(selector)
        if at is None:
            return False
        await self.send("Input.dispatchTouchEvent", type="touchStart", touchPoints=[{"x": at[0], "y": at[1]}])
        await self.send("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])
        await asyncio.sleep(0.06)
        return True

    async def click(self, selector):
        at = await self.spot(selector)
        if at is None:
            return False
        for kind in ("mousePressed", "mouseReleased"):
            await self.send("Input.dispatchMouseEvent", type=kind, x=at[0], y=at[1], button="left", clickCount=1)
        await asyncio.sleep(0.03)
        return True

    async def tab_to(self, selector, most=260):
        """Tab from where the focus is until this has it. False when it never does."""
        for _ in range(most):
            if await self.js(f"return document.activeElement?.matches({json.dumps(selector)}) ?? false"):
                return True
            await self.key("Tab")
        return False

    async def press(self, selector):
        """By keyboard alone: to it with Tab, and then the key that presses it."""
        if not await self.tab_to(selector):
            return False
        await self.key(" " if await self.js("return document.activeElement.matches('input[type=checkbox]')") else "Enter")
        await asyncio.sleep(0.06)
        return True

    async def file(self, selector, path):
        root = (await self.send("DOM.getDocument"))["root"]["nodeId"]
        node = (await self.send("DOM.querySelector", nodeId=root, selector=selector))["nodeId"]
        await self.send("DOM.setFileInputFiles", files=[str(path)], nodeId=node)

    async def shot(self, path):
        await self.js("await document.fonts.ready; await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        Path(path).write_bytes(base64.b64decode((await self.send("Page.captureScreenshot", format="png"))["data"]))

    async def close(self):
        with contextlib.suppress(Exception):
            await self.browser.send("Target.disposeBrowserContext", browserContextId=self.context)


@contextlib.asynccontextmanager
async def chrome():
    import websockets
    path = next((p for p in map(shutil.which, PLACES) if p), None)
    if path is None:
        raise NoBrowser("no Chrome here")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        process = subprocess.Popen([path, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={home}", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
                                    "--disable-background-networking", "--disable-component-update", "--disable-sync", "--hide-scrollbars", "--mute-audio", "--use-mock-keychain",
                                    "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            at = Path(home) / "DevToolsActivePort"
            for _ in range(400):
                if at.is_file() and at.read_text().count("\n"):
                    break
                await asyncio.sleep(0.05)
            port, where = at.read_text().split("\n")[:2]
            async with websockets.connect(f"ws://127.0.0.1:{port}{where}", max_size=None, proxy=None) as socket:
                browser = Browser(socket)
                listening = asyncio.create_task(browser.listen())
                try:
                    yield browser
                finally:
                    listening.cancel()
        finally:
            process.terminate()
            process.wait(15)
