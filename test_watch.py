#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright>=1.50"]
# ///
"""Runs the real watcher against a fake Instagram chat (nothing touches instagram.com)."""
import asyncio, json, sys, tempfile
from pathlib import Path
from playwright.async_api import async_playwright
import watch

FAKE = r"""<!doctype html><title>fake</title><style>body{margin:0}#s{height:600px;width:900px;overflow-y:auto;display:flex;flex-direction:column-reverse}
.r{flex:none;height:260px;position:relative}.c{width:200px;height:240px;background:#ccc}svg{position:absolute;left:220px;top:100px;width:20px;height:20px}.tall{height:920px}.tall svg{top:440px}</style>
<a id=root>x</a><div id=s></div><div id=q></div><div id=box role=textbox contenteditable=true style="height:30px;width:800px"></div>
<script>
let tick=0;const now=Date.now(),H=3600e3,rec={},snd=[];
rec.t={__typename:'XFBIGDirectViewerThread',thread_key:'111',thread_fbid:'F1',is_group:false,thread_title:'Sam',users:{__refs:['u']},last_activity_timestamp_ms:String(now)};
rec.g={__typename:'XFBIGDirectViewerThread',thread_key:'222',thread_fbid:'F2',is_group:true,thread_title:'Group',users:{__refs:['u']}};
rec.u={__typename:'XDTUserDict',username:'sam',interop_messaging_user_fbid:'THEM'};
function msg(id,by,ago,o={}){const k='m'+id;if(o.code){rec['x'+id]={__typename:'SlideMessagePortraitXMA',target_url:'https://www.instagram.com/'+(o.kind||'reel')+'/'+o.code+'/?id=1'};rec['c'+id]={__typename:'SlideMessageXMAContent',xma:{__ref:'x'+id}}}
 rec[k]={__typename:'SlideMessage',message_id:id,sender_fbid:by,timestamp_ms:String(now-ago*H+(ago?0:++tick)),thread_fbid:o.f||'F1',content:o.code?{__ref:'c'+id}:null,text_body:o.text||'',replied_to_message_id:o.r||null,client__send_status:'UNKNOWN'}}
const older=()=>{msg('ancient','THEM',900,{code:'AAAAAAAAAA0'});msg('A','THEM',20,{code:'AAAAAAAAAAA'});msg('A2','THEM',19.9,{code:'AAAAAAAAAAH'});for(let i=0;i<60;i++)msg('f'+i,i%2?'ME':'THEM',18-i*.1,{text:'chat '+i});msg('B','THEM',19,{code:'AAAAAAAAAAB'});msg('b2','ME',18,{text:'lol',r:'B'})};
msg('txt','THEM',5,{text:'hi'});msg('C','THEM',4,{code:'AAAAAAAAAAC',kind:'p'});msg('mine','ME',3,{code:'AAAAAAAAAAD'});msg('grp','THEM',3,{code:'AAAAAAAAAAE',f:'F2'});msg('D','THEM',2,{code:'AAAAAAAAAAF'});msg('E','THEM',1,{code:'AAAAAAAAAAG'});
const env={getStore:()=>({getSource:()=>({getRecordIDs:()=>Object.keys(rec),get:i=>rec[i]&&Object.assign({__id:i},rec[i])})})};
const F=(e,p)=>{e.__reactFiber$x={memoizedProps:p,return:null}};F(root,{value:env});F(box,{});
const s=document.getElementById('s');let reply=null;
function draw(){s.replaceChildren(...Object.values(rec).filter(r=>r.message_id&&r.thread_fbid=='F1').sort((a,b)=>b.timestamp_ms-a.timestamp_ms).map(r=>{const d=document.createElement('div');d.className='r';const c=document.createElement('div');c.className='c';c.setAttribute('role','article');c.textContent=r.message_id;F(c,{messageId:r.message_id});d.dataset.id=r.message_id;if(r.message_id=='D'){d.classList.add('tall');c.style.height='900px'}c.style.visibility='';d.card=c;
 d.onmouseenter=()=>{const v=document.createElementNS('http://www.w3.org/2000/svg','svg');v.setAttribute('aria-label','Reply to message from sam');F(v,{messageId:r.message_id});v.addEventListener('click',()=>{reply=r.message_id;const b=document.createElement('div');b.setAttribute('aria-label','Cancel reply');b.setAttribute('role','button');b.textContent='x';F(b,{reply:{message:{__id:'m'+reply}}});b.onclick=()=>{reply=null;q.replaceChildren()};q.replaceChildren(b);s.scrollTop=0});d.append(v)};d.onmouseleave=()=>d.querySelector('svg')?.remove();return d}));mount()}
// like Instagram: only messages near the visible part exist in the page
function mount(){const b=s.getBoundingClientRect();for(const d of s.children){const r=d.getBoundingClientRect();if(r.bottom>b.top-500&&r.top<b.bottom+500){if(!d.card.isConnected)d.append(d.card)}else d.card.remove()}}
draw();let loaded=false,at=Date.now();s.onscroll=()=>{mount();if(!loaded&&s.scrollTop<-300&&Date.now()-at>4000&&s.scrollHeight-s.clientHeight+s.scrollTop<5){loaded=true;older();draw()}};
box.addEventListener('keydown',e=>{if(e.key!='Enter')return;e.preventDefault();const text=box.innerText.trim();snd.push([reply,text]);if(!text.includes('LOST'))msg('n'+snd.length,'ME',0,{text,r:reply});box.textContent='';q.replaceChildren();reply=null});
window.snd=snd;window.breakIt=on=>{document.head.querySelector('#bk')?.remove();if(on){const y=document.createElement('style');y.id='bk';y.textContent='.r{pointer-events:none}';document.head.append(y)}};
window.phone=(id,r)=>{msg(id,'ME',0,{text:'from my phone',r});draw()};
window.newReel=(id='Z')=>{msg(id,'THEM',0,{code:'AAAAAAAAAA'+id});draw()};
</script>"""


async def until(fn, what, secs=20):
    for _ in range(secs * 10):
        if await fn():
            return
        await asyncio.sleep(0.1)
    raise AssertionError(what)


async def main():
    tmp = Path(tempfile.mkdtemp())
    clip = Path(__file__).with_name("test_clip.mp4")
    async with async_playwright() as p:
        for option in watch.browsers():
            try:
                ctx = await p.chromium.launch_persistent_context(tmp / "chrome", **option, headless="--headed" not in sys.argv,
                    viewport={"width": 1280, "height": 760}, args=["--autoplay-policy=no-user-gesture-required"])
                break
            except watch.Error as e:
                if "is not found" not in str(e):
                    raise
        print("browser", option)

        async def fake(route):
            u = route.request.url
            if "/api/v1/media/" in u:
                pk = int(u.split("/media/")[1].split("/")[0])
                if pk == 2:   # C: a two-photo post
                    svg = "data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' width='90' height='90'><rect width='90' height='90' fill='{}'/></svg>"
                    slides = [{"image_versions2": {"candidates": [{"url": svg.format(c)}]}} for c in ("red", "blue")]
                    return await route.fulfill(json={"items": [{"user": {"username": "poster"}, "carousel_media": slides}]})
                return await route.fulfill(json={"items": [{"user": {"username": "maker"}, "video_versions": [{"url": f"https://cdn.invalid/{pk}.mp4"}]}]})
            await route.fulfill(body=FAKE, content_type="text/html")
        await ctx.route("https://www.instagram.com/**", fake)
        await ctx.route("https://cdn.invalid/**", lambda r: r.fulfill(path=clip, content_type="video/mp4"))

        w = watch.Watcher(ctx, data=tmp)
        run = asyncio.create_task(w.run())
        await until(lambda: asyncio.sleep(0, bool(w.player) and w.player.url.startswith(watch.PLAYER)), "player opens")
        pl, ig = w.player, w.ig
        sent = lambda: ig.evaluate("window.snd")
        now = lambda: pl.evaluate("cur()?.id")
        playing = lambda: pl.evaluate("(()=>{const v=document.querySelector('#stage video:not(.next)');return !!v&&!v.paused&&v.currentTime>0&&!v.muted})()")

        await pl.locator("#list button").first.wait_for()
        assert await pl.locator("#list button").all_text_contents() == ["Samsam3+ to watch"], "only 1:1 chats, with what is waiting"
        await pl.locator("#list button").first.click()
        await until(lambda: pl.evaluate("queue.length"), "queue fills", 40)
        assert await pl.evaluate("queue.map(q=>q.id)") == ["A", "A2", "C", "D", "E"], "oldest first, no answered / own / group / too old"
        await until(playing, "first reel plays with sound")
        assert [(f["waiting"], f["known"]) for f in await w.friends()] == [(5, True)], "whole chat read: the real number"
        assert len(watch.Watcher(ctx, data=tmp).state["left"]["111"]) == 5, "and it is remembered for next time"
        print("player size", await pl.evaluate("[outerWidth,outerHeight,screen.width,screen.height]"), flush=True)

        await pl.fill("#speed", "1.5"); await pl.press("#speed", "Enter")
        assert await pl.evaluate("document.querySelector('#stage video').playbackRate") == 1.5
        assert await pl.evaluate("document.activeElement.id") == "answer", "focus back in the answer line"

        await pl.keyboard.press("Space")
        assert await pl.evaluate("document.querySelector('#stage video:not(.next)').paused") and await pl.input_value("#answer") == "", "Space pauses"
        await pl.evaluate("render()"); await asyncio.sleep(0.3)
        assert not await playing(), "and it stays paused"
        await pl.keyboard.press("Space"); await until(playing, "Space plays again")
        await pl.keyboard.type("a b"); assert await pl.input_value("#answer") == "a b" and await playing(), "Space while typing is a space"
        await pl.fill("#answer", "")
        await pl.keyboard.type("half"); await pl.keyboard.press("Shift+ArrowUp")
        assert await now() == "A", "nothing before the first one"
        await pl.keyboard.press("Shift+ArrowDown")
        assert await now() == "A2" and await pl.input_value("#answer") == ""
        await pl.keyboard.press("Shift+ArrowUp")
        assert await now() == "A" and await pl.input_value("#answer") == "half", "back, text kept"
        assert not w.state["done"], "looking around answers and skips nothing"
        await pl.fill("#answer", "")

        await pl.keyboard.type("haha čau 😂"); await pl.keyboard.press("Shift+Enter"); await pl.keyboard.type("line 2"); await pl.keyboard.press("Enter")
        assert await now() == "A2", "next one shows right away"
        await pl.keyboard.type("two"); await pl.keyboard.press("Enter")
        assert await now() == "C"
        await until(lambda: asyncio.sleep(0, w.state["done"].get("A2") == "sent"), "second old reel sent after the chat jumped down")
        await until(lambda: asyncio.sleep(0, w.state["done"].get("A") == "sent"), "A sent")
        assert await sent() == [["A", "haha čau 😂\nline 2"], ["A2", "two"]], await sent()

        await pl.keyboard.press("ArrowRight")
        await until(lambda: pl.evaluate("slide==1 && document.querySelector('#stage img').src.includes('blue')"), "photo flips")
        await pl.keyboard.press("Enter")
        assert await now() == "D" and len(await sent()) == 2, "empty Enter sends nothing"
        await until(playing, "D plays")
        assert await pl.evaluate("document.querySelector('#stage video:not(.next)').playbackRate") == 1.5, "speed stays"

        await pl.keyboard.press("Shift+ArrowUp"); await pl.keyboard.press("Shift+ArrowUp")
        assert await now() == "A2"
        await pl.keyboard.press("Enter"); await pl.keyboard.press("Enter")
        assert await now() == "D" and w.state["done"]["A2"] == "sent" and len(await sent()) == 2, "empty Enter on an answered one changes nothing"

        await ig.evaluate("newReel('Y')")
        await until(lambda: pl.evaluate("queue.some(q=>q.id=='Y')"), "a reel sent while watching joins the queue")
        await ig.evaluate("phone('p1','Y')")
        await until(lambda: pl.evaluate("!queue.some(q=>q.id=='Y')"), "answered on the phone: gone here too")

        await ig.evaluate("breakIt(true)")
        await pl.keyboard.type("try me"); await pl.keyboard.press("Enter")
        await until(lambda: pl.evaluate("queue.some(q=>q.id=='D')"), "failed one comes back")
        assert await now() == "E" and len(await sent()) == 2
        await ig.evaluate("breakIt(false)")
        await pl.keyboard.press("Enter")
        assert await now() == "D" and await pl.input_value("#answer") == "try me", "text kept"
        await pl.keyboard.press("Enter")
        await until(lambda: asyncio.sleep(0, w.state["done"].get("D") == "sent"), "D sent on retry")
        assert (await sent())[2:] == [["D", "try me"]]

        await ig.evaluate("newReel()")
        listed = lambda: pl.evaluate("!document.getElementById('pick').hidden && document.getElementById('list').innerText.replace(/\\s+/g,' ')")
        async def shows(text): return text in (await listed() or "")
        await until(lambda: shows("1 to watch"), "after the last reel: back to the list, which shows the new one")
        await pl.locator("#list button").first.click()
        await until(lambda: pl.evaluate("cur()?.id=='Z'"), "new reel plays")
        await pl.keyboard.type("LOST"); await pl.keyboard.press("Enter")
        await until(lambda: asyncio.sleep(0, w.state["done"].get("Z") == "unsure"), "unconfirmed is flagged", 40)
        assert len(await sent()) == 4 and await now() is None, "unconfirmed is never sent twice"

        await until(lambda: shows("Sam"), "back to the list again")
        assert "to watch" not in await listed(), "nothing left to watch"
        await pl.locator("#list button").first.click()
        await until(lambda: shows("Sam"), "nothing to answer: straight back to the list")

        # the chat page ends up somewhere else: it returns by itself. A reel whose sending failed keeps its text.
        await ig.evaluate("history.pushState(0,'','/direct/t/222/')")
        w.state["done"].pop("E"); w.state["drafts"]["E"] = "old text"
        await pl.locator("#list button").first.click()
        await until(lambda: pl.evaluate("cur()?.id=='A'||cur()?.id=='E'||queue.length>0"), "right chat again", 30)
        assert "/111/" in ig.url and await pl.evaluate("drafts['E']") == "old text"
        await pl.keyboard.press("Escape"); w.state["done"]["E"] = "skipped"; w.state["drafts"].clear(); w.save()
        await until(lambda: shows("Sam"), "Esc opens the list")

        await pl.close(); await asyncio.wait_for(run, 20)
        saved = json.loads((tmp / "state.json").read_text())
        assert saved["speed"] == 1.5 and saved["done"] == {"A": "sent", "A2": "sent", "C": "skipped", "E": "skipped", "D": "sent", "Z": "unsure"}, saved
        await ctx.close()
    print("ALL OK")

asyncio.run(main())
