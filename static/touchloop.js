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
    <div class="tl-mode"><label><input id="tl-guided" type="checkbox"> Outline controls</label>
      <button id="tl-toggle-mail" type="button" aria-expanded="false" aria-controls="tl-inbox" hidden>Inbox</button>
      <section id="tl-inbox" hidden>
        <div class="between"><strong id="tl-mailbox"></strong><button id="tl-refresh">Refresh</button></div>
        <label id="tl-reuse-label"><input id="tl-reuse" type="checkbox"> Use this address for all email steps on next replay</label>
        <div id="tl-messages"></div>
      </section>
      <input id="tl-code" type="password" autocomplete="off" aria-label="Verification code" placeholder="Paste fresh code" maxlength="16" hidden>
      <button id="tl-enter" hidden>Fill code</button>
      <button id="tl-manual" hidden>CAPTCHA</button><small id="tl-address">Free gestures</small></div>
    <dialog id="tl-choice">
      <h3 id="tl-target"></h3><p id="tl-origin"></p>
      <label>Control type<select id="tl-action"></select></label>
      <label id="tl-password-label">Vault password<select id="tl-password"></select></label>
      <p id="tl-warning"></p>
      <div class="row actions"><button id="tl-cancel">Cancel</button>
        <button class="primary" id="tl-apply">Apply</button></div>
    </dialog>
    <dialog id="tl-review" aria-labelledby="tl-review-title">
      <h3 id="tl-review-title">Review &amp; Email</h3>
      <p id="tl-source"></p>
      <label>Report recipient<input type="email" id="tl-recipient" required placeholder="you@example.com"></label>
      <label>relay-result.txt<textarea id="tl-draft" required maxlength="4096" rows="6" spellcheck="false"></textarea></label>
      <p id="tl-review-note" role="status"></p>
      <div class="row actions"><button id="tl-skip">Skip</button>
        <button class="primary" id="tl-confirm">Send .txt</button></div>
    </dialog>
    <div class="tl-tools">
      <select id="tl-tapes" aria-label="Saved recordings"></select>
      <select id="tl-speed" aria-label="Playback speed"><option value=".5">0.5×</option><option value="1" selected>1×</option><option value="2">2×</option></select>
      <select id="tl-runs" aria-label="Replay count" title="Number of replays">
        ${Array.from({length:10}, (_, i) => `<option value="${i+1}">${i+1} run${i ? 's' : ''}</option>`).join('')}
      </select>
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
    runs = $('#tl-runs'), del = $('#tl-delete'), address = $('#tl-address');
  const guided = $('#tl-guided'), choice = $('#tl-choice'), action = $('#tl-action'),
    password = $('#tl-password'), apply = $('#tl-apply');
  let boxes = [], down, target, image, host, pending;
  const tab = crypto.randomUUID(), events = [];
  let mode = 'idle', pointer = null, seen = 0, start, finish, saved = [], count = 0;
  const full = () => count + events.length >= 19900 || performance.now() - start >= 3599000;
  const request = (op, fields = {}) => api('touch', {tab, op, ...fields});

  const manual = $('#tl-manual');
  let pausedAt;
  function checkpoint() {
    if (mode !== 'recording' || pointer !== null || finish || full()) return;
    events.push({type:'manual', ms:Math.round(performance.now()-start)});
    manual.disabled = save.disabled = true;
  }
  manual.onclick = () => {
    if (mode !== 'manual') return checkpoint();
    if (pointer === null) {
      events.push({type:'resume'});
      manual.disabled = true;
    }
  };
  const code = $('#tl-code'), enter = $('#tl-enter');
  enter.onclick = () => {
    if (mode !== 'code' || !code.value.trim() || enter.disabled) return;
    events.push({type:'enterCode', value:code.value.trim()});
    code.value = '';
    enter.disabled = true;
  };
  const inbox = $('#tl-inbox'), messages = $('#tl-messages'), refresh = $('#tl-refresh');
  const recipient = $('#tl-recipient'), review = $('#tl-review'), draftText = $('#tl-draft');
  const confirmSend = $('#tl-confirm'), skip = $('#tl-skip');
  function respond(send) {
    if (!review.open || confirmSend.disabled) return;
    if (send && (!recipient.reportValidity() || !draftText.reportValidity())) return;
    const reply = {type:'review', id:review.dataset.id, send};
    if (send) Object.assign(reply, {recipient:recipient.value.trim(), text:draftText.value});
    events.push(reply);
    confirmSend.disabled = skip.disabled = true;
  }
  skip.onclick = () => respond(false);
  confirmSend.onclick = () => respond(true);
  review.oncancel = e => { e.preventDefault(); respond(false); };
  const toggleMail = $('#tl-toggle-mail'), reuse = $('#tl-reuse');
  let inboxVersion = 0;
  toggleMail.onclick = () => {
    ++inboxVersion;
    inbox.hidden = !inbox.hidden;
    toggleMail.setAttribute('aria-expanded', String(!inbox.hidden));
    toggleMail.textContent = inbox.hidden ? 'Inbox' : 'Close inbox';
    messages.replaceChildren();
    if (!inbox.hidden) {
      $('#tl-mailbox').textContent = S.mail.provider + ' · ' + S.mail.address;
      readMail();
    }
  };
  async function readMail(message) {
    const version = ++inboxVersion;
    refresh.disabled = true;
    messages.textContent = 'Loading…';
    try {
      const result = await request(mode === 'code' ? 'inbox' : 'connectedInbox', {message});
      if (version !== inboxVersion || !result) return;
      messages.replaceChildren();
      if (message) {
        const back = document.createElement('button');
        back.textContent = 'Back to inbox';
        back.onclick = () => readMail();
        const body = document.createElement('pre');
        body.textContent = result.text;
        messages.append(back, body);
      } else {
        if (!result.messages.length) messages.textContent = 'No messages yet. Tap Refresh to check again.';
        for (const item of result.messages) {
          const row = document.createElement('button');
          row.textContent = item.sender + ' · ' + item.date + ' · ' + item.subject;
          row.onclick = () => readMail(item.id);
          messages.append(row);
        }
      }
      messages.scrollTop = 0;
    } catch (error) {
      if (version === inboxVersion) messages.textContent = error.message;
    } finally {
      if (version === inboxVersion) refresh.disabled = false;
    }
  }
  refresh.onclick = () => readMail();
  let replaying = false, cancelled = false;
  function updateRuns() {
    const fills = saved.find(t => t.id === tapes.value)?.fills || [];
    const eligible = fills.includes('freshDuck') && fills.includes('duckCode') &&
      !fills.includes('mail') && !fills.includes('email');
    runs.disabled = mode !== 'idle' || !eligible || reuse.checked;
    if (mode === 'idle' && runs.disabled) runs.value = '1';
    runs.title = !eligible ? 'Record Fresh DuckMail and Auto-fill from fresh DuckMail to repeat'
      : reuse.checked ? 'Turn off connected inbox reuse to repeat' : 'Number of replays';
  }
  tapes.onchange = () => { runs.value = '1'; updateRuns(); };
  reuse.onchange = updateRuns;
  function controls(next, message, inboxAddress) {
    if (next !== 'review' && review.open) {
      review.close();
      draftText.value = '';
    }
    ++inboxVersion;
    messages.replaceChildren();
    mode = next;
    toggleMail.hidden = !S.mail || !['idle','recording','playing','manual'].includes(next);
    toggleMail.setAttribute('aria-expanded','false');
    toggleMail.textContent = 'Inbox';
    $('#tl-reuse-label').hidden = next !== 'idle';
    inbox.hidden = next !== 'code' || !inboxAddress;
    if (!inbox.hidden) {
      $('#tl-mailbox').textContent = inboxAddress;
      readMail();
    }
    code.hidden = enter.hidden = next !== 'code';
    code.value = '';
    enter.disabled = false;
    manual.hidden = !['manual','recording'].includes(mode);
    manual.disabled = false;
    manual.textContent = mode === 'manual' ? 'Resume' : 'CAPTCHA';
    box.toggleAttribute('data-manual', ['manual','code'].includes(mode));
    status.setAttribute('role', mode === 'manual' ? 'alert' : 'status');
    status.textContent = message;
    const active = mode !== 'idle';
    box.toggleAttribute('data-active', active);
    url.disabled = guided.disabled = active;
    if (!active) {
      boxes = [];
      paint();
    }
    record.hidden = active;
    stop.hidden = !(replaying && mode === 'loading') && !['recording', 'playing', 'manual', 'code'].includes(mode);
    save.hidden = mode !== 'recording';
    save.disabled = pointer !== null || !events.length && !seen;
    tapes.disabled = speed.disabled = play.disabled = del.disabled = active || !tapes.value;
    updateRuns();
  }
  async function list(selected) {
    const result = await request('list');
    if (!result) return;
    saved = result.items;
    tapes.replaceChildren(...saved.map(t => new Option(
      (t.guided ? '▣ ' : '') + new URL(t.url).hostname + ' · ' + new Date(t.created * 1000).toLocaleString(), t.id)));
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
    cancelled = true;
    cleanup.disconnect();
    window.removeEventListener('pagehide', release);
    observer.disconnect();
    if (mode !== 'idle') request('stop').catch(() => {});
  });
  cleanup.observe(document.body, {childList:true, subtree:true});
  window.addEventListener('pagehide', release);
  function release() {
    cancelled = true;
    if (mode === 'idle') return;
    fetch('/api/touch', {method:'POST', keepalive:true,
      headers:{'Content-Type':'application/json','X-Relay':'1'},
      body:JSON.stringify({tab,op:'stop'})}).catch(() => {});
  }

  async function showFrame(serial, jpeg, signal) {
    if (serial <= seen || signal.aborted) return;
    const img = new Image();
    img.src = 'data:image/jpeg;base64,' + jpeg;
    await img.decode();
    if (serial <= seen || signal.aborted || !box.isConnected) return;
    seen = serial;
    image = img;
    canvas.hidden = false;
    empty.hidden = true;
    paint();
  }

  async function streamFrames(stream) {
    const {signal} = stream.controller;
    const res = await fetch('/api/touch', {
      method:'POST', signal, headers:{'Content-Type':'application/json','X-Relay':'1'},
      body:JSON.stringify({tab,op:'frames'})
    });
    if (!res.ok || !res.body) return;
    const reader = res.body.getReader(), decoder = new TextDecoder();
    let buffer = '';
    while (!signal.aborted) {
      const {value, done} = await reader.read();
      if (done) return;
      buffer += decoder.decode(value);
      const end = buffer.lastIndexOf('\n');
      if (end < 0) continue;
      // A slow connection can deliver multiple frames together. Show only the latest.
      const line = buffer.slice(buffer.lastIndexOf('\n', end-1)+1, end);
      buffer = buffer.slice(end+1);
      const split = line.indexOf(':');
      await showFrame(Number(line.slice(0,split)), line.slice(split+1), signal);
      stream.last = performance.now();
    }
  }

  async function run(op, useMailbox = false, connectedOnly = false, total = 1) {
    if (mode !== 'idle') return;
    const options = {useMailbox, connectedOnly, url:url.value, id:tapes.value,
      speed:Number(speed.value), guided:guided.checked};
    replaying = op === 'play';
    cancelled = false;
    let completed = 0;
    try {
      for (let i = 1; i <= total && !cancelled && box.isConnected; i++) {
        const progress = total > 1 ? 'Run ' + i + ' of ' + total : '';
        const result = await runOnce(op, options, progress);
        if (!result || !box.isConnected) return;
        if (finish === 'finished') completed++;
        if (cancelled || finish !== 'finished' || i === total) {
          const label = cancelled ? 'Stopped' : {save:'Saved', stop:'Stopped',
            finished:'Replay finished', interrupted:'Replay interrupted'}[finish];
          runs.value = '1';
          controls('idle', label + (total > 1 ? ' · ' + completed + ' of ' + total + ' completed' : ''));
          if (result.id) await list(result.id);
          break;
        }
      }
    } catch (error) {
      await request('stop').catch(() => {});
      runs.value = '1';
      controls('idle', total > 1 ? 'Stopped · ' + completed + ' of ' + total + ' completed' : 'Stopped');
      toast(error.message);
    } finally {
      replaying = false;
    }
  }

  async function runOnce(op, options, progress) {
    events.length = 0;
    count = seen = 0;
    boxes = [];
    image = down = null;
    pointer = finish = null;
    canvas.hidden = true;
    empty.hidden = false;
    const stream = {controller:new AbortController(), last:-Infinity};
    controls('loading', progress || 'Opening…');
    try {
      if (!await request(op, options)) return;
      start = performance.now();
      controls(op === 'record' ? 'recording' : 'playing', 'Connecting…');
      while (box.isConnected && !cancelled) {
        if (finish === 'stop' || (finish && !events.length)) break;
        const streaming = performance.now() - stream.last < 500;
        const data = await request('tick', {events:events.splice(0, 80),
          seen:streaming ? null : seen, manual:mode === "manual"});
        if (!data || !box.isConnected) return;
        if (data.image) await showFrame(data.serial, data.image, stream.controller.signal);
        if (seen && !stream.started) {
          stream.started = true;
          // Ordinary ticks also carry images if streaming is blocked or stalls.
          streamFrames(stream).catch(() => { stream.last = -Infinity; });
        }
        if (cancelled) break;
        if (data.mode === 'review') {
          if (mode !== 'review') {
            pausedAt = performance.now();
            pointer = pending = down = finish = null;
            events.length = 0;
            choice.close();
            controls('review', 'Review before sending');
            review.dataset.id = data.review.id;
            recipient.value = data.review.recipient || recipient.value || S.reportRecipient || '';
            draftText.value = data.review.text;
            $('#tl-source').textContent = data.review.text ? 'Check the text supplied by the Copy button.' :
              'No supported text available. Paste non-sensitive text or skip.';
            $('#tl-review-note').textContent = 'Remove passwords, keys and verification codes before sending.';
            confirmSend.disabled = skip.disabled = false;
            review.showModal();
          }
          if (data.notice) {
            $('#tl-review-note').textContent = data.notice;
            confirmSend.disabled = skip.disabled = false;
          }
          await new Promise(resolve => setTimeout(resolve, 100));
          continue;
        }
        if (data.mode === 'code' && mode !== 'code') {
          pausedAt = performance.now();
          pointer = pending = down = finish = null;
          events.length = 0;
          choice.close();
          controls('code', 'Enter a fresh verification code', data.inboxAddress);
        } else if (data.mode === 'manual' && mode !== 'manual') {
          pausedAt = performance.now();
          pointer = pending = down = finish = null;
          events.length = 0;
          choice.close();
          controls('manual', 'CAPTCHA · Paused');
        } else if (['manual','code','review'].includes(mode) && data.mode !== mode) {
          start += performance.now() - pausedAt;
          controls(data.mode, 'Continuing…');
        }
        host = data.host;
        address.textContent = mode === 'manual' ? 'Complete verification here. Taps are not saved.' : host || 'Loading…';
        boxes = data.boxes || [];
        if (guided.checked) paint();
        if (data.notice) toast(data.notice);
        if (data.mode === 'finished' || data.mode === 'interrupted') {
          finish = data.mode;
          break;
        }
        count = data.count;
        if (mode === 'code') status.textContent = data.lookingForCode
          ? 'Checking DuckMail for a code…' : 'Enter a fresh verification code';
        if (mode === 'code' && data.notice) enter.disabled = false;
        if (mode === 'manual' || mode === 'code') {
          await new Promise(resolve => setTimeout(resolve, events.length ? 0 : 20));
          continue;
        } else if (op === 'record' && full()) {
          if (pointer !== null) {
            pointer = null;
            if (!guided.checked) events.push({type:'touchCancel', ms:Math.min(3600000, Math.round(performance.now()-start))});
          }
          status.textContent = 'Limit reached · Save now';
        } else {
          status.textContent = op === 'record' ? '● Recording · ' + count : progress || 'Replaying';
        }
        save.disabled = !data.count || pointer !== null || !!finish;
        await new Promise(resolve => setTimeout(resolve, events.length ? 0 : 20));
      }
      if (!box.isConnected) return;
      return await request(finish === 'save' ? 'save' : 'stop');
    } finally {
      stream.controller.abort();
    }
  }
  form.onsubmit = e => { e.preventDefault(); url.blur(); run('record'); };
  save.onclick = () => { if (pointer === null) finish = 'save'; };
  stop.onclick = () => {
    if (replaying || confirm('Discard this unsaved recording?')) {
      cancelled = true;
      finish = 'stop';
    }
  };
  play.onclick = () => {
    const tape = saved.find(t => t.id === tapes.value);
    updateRuns();
    const total = Number(runs.value);
    if (!Number.isInteger(total) || total < 1 || total > 10) return toast('Choose 1–10 runs.');
    const connectedOnly = !!S.mail?.address && reuse.checked;
    const actions = (tape?.fills || []).map(k =>
      connectedOnly && ['email','freshDuck'].includes(k) ? 'mail' : k);
    const useMailbox = !!S.mail?.address && tape?.legacyEmail && actions.includes('email');
    if (actions.includes('mail') && !S.mail?.address)
      return toast('Connect an inbox under Inboxes before replaying.');
    const fills = [...new Set(actions.map(k => useMailbox && k === 'email' ? 'mail' : k))].map(k => ({
      duckCode:connectedOnly ? 'manually entered code' : 'verification code from fresh DuckMail (may submit immediately)', freshDuck:'new DuckMail inbox for this run', email:'generated test email', mail:'connected inbox address (' + S.mail?.address + ')', password:'saved vault password'
    })[k]);
    let note = fills.length ? '\nThis will fill your ' + fills.join(', ') + '.' : '';
    if (tape?.reports?.length) note += '\nEach Copy report pauses for your review before sending.';
    if (total > 1) note += '\nEach run opens a new browser and inbox. Forms may be submitted ' + total + ' times.';
    const times = total > 1 ? ' ' + total + ' times' : '';
    if (tape && confirm('Repeat real actions' + times + ' on ' + tape.url + '?' + note)) {
      guided.checked = !!tape.guided;
      url.value = tape.url;
      reuse.checked = false;
      run('play', useMailbox, connectedOnly, total);
    }
  };
  del.onclick = async () => {
    if (!confirm('Delete this recording from the vault?')) return;
    try { await request('delete', {id:tapes.value}); await list(); }
    catch (e) { toast(e.message); }
  };
  function paint() {
    if (!image) return;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(image, 0, 0, 390, 844);
    for (const b of boxes) {
      ctx.strokeStyle = '#fff';
      ctx.lineWidth = 5;
      ctx.strokeRect(b.x,b.y,b.w,b.h);
      ctx.strokeStyle = b.kind === 'button' ? '#7143ff' : '#008878';
      ctx.lineWidth = 3;
      ctx.strokeRect(b.x,b.y,b.w,b.h);
    }
  }
  guided.onchange = () => {
    address.textContent = guided.checked ? 'Tap outlines · Swipe to scroll' : 'Free gestures';
  };
  function choose(b) {
    if (b.kind === 'captcha') return checkpoint();
    target = b;
    $('#tl-target').textContent = b.name;
    $('#tl-origin').textContent = 'On ' + host;
    action.replaceChildren();
    const option = (key, label) => action.add(new Option(label, key));
    if (b.kind === 'button') {
      option('click',b.copy ? 'Copy · Click only' : 'Button · Click');
      if (b.copy && S.emailReady) option('copyReport','Copy · Review & Email');
      option('next','Continue / Next');
      option('submit','Submit form');
      option('toggle','Toggle / Checkbox');
      option('manual','CAPTCHA · Pause for me');
      if (b.type === 'submit') action.value = 'submit';
      if (['checkbox','radio','switch'].includes(b.type)) action.value = 'toggle';
    } else if (b.kind === 'select') {
      for (const item of b.options) {
        if (!item.disabled) option('option-' + item.index, 'Select · ' + item.label);
      }
    } else {
      if (b.email) {
        if (S.mail?.address) option('mail','Email · Connected ' + S.mail.provider + ' inbox');
        option('email','Test only · @relay.test');
        option('freshDuck','Email · Fresh DuckMail each run');
      }
      if (['text','number','tel'].includes(b.type)) {
        option('promptCode','Verification code · Ask me each run');
        option('duckCode','Verification code · Auto-fill from fresh DuckMail');
      }
      if (b.password) option('password','Password · From vault');
      option('focus','Field · Focus only');
      if (!b.password && b.type !== 'email') action.value = 'focus';
    }
    password.replaceChildren(...Object.entries(S.vault).map(([id,name]) => new Option(name,id)));
    if (b.copy && S.emailReady) action.value = 'copyReport';
    action.onchange();
    choice.showModal();
  }
  action.onchange = () => {
    const key = action.value;

    $('#tl-password-label').hidden = key !== 'password';
    $('#tl-warning').textContent = ({
      copyReport:'Click this button and open a draft. Sending requires confirmation every time.',
      click:target.copy ? (S.emailReady ? 'Click without emailing.' : 'Configure SMTP to email reports.') : '',
      password:'This site will receive the selected test password. Your vault unlock phrase stays private.',
      freshDuck:'One inbox per run. For DNS setup, add a TXT record named _relay-recorder.' + host + ' with value relay-duckmail=allow. Existing file opt-ins still work.',
      email:'This address has no public inbox. ' + (S.mail ? 'Choose the connected inbox to receive mail.' : 'Connect an inbox under Inboxes to receive mail.'),
      mail:'This site will receive ' + (S.mail?.address || '') + '.',
      manual:'Pauses for manual verification. Relay will not record your verification taps.',
      duckCode:'After Fresh DuckMail, check for one numeric code from @' + host + ' for up to 60 seconds. Filling may submit immediately. You can also enter it manually.',
      promptCode:'Paste a fresh code from your inbox each time. Relay saves only this step.',
      focus:'Focuses this field without entering text.'
    })[key] || 'Apply performs this action on the live site.';
    apply.disabled = !key || (key === 'password' && !password.value);
  };
  $('#tl-cancel').onclick = () => choice.close();
  apply.onclick = () => {
    if (mode !== 'recording' || finish || full()) return choice.close();
    if (action.value === 'manual') {
      checkpoint();
      return choice.close();
    }
    const item = {type:'control', id:target.id, action:action.value,
      ms:Math.round(performance.now()-start)};
    if (item.action === 'password') item.vault = password.value;
    if (item.action.startsWith('option-')) {
      item.index = Number(item.action.slice(7));
      item.action = 'select';
    }
    events.push(item);
    choice.close();
  };
  function position(e) {
    const r = canvas.getBoundingClientRect();
    return {x:(e.clientX-r.left)*390/r.width, y:(e.clientY-r.top)*844/r.height};
  }
  function hit(p) {
    return boxes.find(b=>p.x>=b.x && p.x<b.x+b.w && p.y>=b.y && p.y<b.y+b.h);
  }
  function add(type, e) {
    if (mode !== 'manual' && full()) {
      if (type === 'touchEnd' || type === 'touchCancel')
        events.push({type:'touchCancel', ms:Math.min(3600000, Math.round(performance.now()-start))});
      return;
    }
    const rect = canvas.getBoundingClientRect();
    const item = {type, ms:mode === 'manual' ? 0 : Math.round(performance.now()-start),
      x: Math.max(0, Math.min(389, (e.clientX - rect.left)*390/rect.width)),
      y: Math.max(0, Math.min(843, (e.clientY - rect.top)*844/rect.height))};
    if (type === 'wheel') Object.assign(item, {dx:e.deltaX, dy:e.deltaY});
    if (type === 'touchMove' && events.at(-1)?.type === type && item.ms-events.at(-1).ms < 12) return;
    events.push(item);
  }
  canvas.onpointerdown = e => {
    if ((mode === 'manual' ? manual.disabled : mode !== 'recording') || finish || (mode !== 'manual' && full()) || pointer !== null) return;
    pending = null;
    pointer = e.pointerId;
    canvas.setPointerCapture(pointer);
    save.disabled = true;
    if (guided.checked && mode !== 'manual') {
      const p = position(e);
      down = {first:p, last:p, id:hit(p)?.id, moved:false};
    } else add('touchStart',e);
  };
  canvas.onpointermove = e => {
    if (pointer !== e.pointerId) return;
    if (!guided.checked || mode === 'manual') return add('touchMove',e);
    const p = position(e);
    if (!down.moved && Math.hypot(p.x-down.first.x,p.y-down.first.y)<9) return;
    down.moved = true;
    if (!full()) events.push({type:'wheel',x:down.first.x,y:down.first.y,
      dx:down.last.x-p.x,dy:down.last.y-p.y,ms:Math.round(performance.now()-start)});
    down.last = p;
  };
  canvas.onpointerup = canvas.onpointercancel = canvas.onlostpointercapture = e => {
    if (pointer !== e.pointerId) return;
    pointer = null;
    if (guided.checked && mode !== 'manual') {
      const b = hit(position(e));
      if (e.type === 'pointerup' && !down.moved && b && b.id === down.id) pending = b;
      down = null;
      return;
    }
    add(e.type === 'pointerup' ? 'touchEnd' : 'touchCancel',e);
  };
  // Wait for the synthesized click so the original tap cannot activate the dialog.
  canvas.onclick = () => {
    if (pending && mode === 'recording' && !finish) choose(pending);
    pending = null;
  };
  canvas.oncontextmenu = e => e.preventDefault();
  canvas.onwheel = e => {
    if ((mode === 'manual' ? manual.disabled : mode !== 'recording') || finish) return;
    e.preventDefault();
    add('wheel',e);
  };
  controls('idle','Ready');
  list().catch(e=>toast(e.message));
}
