"use strict";

function touchStudio() {
  return `<section id="touchloop" class="card">
    <div class="between"><h1>Touchloop</h1><span id="tl-status" role="status">Ready</span></div>
    <form><input aria-label="Website" inputmode="url" placeholder="https://your-site.com" required maxlength="2048" autocapitalize="none" spellcheck="false">
      <button class="primary" id="tl-record">${icon('rec')} Record</button>
      <button id="tl-save" class="primary" type="button" hidden>Save</button>
      <button id="tl-stop" type="button" hidden>Stop</button></form>
    <div id="tl-stage">
      <div id="tl-empty">${icon('rec')}<h3>Record your site</h3>
        Enter a public HTTPS address and press Record. Tap or swipe in this window, then save to your vault.</div>
      <canvas width="390" height="844" hidden aria-label="Live website"></canvas>
    </div>
    <small id="tl-address">Gestures only · Avoid sensitive pages</small>
    <div class="tl-tools">
      <select id="tl-tapes" aria-label="Saved recordings"></select>
      <select id="tl-speed" aria-label="Playback speed"><option value=".5">0.5×</option><option value="1" selected>1×</option><option value="2">2×</option></select>
      <button id="tl-play" class="primary">${icon('play')} Replay</button>
      <button id="tl-delete" aria-label="Delete recording" title="Delete recording">×</button>
    </div>
  </section>`;
}

function mountTouchloop() {
  const box = $('#touchloop'), canvas = box.querySelector('canvas'),
    form = box.querySelector('form'), url = form.querySelector('input'),
    stage = $('#tl-stage'), empty = $('#tl-empty'), status = $('#tl-status'),
    record = $('#tl-record'), stop = $('#tl-stop'), save = $('#tl-save'),
    tapes = $('#tl-tapes'), speed = $('#tl-speed'), play = $('#tl-play'),
    del = $('#tl-delete'), address = $('#tl-address');
  const tab = crypto.randomUUID(), events = [];
  let mode = 'idle', pointer = null, seen = 0, start, finish, saved = [], count = 0;
  const full = () => count + events.length >= 19900 || performance.now() - start >= 3599000;
  const request = (op, fields = {}) => api('touch', {tab, op, ...fields});

  function controls(next, message) {
    mode = next;
    status.textContent = message;
    const active = mode !== 'idle';
    box.toggleAttribute('data-active', active);
    url.disabled = active;
    record.hidden = active;
    stop.hidden = !['recording', 'playing'].includes(mode);
    save.hidden = mode !== 'recording';
    save.disabled = pointer !== null || !events.length && !seen;
    tapes.disabled = speed.disabled = play.disabled = del.disabled = active || !tapes.value;
  }
  async function list(selected) {
    const result = await request('list');
    if (!result) return;
    saved = result.items;
    tapes.replaceChildren(...saved.map(t => new Option(
      new URL(t.url).hostname + ' · ' + new Date(t.created * 1000).toLocaleString(), t.id)));
    if (!saved.length) tapes.add(new Option('No recordings', ''));
    if (selected) tapes.value = selected;
    controls(mode, status.textContent);
  }
  const observer = new ResizeObserver(() => {
    const scale = Math.min(stage.clientWidth / 390, stage.clientHeight / 844);
    canvas.style.width = 390 * scale + 'px';
    canvas.style.height = 844 * scale + 'px';
  });
  observer.observe(stage);
  const cleanup = new MutationObserver(() => {
    if (box.isConnected) return;
    cleanup.disconnect();
    window.removeEventListener('pagehide', release);
    observer.disconnect();
    if (mode !== 'idle') request('stop').catch(() => {});
  });
  cleanup.observe(document.body, {childList:true, subtree:true});
  window.addEventListener('pagehide', release);
  function release() {
    if (mode === 'idle') return;
    fetch('/api/touch', {method:'POST', keepalive:true,
      headers:{'Content-Type':'application/json','X-Relay':'1'},
      body:JSON.stringify({tab,op:'stop'})}).catch(() => {});
  }

  async function run(op) {
    if (mode !== 'idle') return;
    events.length = 0;
    count = seen = 0;
    pointer = finish = null;
    canvas.hidden = true;
    empty.hidden = false;
    controls('loading', 'Opening…');
    try {
      if (!await request(op, {url:url.value, id:tapes.value, speed:Number(speed.value)})) return;
      start = performance.now();
      controls(op === 'record' ? 'recording' : 'playing', 'Connecting…');
      while (box.isConnected) {
        if (finish === 'stop' || (finish && !events.length)) break;
        const data = await request('tick', {events:events.splice(0, 80), seen});
        if (!data || !box.isConnected) return;
        if (data.image) {
          const img = new Image();
          img.src = 'data:image/jpeg;base64,' + data.image;
          await img.decode();
          canvas.getContext('2d').drawImage(img, 0, 0, 390, 844);
          canvas.hidden = false;
          empty.hidden = true;
          address.textContent = data.host || 'Loading…';
          seen = data.serial;
        }
        if (data.mode === 'finished' || data.mode === 'interrupted') {
          finish = data.mode;
          break;
        }
        count = data.count;
        if (op === 'record' && full()) {
          if (pointer !== null) {
            pointer = null;
            events.push({type:'touchCancel', ms:Math.min(3600000, Math.round(performance.now()-start))});
          }
          status.textContent = 'Limit reached · Save now';
        } else {
          status.textContent = op === 'record' ? '● Recording · ' + count : 'Replaying';
        }
        save.disabled = !data.count || pointer !== null || !!finish;
        await new Promise(resolve => setTimeout(resolve, 45));
      }
      if (!box.isConnected) return;
      const result = await request(finish === 'save' ? 'save' : 'stop');
      controls('idle', {save:'Saved', stop:'Stopped', finished:'Replay finished',
        interrupted:'Replay interrupted'}[finish]);
      if (result?.id) await list(result.id);
    } catch (error) {
      await request('stop').catch(() => {});
      controls('idle', 'Stopped');
      toast(error.message);
    }
  }
  form.onsubmit = e => { e.preventDefault(); url.blur(); run('record'); };
  save.onclick = () => { if (pointer === null) finish = 'save'; };
  stop.onclick = () => {
    if (mode === 'playing' || confirm('Discard this unsaved recording?')) finish = 'stop';
  };
  play.onclick = () => {
    const tape = saved.find(t => t.id === tapes.value);
    if (tape && confirm('Repeat real actions on ' + tape.url + '?')) {
      url.value = tape.url;
      run('play');
    }
  };
  del.onclick = async () => {
    if (!confirm('Delete this recording from the vault?')) return;
    try { await request('delete', {id:tapes.value}); await list(); }
    catch (e) { toast(e.message); }
  };
  function add(type, e) {
    if (full()) {
      if (type === 'touchEnd' || type === 'touchCancel')
        events.push({type:'touchCancel', ms:Math.min(3600000, Math.round(performance.now()-start))});
      return;
    }
    const rect = canvas.getBoundingClientRect();
    const item = {type, ms:Math.round(performance.now()-start),
      x: Math.max(0, Math.min(389, (e.clientX - rect.left)*390/rect.width)),
      y: Math.max(0, Math.min(843, (e.clientY - rect.top)*844/rect.height))};
    if (type === 'wheel') Object.assign(item, {dx:e.deltaX, dy:e.deltaY});
    if (type === 'touchMove' && events.at(-1)?.type === type && item.ms-events.at(-1).ms < 12) return;
    events.push(item);
  }
  canvas.onpointerdown = e => {
    if (mode !== 'recording' || finish || full() || pointer !== null) return;
    pointer = e.pointerId;
    canvas.setPointerCapture(pointer);
    save.disabled = true;
    add('touchStart',e);
  };
  canvas.onpointermove = e => { if (pointer === e.pointerId) add('touchMove',e); };
  canvas.onpointerup = canvas.onpointercancel = canvas.onlostpointercapture = e => {
    if (pointer !== e.pointerId) return;
    pointer = null;
    add(e.type === 'pointerup' ? 'touchEnd' : 'touchCancel',e);
  };
  canvas.oncontextmenu = e => e.preventDefault();
  canvas.onwheel = e => {
    if (mode !== 'recording' || finish) return;
    e.preventDefault();
    add('wheel',e);
  };
  controls('idle','Ready');
  list().catch(e=>toast(e.message));
}
