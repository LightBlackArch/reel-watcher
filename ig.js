// Runs inside the logged-in instagram.com chat page. Reads the page's own data store, no private login handling.
// If Instagram changes its site, this file is what breaks.
window.__rw = window.__rw || (() => {
  const REEL = /\/(reel|reels|p|tv)\/([A-Za-z0-9_-]+)/;
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const fib = e => e[Object.keys(e).find(k => k.startsWith('__reactFiber'))];
  let env = null;
  function src() {
    if (!env) {
      for (const e of document.querySelectorAll('a,[role=button],[role=textbox]')) {
        for (let f = fib(e), n = 0; f && n < 1500; f = f.return, n++) {
          const v = f.memoizedProps && f.memoizedProps.value;
          if (!v || typeof v !== 'object') continue;
          if (v.getStore) { env = v; break; }
          if (v.environment && v.environment.getStore) { env = v.environment; break; }
        }
        if (env) break;
      }
    }
    return env && env.getStore().getSource();
  }
  function records(type) {
    const s = src();
    return s ? s.getRecordIDs().map(i => s.get(i)).filter(r => r && r.__typename === type) : [];
  }
  const deref = r => r && r.__ref ? src().get(r.__ref) : null;
  const threadKey = () => (location.pathname.match(/\/direct\/t\/(\d+)/) || [])[1];
  function other(t) { return t.users && t.users.__refs && t.users.__refs.length ? src().get(t.users.__refs[0]) : null; }

  // One-to-one chats with their unanswered reels, as far as loaded: Instagram preloads only the newest few messages of a chat.
  function friends(since) {
    const seen = new Map();
    for (const t of records('XFBIGDirectViewerThread')) {
      const u = other(t);
      if (t.is_group || !u || !t.thread_key) continue;
      seen.set(t.thread_key, {key: t.thread_key, name: t.thread_title || u.full_name || u.username,
                              username: u.username || '',
                              open: open(messages(t), since).map(m => [m.id, m.t]), at: +t.last_activity_timestamp_ms || 0});
    }
    return [...seen.values()];
  }

  const here = () => records('XFBIGDirectViewerThread').find(r => r.thread_key === threadKey());
  function messages(t = here()) {
    const u = t && other(t);
    if (!u || t.is_group || !u.interop_messaging_user_fbid) return null;
    const out = new Map();
    for (const m of records('SlideMessage')) {
      if (!m.message_id || m.thread_fbid !== t.thread_fbid) continue;
      const c = deref(m.content), x = c && deref(c.xma);
      const hit = x && x.target_url && x.target_url.match(REEL);
      out.set(m.message_id, {id: m.message_id, theirs: m.sender_fbid === u.interop_messaging_user_fbid,
        t: +m.timestamp_ms, code: hit ? hit[2] : null, from: x && x.header_title_text || '',
        reply: m.replied_to_message_id || null, text: m.text_body || '', status: m.client__send_status || ''});
    }
    return [...out.values()].sort((a, b) => a.t - b.t);
  }

  // Their reels newer than `since` that I have not replied to, oldest first.
  function open(ms, since) {
    const done = new Set((ms || []).filter(m => !m.theirs && m.reply).map(m => m.reply));
    return (ms || []).filter(m => m.theirs && m.code && m.t >= since && !done.has(m.id));
  }
  const answered = () => (messages() || []).filter(m => !m.theirs && m.reply).map(m => m.reply);
  const unanswered = since => open(messages(), since);

  const scroller = () => [...document.querySelectorAll('div')].filter(e =>
    e.scrollHeight > e.clientHeight + 50 && e.clientWidth > 300 && e.querySelector('[role=article]') &&
    /auto|scroll/.test(getComputedStyle(e).overflowY)).pop();

  // Scroll the chat up until everything since `since` is loaded. false = it stopped before that.
  async function loadBack(since) {
    let still = 0, last = -1;
    while (still < 9) {
      const ms = messages() || [];
      if (ms.length && ms[0].t < since) return true;
      still = ms.length === last ? still + 1 : 0;
      last = ms.length;
      const s = scroller();
      if (s) {
        if (still) { s.scrollBy(0, 400); await sleep(150); } // already at the top = no scroll event = no loading
        s.scrollTop = getComputedStyle(s).flexDirection === 'column-reverse' ? -s.scrollHeight : 0;
      }
      await sleep(1000 + Math.random() * 500);
    }
    return false;
  }
  const oldest = () => { const ms = messages() || []; return ms.length ? ms[0].t : null; };

  function idOf(e) {
    for (let f = fib(e), n = 0; f && n < 90; f = f.return, n++)
      if (f.memoizedProps && f.memoizedProps.messageId) return f.memoizedProps.messageId;
  }
  const card = id => [...document.querySelectorAll('[role=article]')].find(e => idOf(e) === id);

  // Bring one message on screen; returns where to put the mouse.
  // Instagram only keeps messages near the visible part in the page, so walk towards the target.
  let spot = null; // scroll position of the last one: the chat jumps to the bottom after every answer, the next reel is up there again
  async function show(id) {
    const at = new Map((messages() || []).map((m, i) => [m.id, i]));
    if (!at.has(id)) return null;
    let box = scroller(), cap = 8000, way = 0;
    if (box && spot !== null && !card(id)) { box.scrollTop = spot; await sleep(150); }
    for (let i = 0; i < 80; i++) {
      const e = card(id);
      if (e) {
        const r = e.getBoundingClientRect();
        const top = Math.max(r.top, 80), bottom = Math.min(r.bottom, innerHeight - 100);
        if (r.height && bottom - top > 20) {
          spot = (scroller() || {scrollTop: null}).scrollTop;
          return {x: r.left + r.width / 2, y: (top + bottom) / 2};
        }
        let p = e;
        while (p.parentElement && !p.getBoundingClientRect().height) p = p.parentElement;
        p.scrollIntoView({block: 'center'});
        await sleep(150);
        continue;
      }
      box = scroller() || box;
      if (box) {
        const seen = [...document.querySelectorAll('[role=article]')].filter(e => e.getBoundingClientRect().height)
          .map(e => at.get(idOf(e))).filter(n => n !== undefined);
        const gaps = seen.map(n => at.get(id) - n).sort((a, b) => Math.abs(a) - Math.abs(b));
        const gap = gaps.length ? gaps[0] : (way || -1);
        if (way && Math.sign(gap) !== way) cap = Math.max(300, cap / 2); // overshot: smaller steps
        way = Math.sign(gap);
        box.scrollBy(0, way * Math.min(cap, Math.max(300, Math.abs(gap) * 200)));
      }
      await sleep(180);
    }
    return null;
  }

  function replyButton(id) {
    const s = [...document.querySelectorAll('svg[aria-label^="Reply"]')].find(s => idOf(s) === id);
    if (!s) return null;
    const r = s.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    const hit = document.elementFromPoint(x, y), button = s.closest('[role=button]') || s;
    if (hit && button.contains(hit)) return {x, y};
    const box = scroller(); // behind the message box or the header: bring it to the middle
    if (box && (y < 90 || y > innerHeight - 110)) box.scrollBy(0, y - innerHeight / 2);
    return null;
  }
  // Clicked from inside the page: a mouse click from outside makes the desktop bring this window to the front.
  function pressReply(id) {
    const s = [...document.querySelectorAll('svg[aria-label^="Reply"]')].find(s => idOf(s) === id);
    if (s) s.dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, view: window}));
  }
  const cancelButton = () => document.querySelector('[role=button][aria-label="Cancel reply"], div[aria-label="Cancel reply"]');

  // Message id the open reply box points at, null if no reply box is open.
  function replyingTo() {
    const c = cancelButton();
    for (let f = c && fib(c), n = 0; f && n < 60; f = f.return, n++) {
      const m = f.memoizedProps && f.memoizedProps.reply && f.memoizedProps.reply.message;
      if (m) return (src().get(m.__id) || {}).message_id || null;
    }
    return null;
  }
  // Fast way to open the reply box, without scrolling to the message: Instagram keeps the open reply in one piece of page state.
  // learnReply() remembers that place and what it looks like after a normal click, openReply() fills in another message.
  let setReply = null;
  const made = {}, kind = r => r.content_type + '/' + (deref(r.content) || {}).__typename;
  function learnReply() {
    const c = cancelButton();
    let reply = null;
    for (let f = c && fib(c), n = 0; f && n < 150; f = f.return, n++) {
      if (!reply && f.memoizedProps && f.memoizedProps.reply && f.memoizedProps.reply.message) reply = f.memoizedProps.reply;
      if (!reply || !f.type || typeof f.type === 'string') continue;
      for (let h = f.memoizedState, i = 0; h && typeof h === 'object' && 'next' in h && i < 60; h = h.next, i++)
        if (h.memoizedState === reply && h.queue && h.queue.dispatch) {
          setReply = h.queue.dispatch;
          made[kind(src().get(reply.message.__id))] = reply;
          return true;
        }
    }
    return false;
  }
  function remake(like, r) {
    const out = {};
    for (const [k, v] of Object.entries(like)) {
      const w = r[k];
      if (k === '__id') out[k] = r.__id;
      else if (k.startsWith('__') && k !== '__typename') out[k] = v;
      else if (w && w.__ref && v && typeof v === 'object') out[k] = remake(v, deref(w));
      else if ((w && typeof w === 'object') || (w === undefined && v)) throw Error('unknown shape');
      else out[k] = w === undefined ? v : w;
    }
    return out;
  }
  const byId = id => records('SlideMessage').find(r => r.message_id === id);
  function openReply({id, pack}) {
    try {
      if (!setReply) return false;
      if (pack) {
        const s = src(), owner = Object.values(made)[0].message.__fragmentOwner;
        for (const [k, r] of Object.entries(pack.recs)) if (!s.get(k)) s.set(k, r);
        setReply(JSON.parse(JSON.stringify(pack.reply), (k, v) => k === '__fragmentOwner' ? owner : v));
        return true;
      }
      const r = byId(id), like = r && made[kind(r)];
      if (!like) return false;
      setReply({...like, message: remake(like.message, r)});
      return true;
    } catch (e) { return false; } // the normal click does it then
  }
  // For many answers in a long chat: every open reply redraws all loaded messages (2 seconds at 700). So pack() notes down
  // what openReply() needs to know about these reels, and then it works in a freshly loaded, short chat too. null = not possible
  const unknownKinds = ids => { const k = {}; for (const id of ids) { const r = byId(id); if (r && !made[kind(r)]) k[kind(r)] = id; } return Object.values(k); };
  function pack(ids) {
    try {
      const all = new Map(records('SlideMessage').map(r => [r.message_id, r])), out = {};
      for (const id of ids) {
        const r = all.get(id), like = made[kind(r)], recs = {}, todo = [r.__id];
        while (todo.length && Object.keys(recs).length < 40) {
          const k = todo.shift(), x = !recs[k] && src().get(k);
          if (!x) continue;
          recs[k] = x;
          for (const v of Object.values(x)) if (v && v.__ref) todo.push(v.__ref);
        }
        out[id] = JSON.parse(JSON.stringify({reply: {...like, message: remake(like.message, r)}, recs}, (k, v) => k === '__fragmentOwner' ? 1 : v));
      }
      return out;
    } catch (e) { return null; }
  }
  const composer = () => [...document.querySelectorAll('[role=textbox][contenteditable=true]')].pop();
  const composerText = () => { const c = composer(); return c ? c.innerText.replace(/\u200b/g, '').trim() : null; };
  const flat = s => s.replace(/\s+/g, ' ').trim(); // line breaks may be stored a bit differently

  // The reply as Instagram stored it: 'sent', 'failed', or 'waiting'.
  const replies = id => (messages() || []).filter(m => !m.theirs && m.reply === id);
  function sent(id, text, before) {
    const m = replies(id).find(m => flat(m.text) === flat(text) && !before.includes(m.id));
    if (!m) return 'waiting';
    if (/fail|error/i.test(m.status)) return 'failed';
    return /sending|pending|queued/i.test(m.status) ? 'waiting' : 'sent';
  }

  // Stream addresses for one reel or post.
  async function media(code) {
    const abc = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_';
    let pk = 0n;
    for (const c of code.slice(0, 11)) pk = pk * 64n + BigInt(abc.indexOf(c));
    const r = await fetch(`/api/v1/media/${pk}/info/`, {headers: {'X-IG-App-ID': '936619743392459'}});
    if (!r.ok) return {error: r.status};
    const it = ((await r.json()).items || [])[0];
    if (!it) return {error: 'gone'};
    const slide = m => m.video_versions && m.video_versions.length
      ? {video: m.video_versions[0].url} : {image: m.image_versions2.candidates[0].url};
    return {by: it.user && it.user.username || '', slides: (it.carousel_media || [it]).map(slide)};
  }

  return {ready: () => !!src() && records('XFBIGDirectViewerThread').length > 0, friends, messages, unanswered, answered, loadBack, oldest, show, replyButton, pressReply, replyingTo, learnReply, openReply, unknownKinds, pack,
          cancel: () => { const c = cancelButton(); if (c) c.click(); },
          focusComposer: () => { const c = composer(); if (c) c.focus(); return !!c; },
          composerText, sent, replyIds: id => replies(id).map(m => m.id), media, threadKey};
})();
