#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright>=1.50"]
# ///
"""Reel Watcher: plays the reels a friend sent you on Instagram, Enter replies to that reel and plays the next.

./watch.py             normal
./watch.py --dry-run   does everything except pressing send
"""
import asyncio, json, os, random, shutil, sys, time
from pathlib import Path
from playwright.async_api import async_playwright, Error

HERE = Path(__file__).resolve().parent
DATA = Path.home() / ".local/share/reel-watcher"  # login + progress. Never share this folder
IG = "https://www.instagram.com"
PLAYER = "https://reel-watcher.invalid/"


class Watcher:
    def __init__(self, ctx, data=DATA, dry=False):
        self.ctx, self.dry = ctx, dry
        self.player = self.ig = None
        self.file = data / "state.json"
        self.state = {"speed": 1, "days": 3, "done": {}, "drafts": {}, "left": {}}  # drafts = answers not confirmed sent yet, left = open reels per chat
        if self.file.exists():
            self.state |= json.loads(self.file.read_text(encoding="utf-8"))
        self.given = set()        # reels already handed to the player this run
        self.outbox = asyncio.Queue()
        self.inflight = set()
        self.bulk = None          # one answer for all reels: {"ids": still to do, "sent": n, "total": n}
        self.pause = (0.2, 0.5)   # seconds between those
        self.long = 150           # from this many loaded messages on, "answer all" works in a freshly loaded chat
        self.short = False        # the chat page is such a fresh one, its history is not loaded
        self.visit = 0            # goes up whenever a chat is opened or left
        self.lock = asyncio.Lock()  # one thing at a time touches the chat page
        self.key = self.since = None
        self.feeding = self.sending = None

    def save(self):
        if self.dry:
            return  # a dry run must not mark reels as answered
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state))
        tmp.replace(self.file)

    async def rw(self, call, arg=None):
        """Run one ig.js function in the chat page (re-inserted if the page reloaded)."""
        if not await self.ig.evaluate("!!window.__rw"):
            await self.ig.evaluate((HERE / "ig.js").read_text(encoding="utf-8"))
        return await self.ig.evaluate(f"a => window.__rw.{call}", arg)

    async def tell(self, call, *args):
        try:
            await self.player.evaluate(f"a => window.{call}(...a)", list(args))
        except Error:
            pass  # player window closed

    async def wait_login(self):
        await self.ig.goto(f"{IG}/direct/inbox/?hl=en", wait_until="domcontentloaded")
        while True:
            try:
                if "/direct/" in self.ig.url and await self.rw("ready()"):
                    break
            except Error:
                if self.ig.is_closed():
                    raise
            # after logging in Instagram lands on the home page, not the inbox
            if self.ig.url.rstrip("/") == IG and await self.logged_in():
                await self.ig.goto(f"{IG}/direct/inbox/?hl=en", wait_until="domcontentloaded")
            await asyncio.sleep(1)

    async def logged_in(self):
        return any(c["name"] == "sessionid" for c in await self.ctx.cookies(IG))

    async def open(self):
        """Two windows: Instagram, and the fullscreen player on top of it."""
        async def serve(route):
            await route.fulfill(body=(HERE / "player.html").read_text(encoding="utf-8"), content_type="text/html; charset=utf-8")
        await self.ctx.route(PLAYER + "**", serve)
        self.ig = self.ctx.pages[0] if self.ctx.pages else await self.ctx.new_page()
        await self.wait_login()
        cdp = await self.ctx.new_cdp_session(self.ig)
        async with self.ctx.expect_page() as info:
            await cdp.send("Target.createTarget", {"url": "about:blank", "newWindow": True})
        self.player = p = await info.value
        for name, fn in {"pyMedia": self.media, "pyAnswer": self.answer, "pySet": self.set, "pyStart": self.start,
                         "pyStop": self.stop, "pyFriends": self.friends, "pyAll": self.answer_all, "pyStopAll": self.stop_all}.items():
            await p.expose_function(name, fn)
        await p.goto(PLAYER)
        cdp = await self.ctx.new_cdp_session(p)
        try:
            win = await cdp.send("Browser.getWindowForTarget")
            await cdp.send("Browser.setWindowBounds", {"windowId": win["windowId"], "bounds": {"windowState": "fullscreen"}})
        except Error:
            pass  # F11 does the same
        await self.tell("rwFriends", await self.friends(), {k: self.state[k] for k in ("speed", "days")})

    # called by the player
    async def media(self, code):
        return await self.rw("media(a)", code)

    async def set(self, key, value):
        if key in ("speed", "days"):
            self.state[key] = value
            self.save()

    async def start(self, key, days):
        await self.set("days", days)
        await self.stop()
        visit = self.visit
        if self.sending:
            await self.outbox.join()  # finish the last friend's answers before leaving that chat
        if visit != self.visit:
            return  # went back or picked someone else while waiting
        self.key, self.since = str(key), (time.time() - days * 86400) * 1000
        self.given = set()
        self.feeding = asyncio.create_task(self.guard(self.feed()))
        if not self.sending:
            self.sending = asyncio.create_task(self.guard(self.sender()))

    async def stop(self):
        self.visit += 1
        if self.feeding:
            self.feeding.cancel()
            self.feeding = None

    async def friends(self):
        """None while the chat page is busy loading."""
        since = (time.time() - self.state["days"] * 86400) * 1000
        try:
            people = await self.rw("friends(a)", since)
        except Error:
            return None
        for f in people:
            # what was left the last time the whole chat was read, plus anything newer the inbox shows
            left = self.state["left"].get(f["key"])
            ids = {i for i, t in [*(left or {}).items(), *f.pop("open")] if t >= since}
            f["waiting"] = len(ids - self.state["done"].keys() - self.inflight)
            f["known"] = left is not None
        return sorted(people, key=lambda f: (not f["waiting"], f["known"] and not f["waiting"], -f["at"]))

    async def answer(self, item, text):
        if text:
            self.state["drafts"][item["id"]] = text  # survives closing the window too early
            self.inflight.add(item["id"])
            self.save()
            await self.outbox.put((item, text, False))
        else:
            self.finish(item, "skipped")

    async def answer_all(self, items, text):
        """The same answer as a reply to each of these reels. Not kept as drafts: what is not sent is simply still open."""
        items = [i for i in items if i["id"] not in self.state["done"] and i["id"] not in self.inflight]
        if not items or not text:
            return
        ids = {i["id"] for i in items}
        self.inflight |= ids
        self.bulk = {"ids": ids, "sent": 0, "total": len(ids), "why": "", "packs": None, "n": 0}
        for i in items:
            self.outbox.put_nowait((i, text, True))
        await self.tell_bulk()

    async def tell_bulk(self):
        await self.tell("rwBulk", self.bulk["sent"], self.bulk["total"], bool(self.bulk["ids"]), self.bulk["why"])

    def drop_bulk(self):
        """Forget the "answer all" replies that are not being sent yet."""
        jobs = []
        while not self.outbox.empty():
            jobs.append(self.outbox.get_nowait())
        for job in jobs:
            if job[2]:
                self.inflight.discard(job[0]["id"])
                self.bulk["ids"].discard(job[0]["id"])
            else:
                self.outbox.put_nowait(job)
        for _ in jobs:  # after putting back, so nobody waiting for an empty outbox wakes up too early
            self.outbox.task_done()

    async def stop_all(self):
        if self.bulk:
            self.drop_bulk()
            await self.tell_bulk()

    def finish(self, item, how):
        self.state["done"][item["id"]] = how
        self.state["drafts"].pop(item["id"], None)
        self.save()

    async def guard(self, job):
        try:
            await job
        except Exception as e:
            if self.player and not self.player.is_closed():
                print(e, file=sys.stderr)
                await self.tell("rwFatal", "Something in Instagram's page changed or closed.\nClose this window and start again.")

    async def open_chat(self):
        """Be in the right chat with its history loaded, also after someone clicked around in that window."""
        if await self.on_chat() and not self.short:
            return
        await self.load_chat()
        self.complete = await self.rw("loadBack(a)", self.since)
        self.short = False

    async def load_chat(self):
        await self.ig.goto(f"{IG}/direct/t/{self.key}/", wait_until="domcontentloaded")
        for _ in range(40):
            try:
                if await self.on_chat():
                    break
            except Error:
                pass  # Instagram sometimes reloads itself once here
            await asyncio.sleep(0.5)
        else:
            raise Error("chat did not load")

    async def quick(self, mid):
        """For "answer all" in a long chat: get a short chat page ready. Returns what is needed to answer `mid` there, None = the normal way."""
        b = self.bulk
        if b["packs"] is None:
            b["packs"] = {}
            await self.open_chat()
            if len(await self.rw("messages()")) >= self.long:
                for one in await self.rw("unknownKinds(a)", list(b["ids"])):
                    await self.click_reply(one)
                    await self.rw("cancel()")
                b["packs"] = await self.rw("pack(a)", list(b["ids"])) or {}
        if mid not in b["packs"]:
            return None
        if b["n"] % 40 == 0 or not self.short or not await self.on_chat():  # the answers make it longer again
            self.short = True
            await self.load_chat()
            for m in reversed((await self.rw("messages()"))[-6:]):  # one normal click shows where the open reply is kept
                if not await self.click_reply(m["id"]):
                    break
            await self.rw("cancel()")
        b["n"] += 1
        return b["packs"][mid]

    async def on_chat(self):
        return await self.rw("threadKey()") == self.key and await self.rw("ready() && !!window.__rw.messages()?.length")

    async def progress(self):
        while True:
            await asyncio.sleep(1)
            try:
                await self.tell("rwLoading", await self.rw("oldest()"))
            except Error:
                pass

    async def feed(self):
        self.complete = True
        while True:
            async with self.lock:
                if self.short or not await self.on_chat():
                    ticker = asyncio.create_task(self.progress())
                    try:
                        await self.open_chat()
                    finally:
                        ticker.cancel()
                items = await self.rw("unanswered(a)", self.since) or []
                oldest = await self.rw("oldest()")
                gone = (set(await self.rw("answered()")) & self.given) - self.state["done"].keys() - self.inflight
            if gone:  # answered on the phone meanwhile
                self.given -= gone
                await self.tell("rwGone", list(gone))
            if self.complete:
                left = {i["id"]: i["t"] for i in items if i["id"] not in self.state["done"]}
                if left != self.state["left"].get(self.key):
                    self.state["left"][self.key] = left
                    self.save()
            new = [i for i in items if i["id"] not in self.given and i["id"] not in self.state["done"]]
            self.given |= {i["id"] for i in new}
            for i in new:
                i["draft"] = self.state["drafts"].get(i["id"], "")
            await self.tell("rwAdd", new, self.complete, oldest)
            await asyncio.sleep(5)

    async def sender(self):
        while True:
            item, text, bulk = await self.outbox.get()
            async with self.lock:
                for attempt in range(2):  # a reason other than "unsure" means nothing was sent, so trying again is safe
                    pack = None
                    try:
                        pack = await self.quick(item["id"]) if bulk else None
                        if not pack:
                            await self.open_chat()
                        why = await self.reply(item["id"], text, pack)
                    except Error as e:
                        why = str(e).splitlines()[0][:120]
                    if why in (None, "unsure"):
                        break
                    if bulk:
                        self.bulk["packs"] = {}  # the quick way does not work, take the normal one from here on
            if why is None:
                self.finish(item, "sent")
            elif why == "unsure":  # never retry by itself: they would get it twice
                self.finish(item, "unsure")
                await self.tell("rwNote", f'Could not confirm "{text[:40]}" arrived. Check the chat.', True)
                if bulk:
                    self.drop_bulk()  # maybe Instagram is blocking: do not keep firing
            elif not bulk:
                await self.tell("rwFailed", item, text, why)
            self.inflight.discard(item["id"])
            if bulk:
                self.bulk["ids"].discard(item["id"])
                self.bulk["sent"] += why is None
                self.bulk["why"] = why or self.bulk["why"]
                await self.tell_bulk()
            self.outbox.task_done()
            await asyncio.sleep(random.uniform(*(self.pause if bulk else (0.8, 2))))

    async def opened(self, mid):
        for _ in range(50):
            if await self.rw("replyingTo()") == mid:
                return True
            await asyncio.sleep(0.06)
        await self.rw("cancel()")
        return False

    async def click_reply(self, mid):
        """Open the reply box like a person: scroll there, hover, click. Needed for the first one, slow in long chats."""
        ig, button = self.ig, None
        for i in range(10):
            spot = await self.rw("show(a)", mid)
            if not spot:
                return "could not find that reel in the chat"
            # hovering makes the Reply button appear; off and on again, the chat may have moved under a still mouse
            await ig.mouse.move(spot["x"], 30)
            await ig.mouse.move(spot["x"] + i % 3, spot["y"])
            for _ in range(5):
                await asyncio.sleep(0.06)
                button = await self.rw("replyButton(a)", mid)
                if button:
                    break
            if button:
                break
        if not button:
            return "Instagram's Reply button did not show up"
        await self.rw("pressReply(a)", mid)
        if not await self.opened(mid):
            return "the reply box did not open on the right reel"
        await self.rw("learnReply()")

    async def reply(self, mid, text, pack=None):
        """Reply to exactly message `mid`. None = sent, 'unsure' = pressed send but not confirmed, else the reason."""
        ig = self.ig
        if await self.rw("composerText()"):
            return "there is already text in the Instagram message box"
        if await self.rw("replyingTo()"):
            await self.rw("cancel()")
        if not (await self.rw("openReply(a)", {"id": mid, "pack": pack}) and await self.opened(mid)):
            why = await self.click_reply(mid)
            if why:
                return why
        await self.rw("focusComposer()")
        await ig.keyboard.insert_text(text)
        for _ in range(10):
            await asyncio.sleep(0.06)
            ok = (await self.rw("composerText()") or "").split() == text.split() and await self.rw("replyingTo()") == mid
            if ok:
                break
        if not ok or self.dry:
            await self.rw("focusComposer()")
            await ig.keyboard.press("ControlOrMeta+A")
            await ig.keyboard.press("Backspace")
            await self.rw("cancel()")
            if not ok:
                return "the text did not go in right"
            print(f"dry run, not sent: {text!r}", flush=True)
            return None
        before = await self.rw("replyIds(a)", mid)
        try:
            await ig.keyboard.press("Enter")
            for _ in range(150):
                got = await self.rw("sent(a.id, a.text, a.before)", {"id": mid, "text": text, "before": before})
                if got == "sent":
                    return None
                if got == "failed":
                    return "unsure"
                await asyncio.sleep(0.1)
        except Error:
            pass
        return "unsure"

    async def run(self):
        await self.open()
        await self.player.wait_for_event("close", timeout=0)
        self.drop_bulk()  # closing the window stops "answer all"
        if self.inflight and not self.ig.is_closed():
            try:  # finish the last answers out of sight; what does not make it comes back next time, text included
                cdp = await self.ctx.new_cdp_session(self.ig)
                win = await cdp.send("Browser.getWindowForTarget")
                await cdp.send("Browser.setWindowBounds", {"windowId": win["windowId"], "bounds": {"windowState": "minimized"}})
                await asyncio.wait_for(self.outbox.join(), 30)
            except (asyncio.TimeoutError, Error):
                pass
        for t in (self.feeding, self.sending):
            if t:
                t.cancel()


def fail(text):
    """The app is started from a menu, so an error needs a window to be seen."""
    try:
        import tkinter
        from tkinter import messagebox
        tkinter.Tk().withdraw()
        messagebox.showerror("Reel Watcher", text)
    except Exception:
        pass
    sys.exit(text)


def browsers():
    """Chrome, else Edge (every Windows has it), else a Chromium from the system. Playwright's own one cannot play the videos."""
    options = [{"channel": "chrome"}, {"channel": "msedge"}]
    for name in ("chromium", "chromium-browser", "brave", "brave-browser"):
        path = shutil.which(name)
        if path and "snap" not in os.path.realpath(path) and "snap" not in path:  # snaps cannot use our profile folder
            options.append({"executable_path": path})
    return options


async def launch(p):
    for option in browsers():
        try:
            return await p.chromium.launch_persistent_context(
                DATA / "chrome", **option, headless=False, chromium_sandbox=True, no_viewport=True, locale="en-US",
                args=["--autoplay-policy=no-user-gesture-required", "--window-size=1300,850"])
        except Error as e:
            if "is not found" not in str(e):
                fail(f"The browser did not start. Is Reel Watcher already open?\n\n{str(e)[:400]}")
    fail("Reel Watcher needs Google Chrome.\nInstall it from google.com/chrome and start again.")


async def main():
    DATA.mkdir(parents=True, exist_ok=True)
    DATA.chmod(0o700)
    async with async_playwright() as p:
        ctx = await launch(p)
        try:
            await Watcher(ctx, dry="--dry-run" in sys.argv).run()
        except Error as e:
            if "closed" not in str(e):
                raise
        finally:
            await ctx.close()


if __name__ == "__main__":
    asyncio.run(main())
