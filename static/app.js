"use strict";
const $ = s => document.querySelector(s),
  modal = $("#modal"),
  root = $("#root");
const paths = {
  grid: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  flow: "M3 3h7v6H3z M14 15h7v6h-7z M6 9v6q0 3 3 3h5 M17 4v6 M14 7h6",
  rec: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  clock: "M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v5l3 2",
  users: "M16 21v-2a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v2 M13 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M17 4q6 3 0 6M18 14q4 1 4 6",
  mail: "M3 5h18v14H3z M3 6l9 7 9-7",
  vault: "M5 10h14v11H5z M8 10V7a4 4 0 0 1 8 0v3 M12 14v3",
  gear: "M10 3h4l1 2 2 1 3-.2 2 3.4-2 2v2l2 2-2 3.4-3-.2-2 1-1 2h-4l-1-2-2-1-3 .2-2-3.4 2-2v-2l-2-2L4 5.8l3 .2 2-1z M15.4 12a3.4 3.4 0 1 1-6.8 0 3.4 3.4 0 1 1 6.8 0",
  out: "M9 4H4v16h5 M9 12h12m-5-5 5 5-5 5",
  moon: "M21 13A9 9 0 0 1 11 3a9 9 0 1 0 10 10",
  bell: "M5 17h14l-1.5-4V9a5.5 5.5 0 0 0-11 0v4zM10 20q2 2 4 0",
  plus: "M5 12h14M12 5v14",
  x: "M6 6l12 12M18 6 6 18",
  right: "m9 6 6 6-6 6",
  arrow: "M4 12h16M14 6l6 6-6 6",
  play: "M6 4l14 8-14 8z",
  pause: "M8 5v14M16 5v14",
  stop: "M5 5h14v14H5z",
  menu: "M3 5h18M3 12h18M3 19h18",
  check: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M8 12l3 3 5-6",
  shield: "M12 2l8 3v6q0 7-8 11-8-4-8-11V5zM9 11l2 2 4-4",
  chart: "M4 20h16M6 16v-5m6 5V4m6 12v-8",
  orbit: "M19 12a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M6 11Q-5 25 14 14T18 6",
  grove: "M4 20 15 9M7 17C-2 5 15 6 20 3c1 17-8 18-13 14z",
  github: "M6 8 2 12l4 4m12-8 4 4-4 4M14 4l-4 16",
  edit: "m4 16 13-13 4 4L8 20l-5 1zM14 6l4 4",
  up: "m6 15 6-6 6 6",
  down: "m6 9 6 6 6-6",
  undo: "M4 11h10a6 6 0 0 1 0 12M10 5l-6 6 6 6",
  redo: "M20 11H10a6 6 0 0 0 0 12M14 5l6 6-6 6",
  more: "M4 12h1m6 0h1m6 0h1",
  alert: "M12 3 2 21h20z M12 10v4m0 3v.3",
  eye: "M2 12Q12-3 22 12 12 27 2 12z M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  flash: "M14 2 4 14h7l-1 8L20 9h-7z",
  folder: "M3 5h7l2 2h9v13H3z"
};

function icon(i) {
  return i ? '<svg aria-hidden="true" viewBox="0 0 24 24" fill="' + (i === 'play' ? 'currentColor' : 'none') + '" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><path d="' + paths[i] + '"/></svg>' : ''
}

function esc(v) {
  return String(v ?? '').replace(/[&<>"']/g, x => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;'
  } [x]))
}

function btn(a, t, i = '', c = '', id = '', title = '') {
  return '<button type="button" class="' + c + '" data-a="' + a + '" data-id="' + esc(id) + '" title="' + esc(title || t) + '" aria-label="' + esc(title || t) + '">' + icon(i) + esc(t) + '</button>'
}
const plain = (a, i, title, id = '') => btn(a, '', i, 'plain', id, title);
const nav = {
  overview: ['grid', 'Overview'],
  flows: ['flow', 'Workflows'],
  studio: ['rec', 'Live recorder'],
  runs: ['clock', 'Run history'],
  accounts: ['users', 'Accounts'],
  inbox: ['mail', 'Inboxes'],
  vault: ['vault', 'Secure vault'],
  settings: ['gear', 'Settings']
};
const cap = s => s[0].toUpperCase() + s.slice(1),
  site = s => '<span class="site ' + s + '">' + icon(s) + '</span>';
const stage = r => '<span class="pill ' + r.state + '">' + cap(r.state) + '</span>';
const when = t => new Date(t * 1000).toLocaleString(undefined, {
  month: 'short',
  day: 'numeric',
  hour: 'numeric',
  minute: '2-digit'
});
const elapsed = s => Math.floor(s / 60) + 'm ' + Math.floor(s % 60) + 's';
const details = obj => Object.entries(obj).map(([k, v]) => '<div class="detail between"><span class="muted">' + esc(k) + '</span><b>' + esc(v) + '</b></div>').join('');
const options = (arr, value) => arr.map(a => {
  let [v, t] = Array.isArray(a) ? a : [a, a];
  return '<option value="' + esc(v) + '" ' + (v === value ? 'selected' : '') + '>' + esc(t) + '</option>'
}).join('');
modal.addEventListener('close', () => {
  if (!modal.open) modal.replaceChildren()
});
const brand = '<div class="brand"><img alt="" src="/static/mark.svg">Relay</div>';
let S, page = '',
  draft, undo = [],
  redo = [],
  toastTimer, showBoxes = true,
  frame, scrollTimer, busy = false,
  alerted = '',
  sound, seq = 0;

function toast(txt) {
  if (modal.open) {
    $('#err').textContent = txt;
    return
  }
  const el = $('#toast');
  el.textContent = txt;
  el.style.display = 'block';
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.style.display = 'none', 4000)
}

function popup(title, html) {
  modal.innerHTML = '<div class="between"><h2>' + esc(title) + '</h2>' + plain('close', 'x', 'Close') + '</div><div class="stack">' + html + '<div id="err" class="error"></div></div>';
  if (!modal.open) modal.showModal()
}
async function api(action, data = {}) {
  const res = await fetch('/api/' + action, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-Relay': '1'
    },
    body: JSON.stringify(data)
  });
  const json = await res.json();
  if (json.locked) {
    S = json;
    login();
    return null
  }
  if (!res.ok) throw Error(json.error || 'Request failed');
  return json
}

function login() {
  modal.close();
  modal.replaceChildren();
  draft = null;
  frame = null;
  undo = [];
  redo = [];
  root.innerHTML = '<div class="card login stack">' + brand + '<h2>Unlock your workspace</h2><p>Your vault is encrypted on this VM.</p><form class="stack" id="login"><label>Private passphrase<input type="password" required autocomplete="current-password" name="password"></label><button class="primary">Unlock dashboard</button></form></div>'
}

function go(p) {
  document.body.classList.remove('opened');
  if (location.hash === '#' + p) render();
  else location.hash = p
}

function head(title, sub, buttons = '') {
  return '<div class="heading"><div><h1>' + esc(title) + '</h1><p>' + esc(sub) + '</p></div><div class="actions">' + buttons + '</div></div>'
}

function section(t, p, count = '') {
  return '<div class="between section"><div class="row"><h2>' + t + '</h2>' + (count !== '' ? '<span class="count">' + count + '</span>' : '') + '</div>' + (p ? btn('go', 'View all', 'arrow', 'link', p) : '') + '</div>'
}

function row(k) {
  return '<a class="menu ' + (page === k ? 'active' : '') + '" href="#' + k + '">' + icon(nav[k][0]) + nav[k][1] + '</a>'
}

function shell() {
  root.innerHTML = '<div id="shade" data-a="menu"></div><aside>' + brand + '<div class="group">Workspace</div>' + ['overview', 'flows', 'studio', 'runs'].map(row).join('') + '<div class="group">Resources</div>' + ['accounts', 'inbox', 'vault'].map(row).join('') + '<div class="aside-end">' + row('settings') + '<div class="account"><span class="avatar">' + (S.demo ? 'D' : 'P') + '</span><div class="grow">' + (S.demo ? 'Demo workspace' : 'Private workspace') + '<small>' + (S.demo ? 'Synthetic data' : 'Vault unlocked') + '</small></div>' + (S.demo ? '' : plain('logout', 'out', 'Lock workspace')) + '</div></div></aside><main><header class="top"><div class="row crumb">' + btn('menu', '', 'menu', 'mobile plain', '', 'Open navigation') + '<span class="desktop">Workspace</span><span class="desktop">' + icon('right') + '</span><b>' + nav[page][1] + '</b></div><div class="row"><div class="row server"><span class="live"></span>VM online</div>' + plain('theme', 'moon', 'Toggle dark mode') + plain('bell', 'bell', 'Notifications') + '</div></header><div id="content"></div></main>'
}

function cards(flows) {
  return '<div class="grid">' + flows.map(f => {
    const path = [
      ['mail', 'Email'],
      ['vault', 'Sign up'],
      ['shield', 'Verify'],
      ['chart', 'Results']
    ].map(([i, t]) => '<div class="node"><span>' + icon(i) + '</span><small>' + t + '</small></div>').join('<div class="edge"></div>');
    return '<article class="card workflow"><div class="row wf-head">' + site(f.site) + '<div class="grow"><h3>' + esc(f.name) + '</h3><small>' + f.site + '.test &nbsp; · &nbsp; ' + f.steps.length + ' steps' + (f.repeat > 1 ? ' · ' + f.repeat + ' runs' : '') + '</small></div>' + plain('options', 'more', 'Workflow options', f.id) + '</div><div class="path ' + f.site + '">' + path + '</div><div class="between wf-foot">' + btn('edit', 'Edit steps', 'edit', 'plain', f.id) + '<div class="row">' + btn('record', 'Record', 'rec', 'small', f.id) + btn('run', f.repeat > 1 ? 'Run × ' + f.repeat : 'Run', 'play', 'primary small', f.id) + '</div></div></article>'
  }).join('') + '</div>'
}

function table(runs) {
  return '<div class="card table">' + (!runs.length ? '<div class="empty">No runs yet. Choose Run on a workflow to begin.</div>' : '<div class="tr"><span>Workflow</span><span>Account</span><span>Status</span><span>Duration</span><span>Started</span><span></span></div>' + runs.map(r => '<div role="button" tabindex="0" class="tr" data-a="detail" data-id="' + r.id + '"><div class="row">' + site(r.flow.site) + '<b>' + esc(r.flow.name) + (r.total > 1 ? ' · ' + r.number + '/' + r.total : '') + '</b></div><span class="muted">' + esc(r.address) + '</span>' + stage(r) + '<span>' + elapsed(r.updated - r.started) + '</span><span class="muted">' + when(r.started) + '</span>' + icon('right') + '</div>').join('')) + '</div>'
}

function controls(r) {
  let a = '';
  if (['running', 'waiting', 'interactive'].includes(r.state)) a += btn('control', 'Pause', 'pause', '', 'pause');
  if (['paused', 'challenge'].includes(r.state)) {
    a += btn('control', 'Resume', 'play', 'primary', 'resume');
    if (r.stage === 'verify') a += btn('control', 'Retry delivery', 'mail', '', 'retry')
  }
  if (r.state === 'interactive') a += btn('control', ['record', 'map'].includes(r.mode) ? 'Save & finish' : 'Finish', 'check', 'primary', 'finish');
  return a + btn('control', 'Skip', '', '', 'skip') + btn('control', 'Stop', 'stop', 'danger', 'stop')
}

function progress(r) {
  if (!r) return '';
  let total = r.flow.steps.length;
  return '<div class="card pad run"><div class="between"><div class="row">' + site(r.flow.site) + '<h3>' + esc(r.flow.name) + '</h3>' + stage(r) + '</div><small>' + (r.total > 1 ? 'Run ' + r.number + ' of ' + r.total : cap(r.mode)) + ' · ' + r.index + (r.mode === 'run' || r.mode === 'check' ? ' / ' + total : '') + ' steps · ' + elapsed(Date.now() / 1000 - r.started) + '</small></div><p>' + esc(r.message) + '</p>' + (r.mode === 'run' ? '<progress value="' + r.index + '" max="' + total + '"></progress>' : '') + '<div class="actions">' + (page === 'studio' ? '' : btn('go', 'Live browser', 'eye', 'soft', 'studio')) + controls(r) + '</div></div>'
}

function overview() {
  const n = S.runs.filter(r => r.state === 'completed').length;
  let metrics = [
    ['flows', 'flow', '', 'Workflows', S.flows.length],
    ['runs', 'check', 'green', 'Completed runs', n],
    ['accounts', 'users', 'blue', 'Accounts', S.accounts.length + Number(!!S.github)],
    ['runs', 'alert', 'amber', 'Needs attention', Number(['paused', 'challenge'].includes(S.active?.state)) + Number(!!S.mail?.paused)]
  ];
  return head('Overview', 'Monitor workflows, browser sessions and account checks.', btn('go', 'Open recorder', 'rec', '', 'studio') + btn('new', 'New workflow', 'plus', 'primary')) +
    progress(S.active) + '<div class="grid stats">' + metrics.map(([p, i, c, t, v]) => '<button class="stat" data-a="go" data-id="' + p + '"><span class="tile ' + c + '">' + icon(i) + '</span><span><small>' + t + '</small><strong>' + v + '</strong></span></button>').join('') + '</div>' +
    section('Workflows', 'flows', S.flows.length) + cards(S.flows.slice(0, 2)) + section('Recent runs', 'runs') + table(S.runs.slice(0, 5))
}

function timeline(steps, edit = false) {
  return steps.map((s, i) => '<div class="steps"><span class="index">' + (i + 1) + '</span><div class="grow">' + esc(S.ops[s.op]) + (s.value ? '<small>' + esc(s.op === 'password' ? S.vault[s.value] : s.value) + '</small>' : '') + '</div>' + (edit ? plain('up', 'up', 'Move up', i) + plain('down', 'down', 'Move down', i) + plain('change', 'edit', 'Edit step', i) + plain('delete', 'x', 'Delete step', i) : icon('check')) + '</div>').join('') || '<p class="empty">Your recorded actions will appear here.</p>'
}

function editor() {
  let f = draft;
  return head(f.id ? 'Edit workflow' : 'New workflow', f.site + '.test · Synthetic registration', btn('cancel', 'Cancel') + btn('save', 'Save workflow', 'check', 'primary')) +
    '<div class="editor"><div class="card pad"><div class="between"><h2>Workflow steps</h2><div class="row">' + plain('undo', 'undo', 'Undo') + plain('redo', 'redo', 'Redo') + btn('add', 'Add step', 'plus', 'soft') + '</div></div>' + timeline(f.steps, true) + '</div><div class="card pad stack"><h2>Configuration</h2><label>Name<input id="fname" maxlength="60" value="' + esc(f.name) + '"></label><label>Total signup runs<input type="number" id="repeat" min="1" max="20" step="1" value="' + (f.repeat || 1) + '"></label><small>1–20 sequential runs. Each gets a new synthetic inbox. Stop cancels all remaining runs.</small><label>Test scenario<select id="scenario">' + options([
      ['normal', 'Standard signup'],
      ['challenge', 'Manual CAPTCHA'],
      ['missing', 'Missing email'],
      ['expired', 'Expired code']
    ], f.scenario) + '</select></label><div class="grid"><label>Delay (sec)<input id="delay" type="number" min="0" max="600" value="' + f.delay + '"></label><label>Timeout (sec)<input id="timeout" type="number" min="1" max="600" value="' + f.timeout + '"></label></div><h3>Collect on completion</h3><div>' + S.fields.map(t => '<label class="detail"><input type="checkbox" name="field" ' + (f.fields.includes(t) ? 'checked' : '') + ' value="' + t + '"> ' + t + '</label>').join('') + '</div><p>Only local test sites support replay. The inbox is checked every second during verification.</p></div></div>'
}

function syncDraft() {
  draft.name = $('#fname').value;
  draft.scenario = $('#scenario').value;
  for (let k of ['delay', 'timeout', 'repeat']) draft[k] = Number($('#' + k).value);
  draft.fields = Array.from(document.querySelectorAll('[name=field]:checked'), el => el.value)
}

function stepInput(op, v = '') {
  if (op === 'report') return '<label>Copy this test result<select id="value">' + options(S.reportFields.filter(k => draft.fields.includes(k)), v) + '</select></label><p>Place this step after Collect account details. ' + emailInfo() + '</p>'

  if (op === 'password') return '<label>Vault reference<select id="value">' + options(Object.entries(S.vault), v) + '</select></label>';
  if (op === 'region') return '<label>Region<select id="value">' + options(['Europe', 'Americas', 'Asia Pacific'], v) + '</select></label>';
  if (op === 'name' || op === 'scroll') return '<label>' + (op === 'scroll' ? 'Vertical position (pixels)' : 'Workspace name · non-sensitive text only') + '<input id="value" maxlength="45" type="' + (op === 'scroll' ? 'number' : 'text') + '" value="' + esc(v) + '"></label>';
  return '<p>' + ({
    email: 'Use the address generated for this test session.',
    code: 'Check the synthetic inbox every second. Real verification remains manual.',
    read: 'Read selected account values from the test page.'
  } [op] || 'Applies to this test site only.') + '</p>'
}

function editStep(i) {
  const s = draft.steps[i] || {
    op: 'join'
  };
  popup('Workflow step', '<label>Action<select id="op">' + options(Object.entries(S.ops), s.op) + '</select></label><div id="settings">' + stepInput(s.op, s.value) + '</div>' + btn('apply', 'Apply step', 'check', 'primary', i));
  $('#op').onchange = () => $('#settings').innerHTML = stepInput($('#op').value)
}

function siteLibrary() {
  if (S.demo) return '';
  return '<div class="card pad stack"><h3>Your websites</h3><p>Start from an HTTPS page on a site you own. Actions run on the real page.</p>' +
    btn('recOpen', 'Record my site', 'rec', 'primary') +
    S.recordings.map(item => '<div class="stack"><b>' + esc(item.name) + '</b><small>' +
      esc(item.url) + ' · ' + item.count + ' steps</small><div class="row">' +
      btn('recReplay', 'Replay', 'play', 'soft', item.id) +
      btn('recDelete', 'Delete', 'x', 'small', item.id) + '</div></div>').join('') +
      '</div>'
}

function siteStudio(recording) {
  return head('Live recorder', recording.url, btn('recSave', 'Save recording', 'check', 'primary') +
    btn('recStop', 'Close', 'x')) +
    '<div class="editor"><div class="stack"><div class="card"><div class="row wrap wf-foot">' +
    plain('recUp', 'up', 'Scroll up') + plain('recDown', 'down', 'Scroll down') +
    btn('recRefresh', 'Refresh view', 'eye', 'small') +
    btn('recPreview', recording.interactive ? 'Interactive preview' : 'Page preview', 'grid', 'small') +
    (recording.interactive ? btn('recLiveZoom', 'Zoom in', 'plus', 'small') : '') +
    '</div><div id="siteView" class="frame boxes" aria-live="polite">Loading browser…</div>' +
    '<div class="pad"><a target="_blank" rel="noopener noreferrer" href="' + esc(recording.url) + '">Open original page in browser ↗</a>' +
    '<small> Separate session · actions here won’t be recorded.</small></div></div>' +
    '<div class="note" id="recHelp">Tap an outlined control to interact. Use disposable test data only. Actions can submit forms and change this site.</div></div>' +
    '<div class="card pad stack"><h3>' + esc(recording.status) + '</h3>' +
    recording.steps.map((step, i) => '<div>' + (i+1) + '. ' + esc(step.kind) + ' · ' + esc(step.label) + '</div>').join('') +
    '</div></div>'
}

let siteTargets = [], frameRequest = 0;

async function blankFrame(src) {
  const image = new Image();
  image.src = src;
  await image.decode();
  const canvas = document.createElement('canvas');
  canvas.width = 140;
  canvas.height = 135;
  const ctx = canvas.getContext('2d');
  ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
  const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
  for (let i = 4; i < pixels.length; i += 4) {
    if (Math.abs(pixels[i] - pixels[0]) > 10 ||
        Math.abs(pixels[i+1] - pixels[1]) > 10 ||
        Math.abs(pixels[i+2] - pixels[2]) > 10) return false;
  }
  return true
}
async function sitePreview() {
  if (S.recording?.interactive) return siteFrame('preview');
  const el = $('#siteView');
  if (!el) return;
  const request = ++frameRequest;
  siteTargets = [];
  el.className = 'publicPreview';
  $('#recHelp').textContent = 'Read-only preview. To enable interactive preview on your site, upload the file under Record my site and start again.';
  el.parentElement.querySelectorAll('[data-a="recUp"],[data-a="recDown"]').forEach(b => b.disabled = true);
  el.innerHTML = '<div class="note">Loading mobile preview…</div>';
  try {
    const result = await api('recorder', {op:'preview', session:S.recording.id});
    if (!result || !el.isConnected || request !== frameRequest) return;
    const src = 'data:image/jpeg;base64,' + result.image;
    if (await blankFrame(src)) throw Error('No visible content.');
    if (!el.isConnected || request !== frameRequest) return;
    el.innerHTML = '<div class="between wf-foot"><b>Read-only preview</b>' +
      btn('recZoom', 'Zoom in', 'plus', 'small') +
      '</div><div class="previewScroll"><img alt="Mobile page preview"></div>';
    el.querySelector('img').src = src
  } catch (error) {
    if (request === frameRequest) el.textContent = 'Preview unavailable. Open the original page below to view it directly.'
  }
}

async function siteFrame(op = 'frame') {
  const el = $('#siteView');
  if (!el) return;
  try {
    const request = ++frameRequest;
    const session = S.recording.id;
    const active = () => el.isConnected && request === frameRequest && S?.recording?.id === session;
    siteTargets = [];
    const live = S.recording.interactive;
    el.className = live ? 'livePreview' : 'frame boxes';
    if (live) $('[data-a="recLiveZoom"]').textContent = 'Zoom in';
    el.parentElement.querySelectorAll('[data-a="recUp"],[data-a="recDown"]').forEach(b => b.disabled = false);
    $('#recHelp').textContent = 'Tap outlined controls to record actions. Use disposable test data only. Actions can submit forms and change this site.';
    if (live) $('#recHelp').textContent = 'Interactive preview · Tap an outlined control to record it. Test text is saved. Never type secrets.';
    el.textContent = 'Loading browser…';
    let result;
    for (const delay of [0, 500, 1200, 2200]) {
      if (delay) await new Promise(resolve => setTimeout(resolve, delay));
      if (!active()) return;
      result = await api('recorder', {op, session});
      if (!result || !active()) return;
      const blank = await blankFrame('data:image/jpeg;base64,' + result.image);
      if (!active()) return;
      if (!blank) break;
      if (delay === 2200) {
        if (!live) return sitePreview();
        el.textContent = 'No visible content yet. Refresh the view or open the original page.';
        return
      }
      el.textContent = 'Waiting for the page to render…'
    }
    siteTargets = result.boxes;
    const {width, height} = result.viewport || {width:560, height:540};
    const surface = live ? document.createElement('div') : el;
    if (live) {
      surface.className = 'frame boxes';
      el.replaceChildren(surface)
    }
    surface.innerHTML = '<img alt="Site browser" draggable="false" src="data:image/jpeg;base64,' + result.image + '">' +
      result.boxes.map((box, i) => '<button class="hit" data-a="recTap" data-id="' + i +
        '" title="' + esc(box.label) + '" aria-label="' + esc(box.label) +
        '" style="left:' + 100*box.x/width + '%;top:' + 100*box.y/height + '%;width:' + 100*box.w/width + '%;height:' + 100*box.h/height + '%"></button>').join('')
  } catch (error) {
    el.textContent = 'Could not display the page. Try Refresh view or open the original page. ' + error.message
  }
}

async function recorderAction(a, id) {
  const run = (op, data={}) => send('recorder', {op, session:S.recording?.id, ...data}, 'studio');
  if (a === 'recOpen') {
    popup('Record my site', '<label>Starting URL<input id="recURL" type="url" required placeholder="https://staging.example.com/signup"></label><p>Enter a page on your site. Recording starts when it opens.</p><details><summary>Enable interactive preview for external assets</summary><p>Upload <a href="/static/relay-recorder.txt" download="relay-recorder.txt">relay-recorder.txt</a> to <code>/.well-known/relay-recorder.txt</code> on your site once. Relay checks it automatically.</p></details><p id="recLoading" role="status"></p>' +
      btn('recStart', 'Start recording', 'play', 'primary'));
    $('#recURL').focus();
    $('#recURL').onkeydown = e => {
      if (e.key === 'Enter' && !e.isComposing) {
        e.preventDefault();
        $('[data-a="recStart"]').click()
      }
    };
  } else if (a === 'recStart') {
    const input = $('#recURL'), status = $('#recLoading');
    if (input.value.trim() && !input.value.includes('://')) input.value = 'https://' + input.value.trim();
    if (!input.reportValidity()) return;
    status.textContent = 'Opening site…';
    try { await run('start', {url:input.value}) }
    finally { status.textContent = '' }
  } else if (a === 'recSave') {
    popup('Save recording', '<label>Name<input id="recName" maxlength="60"></label>' + btn('recFinish', 'Save', 'check', 'primary'))
  } else if (a === 'recFinish') return run('save', {name:$('#recName').value});
  else if (a === 'recStop') {
    if (confirm('Close the browser and discard unsaved steps?')) return run('stop')
  } else if (a === 'recReplay') {
    if (confirm('Replay all steps in a fresh browser? This can submit forms again.')) {
      popup('Replaying recording', '<p>Waiting for the site…</p>');
      try { await run('replay', {key:id}) } finally { modal.close() }
    }
  } else if (a === 'recDelete') {
    if (confirm('Delete this recording?')) return run('delete', {key:id})
  } else if (a === 'recPreview') return sitePreview();
  else if (a === 'recLiveZoom') {
    const zoom = $('#siteView').classList.toggle('magnified');
    $('[data-a="recLiveZoom"]').textContent = zoom ? 'Fit width' : 'Zoom in'
  } else if (a === 'recZoom') {
    const zoom = $('.previewScroll').classList.toggle('zoomed');
    $('[data-a="recZoom"]').textContent = zoom ? 'Fit width' : 'Zoom in'
  } else if (a === 'recRefresh') return siteFrame();
  else if (a === 'recUp' || a === 'recDown') return run('scroll', {value:a === 'recUp' ? -380 : 380});
  else if (a === 'recTap') {
    const box = siteTargets[id];
    if (box.kind === 'click') return run('tap', {key:box.id});
    const fields = {
      fill:'<label>Fill with<select id="recRole"><option value="fill">Test text</option><option value="email">Generated email</option><option value="password">Generated password</option><option value="code">Mailpit code</option></select></label><label>Test text (saved with recording)<input id="recValue" maxlength="200"></label><p>Never enter secrets or personal data.</p>',
      select:'<select id="recValue">' + options(box.choices) + '</select>',
      email:'<p>Use a fresh @relay.test address for this browser session.</p>',
      password:'<p>Use a generated temporary password for this session.</p>',
      code:'<p>Wait up to 30 seconds for a test code from this site in Mailpit.</p>'
    };
    popup(box.label, fields[box.kind] + btn('recFill', 'Apply and record', 'check', 'primary', box.id));
    if ($('#recRole') && S.recording.interactive) {
      $('#recValue').focus();
      $('#recValue').onkeydown = e => {
        if (e.key === 'Enter' && !e.isComposing) {
          e.preventDefault();
          $('[data-a="recFill"]').click()
        }
      }
    }
    if ($('#recRole')) $('#recRole').onchange = e => {
      $('#recValue').disabled = e.target.value !== 'fill';
      if ($('#recValue').disabled) $('#recValue').value = ''
    }
  } else if (a === 'recFill') return run('tap', {key:id, role:$('#recRole')?.value, value:$('#recValue')?.value})
}

function studio() {
  if (S.recording) return siteStudio(S.recording);
  if (!S.demo && !S.active) return touchStudio() + siteLibrary();
  const r = S.active;
  if (!r) return head('Live recorder', 'Select a test workflow and explore its browser controls.', btn('new', 'New workflow', 'plus', 'primary')) +
    '<div class="stack">' + siteLibrary() + (S.runs.length ? '<div class="card pad between"><div class="row wrap">' + stage(S.runs[0]) + '<b>' + esc(S.runs[0].flow.name) + '</b><span class="muted">' + esc(S.runs[0].message) + '</span></div>' + btn('detail', 'View results', 'arrow', 'link', S.runs[0].id) + '</div>' : '') + '<div class="note">Record captures actions in order. Use the menu on a workflow to map controls, browse freely or preview saved hitboxes.</div>' + cards(S.flows) + '</div>';
  const live = ['challenge', 'interactive', 'paused'].includes(r.state);
  const info = {
    record: 'Tap the highlighted controls to record actions. Scroll with the wheel, a swipe or the arrows.',
    map: 'Select a hitbox to assign its role. Use Browse to move to another screen.',
    preview: 'Inspect saved mappings without submitting the form.',
    browse: 'Browse the local site. Switch to Map to label a control.'
  };
  return head('Live browser', r.flow.site + '.test / ' + r.stage + ' · ' + r.address) + progress(r) +
    '<div class="editor"><div class="stack">' + (live ? '<div class="card"><div class="between wf-foot"><b>' + cap(r.mode) + ' mode</b><div class="row">' + (['map', 'browse'].includes(r.mode) ? btn('switch', r.mode === 'map' ? 'Browse' : 'Map', 'eye', 'soft') : '') + btn('boxes', 'Hitboxes', 'grid', 'small') + plain('scroll', 'up', 'Scroll up', '-230') + plain('scroll', 'down', 'Scroll down', '230') + '</div></div><div id="frame" class="frame empty">Loading browser…</div></div>' : '<div class="card empty">' + icon('flash') + ' ' + esc(r.message) + '</div>') +
    (r.mode === 'map' ? btn('recognize', 'Suggest button label with local OCR', 'eye') : '') + '<div class="note">' + (r.state === 'challenge' ? 'Complete the shape challenge in this browser, then select Resume.' : info[r.mode] || 'Running in an isolated Playwright browser.') + '</div></div>' +
    '<div class="card pad"><h2>Session steps</h2>' + timeline(r.events.map(e => ({
      op: e[1]
    }))) + (r.result.Status ? details(r.result) : '') + '</div></div>'
}
async function refreshFrame() {
  const el = $('#frame'),
    r = S.active;
  if (!el || !r) return;
  try {
    const result = await api('frame', {
      id: r.id
    });
    if (!result || !el.isConnected) return;
    frame = result;
    el.className = 'frame' + (showBoxes ? ' boxes' : '');
    el.innerHTML = '<img alt="Live test browser" draggable="false" src="data:image/png;base64,' + frame.image + '">' + frame.boxes.map((b, i) => {
      const label = r.flow.labels[b.key] || b.field || b.label || S.ops[b.key];
      return '<button class="hit ' + (r.flow.labels[b.key] ? 'mapped' : b.key === 'password' || b.key === 'code' ? 'secret' : '') + '" data-a="hit" data-id="' + i + '" title="' + esc(label) + '" aria-label="' + esc(label) + '" style="left:' + b.x / 5.6 + '%;top:' + b.y / 5.4 + '%;width:' + b.w / 5.6 + '%;height:' + b.h / 5.4 + '%"></button>'
    }).join('');
    let offset = 0,
      ty;

    function queue(d) {
      offset += d;
      clearTimeout(scrollTimer);
      scrollTimer = setTimeout(() => {
        if (el.isConnected) act('scroll', String(Math.round(offset)));
        offset = 0
      }, 130)
    }
    el.onwheel = e => {
      e.preventDefault();
      queue(e.deltaY)
    };
    el.ontouchstart = e => {
      ty = e.touches[0].clientY
    };
    el.ontouchmove = e => {
      queue(ty - e.touches[0].clientY);
      ty = e.touches[0].clientY
    };
  } catch (e) {
    el.textContent = 'Resume to reconnect to the browser.'
  }
}

function siteChecks() {
  if (S.demo) return '';
  const cards = Object.entries(S.sites).map(([name, last]) =>
    '<div class="card pad stack"><h3>' + esc(name) + '</h3>' +
    (last ? '<small>' + esc(last.url) + ' · ' + when(last.checked) + '</small><p>' + esc(last.result) + '</p>' : '') +
    (S.signupSites.includes(name) ? btn('register', 'Register test account', 'play', 'primary', name) :
      btn('sitecheck', 'Check code field', 'play', 'primary', name)) + '</div>');
  const last = S.latestSignup;
  return '<div class="card pad stack"><h3>Test signup</h3>' +
    '<p>Register one account on your staging site with Mailpit. Email the result, plan, region and renewal as a .txt file.</p>' +
    (S.emailReady ? btn('openSignup', 'New signup test', 'plus', 'primary') :
      '<div class="note">Run <code>sh vm.sh setup</code> on the VM to configure outgoing email.</div>') +
    (last ? '<h3>Latest report</h3><p>' + esc(last.result) + '</p><div>' +
      last.body.split('\n').map(line => '<div>' + esc(line) + '</div>').join('') +
      '</div><small>' + esc(last.delivery) + ' · ' + esc(last.recipient) + '</small>' : '') +
    '</div>' + (cards.length ? '<h2>Configured sites</h2><div class="grid">' + cards.join('') + '</div>' : '')

}

function accounts() {
  const a = S.accounts.map(a => '<div class="card pad stack"><div class="between"><div class="row">' + site(a.site) + '<div><h3>' + esc(a.address) + '</h3><small>' + when(a.checked) + '</small></div></div>' + btn('check', 'Check again', 'play', 'small', a.id) + '</div><div>' + details(a.result) + '</div></div>');
  if (S.github) a.unshift('<div class="card pad stack"><div class="between"><div class="row">' + site("github") + '<h3>' + esc(S.github.login) + '</h3></div>' + btn('refresh', 'Check again', 'play', 'small') + '</div><div>' + details(S.github.result) + '</div>' + btn('disconnect', 'Disconnect', '', 'danger', 'github') + '</div>');
  return head('Accounts', 'Review saved account checks and restore an isolated session.', S.demo || S.github ? '' : btn('connect', 'Connect GitHub', 'plus', 'primary')) + siteChecks() + (S.alert ? '<p>' + esc(S.alert) + '</p>' : '') + (S.device ? '<div class="note">Enter <b>' + esc(S.device) + '</b> at <a href="https://github.com/login/device" target="_blank" rel="noopener">GitHub device login</a>. Waiting for consent…</div>' : '') + (a.length ? '<div class="grid">' + a.join('') + '</div>' : '<div class="card empty">Run a workflow to see its saved account here.</div>')
}

function privateNote() {
  return '<div class="note">The demo uses synthetic data. Start private mode on your VM to enable real services and private passwords.</div>'
}

const mailSites = {'Mail.tm':'https://mail.tm/en/', DuckMail:'https://www.duckmail.sbs/en', 'Mail.gw':'https://mail.gw/'};
let mailStatus = {};
function inbox() {
  const m = S.mail;
  const providers = (S.mailProviders || ['Mail.tm']).map(p =>
    '<div class="card pad stack"><div class="between"><h3>' + esc(p) + '</h3><small>' +
    esc(mailStatus[p] || 'Unchecked') + '</small></div><div class="actions">' +
    btn('newmail', 'Create inbox', 'plus', 'primary', p, 'Create ' + p + ' inbox') +
    btn('existingMail', 'Connect existing', 'mail', 'soft', p, 'Connect existing ' + p + ' inbox') +
    '</div></div>').join('');
  const current = m && '<div class="card pad stack"><h3>' + esc(m.provider) + ' · ' + esc(m.address) +
    '</h3><p>' + esc(m.status) + '</p><div class="actions"><a class="btn" href="' +
    mailSites[m.provider] + '" rel="noopener" target="_blank">Open ' + esc(m.provider) + '</a>' +
    btn('listen','Reconnect') + (m.paused ? btn('ack','I completed verification','check','primary') : '') +
    btn('disconnect','Disconnect','','danger','mail') + '</div><small>Save your login before disconnecting to choose another provider. Disconnecting removes the local link only.</small></div>';
  return head('Inboxes', 'One connected inbox at a time. Verification stays manual.') +
    '<div class="stack">' + (S.demo ? privateNote() : (current || '') +
      '<div class="card pad stack"><h3>Temporary inboxes</h3><p>Check public domains without sharing credentials. Availability does not guarantee delivery.</p>' +
      btn('mailAvailability','Check availability','refresh','soft') +
      (m ? S.mailProviders.map(p => '<small>' + esc(p) + ' · ' + esc(mailStatus[p] || 'Unchecked') + '</small>').join('') : '') +
      '</div>' + (m ? '' : providers)) +
    '<div class="card pad"><h3>Test inboxes</h3>' + S.runs.filter(r => r.mode !== 'check').map(r => '<div class="detail between"><div class="row">' + icon('mail') + esc(r.address) + '</div><small>' + (r.events.some(e => e[1] === 'code') ? 'Test delivery received' : r.state === 'waiting' ? 'Waiting for test delivery' : 'No delivery recorded') + '</small></div>').join('') + '</div></div>'
}

function vault() {
  return head('Secure vault', 'Only named references appear in recorded steps.', S.demo ? '' : btn('newpass', 'Add test password', 'plus', 'primary')) +
    '<div class="stack">' + (S.demo ? privateNote() : '') + '<div class="card pad">' + Object.values(S.vault).map(t => '<div class="between detail"><div class="row">' + icon('vault') + esc(t) + '</div><span class="pill completed">Encrypted</span></div>').join('') + '</div><p>Use dedicated test credentials. Passwords can be assigned only to the two synthetic sites.</p></div>'
}

function emailInfo() {
  if (S.demo) return 'Demo mode saves a preview in Run history. No email is sent.';
  return S.emailReady ? 'One email per run goes to the recipient saved in the private vault.' : 'Stop the private server and run python server.py email to configure SMTP.';
}

function settings() {
  return head('Settings', 'Manage your local workspace.') + '<div class="card pad stack">' +
    '<div class="detail"><h3>Email reports</h3><p>' + emailInfo() + '</p></div>' +
    '<div class="between detail"><b>Appearance</b>' + btn('theme', 'Toggle theme', 'moon') + '</div>' +
    '<div class="between detail"><div><b>Challenge alerts</b><p>While this dashboard is open, play a tone and request browser notifications.</p></div>' + btn('notify', 'Enable alerts', 'bell') + '</div>' +
    '<div class="detail">' + details({
      Workspace: S.demo ? 'Synthetic demo' : 'Private',
      Browser: 'Chromium · single session',
      Storage: 'AES-256-GCM',
      Verification: 'Manual on real sites'
    }) + '</div>' +
    (S.demo ? privateNote() : btn('logout', 'Lock workspace', 'out')) + '</div>'
}

function render() {
  if (!S || S.locked) return;
  page = location.hash.slice(1);
  if (!Object.hasOwn(nav, page)) page = S.demo ? 'overview' : 'accounts';
  if (page !== 'flows') draft = null;
  shell();
  $('#content').innerHTML = ({
    overview,
    flows: () => draft ? editor() : head('Workflows', 'Build and replay browser sessions on the local test sites.', btn('new', 'New workflow', 'plus', 'primary')) + cards(S.flows),
    studio,
    runs: () => head('Run history', 'Select any run for its step history and results.') + progress(S.active) + table(S.runs),
    accounts,
    inbox,
    vault,
    settings
  })[page]();
  if ($('#touchloop')) mountTouchloop();
  else if (page === 'studio') S.recording ? siteFrame() : refreshFrame()
}

function alerts() {
  const r = S.active;
  const key = r && ['challenge', 'paused'].includes(r.state) ? r.id + r.updated : S.mail?.paused ? S.mail.status : '';
  if (key && key !== alerted) {
    const msg = r && ['challenge', 'paused'].includes(r.state) ? r.message : S.mail.status;
    toast(msg);
    if (sound) {
      try {
        const t = sound.createOscillator(),
          gain = sound.createGain();
        gain.gain.value = .055;
        t.connect(gain);
        gain.connect(sound.destination);
        t.start();
        t.stop(sound.currentTime + .22)
      } catch {}
      if (window.Notification?.permission === 'granted') {
        try {
          new Notification('Relay', {
            body: msg
          })
        } catch {}
      }
    }
  }
  alerted = key
}
async function send(action, x = {}, destination) {
  const next = await api(action, x);
  if (!next) return;
  S = next;
  modal.close();
  alerts();
  if (destination && location.hash !== '#' + destination) go(destination);
  else render()
}

function edits() {
  syncDraft();
  undo.push(structuredClone(draft.steps));
  redo = []
}

function assign(op) {
  popup(S.ops[op], stepInput(op) + '<label>Label for this control<input id="role" maxlength="40" value="' + esc(S.active.flow.labels[op] || S.ops[op]) + '"></label>' + btn('assign', 'Apply', 'check', 'primary', op))
}
async function action(a, id) {
  if (/^rec[A-Z]/.test(a)) return recorderAction(a, id);
  const r = S.active,
    flow = S.flows.find(f => f.id === id),
    i = Number(id);
  if (a === 'close') {
    modal.close();
    return
  }
  if (a === 'menu') {
    document.body.classList.toggle('opened');
    return
  }
  if (a === 'go') {
    modal.close();
    go(id);
    return
  }
  if (a === 'theme') {
    localStorage.relayTheme = document.documentElement.classList.toggle('dark') ? 'dark' : 'light';
    return
  }
  if (a === 'bell') {
    popup('Notifications', '<p>' + (r ? esc(r.message) : 'No active runs require attention.') + '</p>' + (r ? btn('go', 'Open live browser', 'eye', 'soft', 'studio') : '') + (S.mail ? btn('go', S.mail.status, 'mail', 'soft', 'inbox') : '') + btn('go', 'Notification settings', 'gear', '', 'settings'));
    return
  }
  if (a === 'notify') {
    sound = new AudioContext();
    await sound.resume();
    if (window.Notification) await Notification.requestPermission();
    toast('Sound enabled for this tab. Browser alerts follow device permissions.');
    return
  }
  if (a === 'new') {
    popup('New workflow', '<p>Choose a local test site to start with an editable signup template.</p>' + ['orbit', 'grove'].map(s => btn('template', cap(s) + (s === 'orbit' ? ' · Single code field' : ' · Six individual digits'), s, '', s)).join(''));
    return
  }
  if (a === 'edit' || a === 'template') {
    draft = structuredClone(flow || S.flows.find(f => f.site === id));
    undo = [];
    redo = [];
    if (a === 'template') {
      delete draft.id;
      draft.name = cap(id) + ' workflow ' + (S.flows.length + 1);
      draft.labels = {};
      draft.scenario = 'normal';
      draft.repeat = 1;
      draft.steps = ['join', 'email', 'password', 'submit', 'code', 'verify', 'read'].map(op => ({
        op,
        value: op === 'password' ? 'default' : ''
      }))
    }
    modal.close();
    go('flows');
    return
  }
  if (a === 'options') {
    popup(flow.name, [
      ['edit', 'Edit steps', 'edit'],
      ['browse', 'Browse site', 'eye'],
      ['map', 'Map elements', 'grid'],
      ['preview', 'Preview hitboxes', 'shield'],
      ['record', 'Record replacement', 'rec']
    ].map(([k, t, g]) => btn(k, t, g, '', id)).join(''));
    return
  }
  if (a === 'cancel') {
    draft = null;
    render();
    return
  }
  if (a === 'save') {
    syncDraft();
    if (!Number.isInteger(draft.repeat) || draft.repeat < 1 || draft.repeat > 20) {
      toast('Choose 1 to 20 total runs.');
      return
    }
    const next = await api('save', {
      flow: draft
    });
    if (next) {
      S = next;
      draft = null;
      render();
      toast('Workflow saved')
    }
    return
  }
  if (a === 'add' || a === 'change') {
    syncDraft();
    editStep(a === 'add' ? draft.steps.length : i);
    return
  }
  if (['apply', 'up', 'down', 'delete', 'undo', 'redo'].includes(a)) {
    if (a === 'undo' || a === 'redo') {
      syncDraft();
      let [u, v] = a === 'undo' ? [undo, redo] : [redo, undo];
      if (u.length) {
        v.push(draft.steps);
        draft.steps = u.pop()
      }
    } else {
      edits();
      const l = draft.steps;
      if (a === 'apply') {
        l[i] = {
          op: $('#op').value,
          value: $('#value')?.value || ''
        };
        modal.close()
      } else if (a === 'delete') l.splice(i, 1);
      else {
        const j = i + (a === 'up' ? -1 : 1);
        if (l[j])[l[j], l[i]] = [l[i], l[j]]
      }
    }
    render();
    return
  }
  if (a === 'detail') {
    const q = S.runs.find(q => q.id === id);
    popup(q.flow.name, '<div class="between">' + stage(q) + '<small>' + when(q.started) + '</small></div><p>' + esc(q.message) + '</p><div>' + details(q.result) + '</div>' + (q.report ? '<div class="note"><b>Email · ' + esc(q.report.state) + '</b><br>' + esc(q.report.body).replace('\n', '<br>') + '</div>' : '') + '<h3>Executed steps</h3><div>' + timeline(q.events.map(e => ({
      op: e[1]
    }))) + '</div>' + (q.id === r?.id ? btn('go', 'Live browser', 'eye', 'primary', 'studio') : ''));
    return
  }
  if (['map', 'browse', 'preview', 'record', 'run'].includes(a)) {
    if (a === 'run' && flow.steps.some(s => s.op === 'report') && !S.demo) {
      if (!S.emailReady) {
        popup('Set up email', '<p>' + emailInfo() + '</p>');
        return
      }
      popup('Send test results?', '<p>This workflow sends ' + (flow.repeat || 1) + ' email(s) to your configured recipient. Only the selected test result and run number are included.</p>' + btn('sendrun', 'Run and send', 'mail', 'primary', id));
      return
    }
    if (a === 'record') {
      popup('Start a recording', '<p>Saving this recording replaces the workflow’s steps. Stop without saving to keep your current version. Use synthetic values only.</p>' + btn('confirm', 'Start recording', 'rec', 'primary', id));
      return
    }
    return send('begin', {
      id,
      mode: a
    }, 'studio')
  }
  if (a === 'sendrun') return send('begin', {
    id,
    mode: 'run'
  }, 'studio');
  if (a === 'confirm') return send('begin', {
    id,
    mode: 'record'
  }, 'studio');
  if (a === 'control' && id === 'finish' && r.mode === 'record' && !Object.keys(r.result).length) {
    popup('Save partial recording?', '<p>The workflow still needs a final collection step. Finish editing the steps before replaying it.</p>' + btn('finishpartial', 'Save draft', 'check', 'primary'));
    return
  }
  if (a === 'finishpartial') return send('control', {
    id: r.id,
    op: 'finish'
  }, 'flows');
  if (a === 'control') return send('control', {
    id: r.id,
    op: id
  }, ['finish', 'skip', 'stop'].includes(id) ? 'runs' : 'studio');
  if (a === 'recognize') {
    const res = await api('recognize', {
      id: r.id
    });
    if (!res) return;
    const guess = res.suggestion;
    if (!guess) {
      toast('No readable static button here. Select a hitbox manually.');
      return
    }
    popup('Local OCR suggestion', '<p>Only the test button was sent to local Tesseract. Review the suggestion before saving.</p><label>Button label<input id="role" maxlength="40" value="' + esc(guess.label) + '"></label>' + btn('label', 'Save label', 'check', 'primary', guess.key));
    return
  }
  if (a === 'switch') return send('switch', {
    id: r.id
  });
  if (a === 'boxes') {
    showBoxes = !showBoxes;
    $('#frame')?.classList.toggle('boxes', showBoxes);
    return
  }
  if (a === 'scroll' && frame) {
    const value = String(Math.min(2000, Math.max(0, frame.scroll + i)));
    if (r.mode === 'record' && r.state === 'interactive') return send('step', {
      id: r.id,
      op: 'scroll',
      value
    });
    return send('move', {
      id: r.id,
      value
    })
  }
  if (a === 'hit') {
    const b = frame.boxes[i],
      op = b.key;
    if (op === 'human') return send('control', {
      id: r.id,
      op: 'human',
      arg: frame.boxes.slice(0, i).filter(b => b.key === 'human').length
    });
    if (r.mode === 'preview') {
      toast(r.flow.labels[op] || S.ops[op]);
      return
    }
    if (r.mode === 'map') {
      popup('Map control', '<p>Detected action · ' + esc(S.ops[op]) + '</p><label>Element type<input id="role" maxlength="40" list="roles" value="' + esc(r.flow.labels[op] || S.ops[op]) + '"></label><datalist id="roles">' + options([...Object.values(S.ops), 'Email', 'Password', 'Verification field', 'Submit button', 'Notification', 'Ignore']) + '</datalist><p>Labels describe controls. Each test control keeps its fixed behavior.</p>' + btn('label', 'Save label', 'check', 'primary', op));
      return
    }
    if (['name', 'region', 'password', 'email', 'code'].includes(op)) {
      assign(op);
      return
    }
    if (op === 'submit') {
      popup('Create synthetic account?', '<p>This will submit the form to ' + r.flow.site + '.test only.</p>' + btn('submit', 'Create test account', 'check', 'primary'));
      return
    }
    return send('step', {
      id: r.id,
      op
    })
  }
  if (a === 'label' || a === 'assign') {
    const next = await api('label', {
      id: r.id,
      key: id,
      text: $('#role').value
    });
    if (!next) return;
    if (a === 'assign') return send('step', {
      id: r.id,
      op: id,
      value: $('#value')?.value || ''
    });
    S = next;
    modal.close();
    render();
    return
  }
  if (a === 'submit') return send('step', {
    id: r.id,
    op: 'submit'
  });
  if (a === 'mailAvailability') {
    const button = $('[data-a="mailAvailability"]');
    button.disabled = true;
    button.textContent = 'Checking…';
    try {
      const result = await api('mailAvailability', {});
      if (result) { mailStatus = result; render(); }
    } finally {
      button.disabled = false;
      button.textContent = 'Check availability';
    }
    return
  }
  if (a === 'existingMail' || a === 'newmail') {
    const existing = a === 'existingMail';
    popup((existing ? 'Connect existing ' : 'Create ') + id + ' inbox',
      '<p>Use a dedicated password for ' + esc(id) + '. Keep your own copy. Relay saves the login in your encrypted vault.</p>' +
      (existing ? '<label>Email address<input id="mailAddress" type="email" autocomplete="off" required></label>' : '') +
      '<label>' + (existing ? 'Password' : 'Dedicated password · 16+ characters') +
      '<input type="password" id="secret" autocomplete="off" required></label>' +
      btn(existing ? 'connectMail' : 'mail', existing ? 'Connect inbox' : 'Create inbox', 'mail', 'primary', id));
    return
  }
  if (a === 'connectMail' || a === 'mail') {
    const address = $('#mailAddress');
    if ((address && !address.reportValidity()) || !$('#secret').reportValidity()) return;
    return send(a, {provider:id, address:address?.value.trim(), password:$('#secret').value})
  }
  if (a === 'newpass') {
    popup('Add a test password', '<label>Reference name<input id="name" maxlength="35"></label>' +
      '<label>Dedicated password · 12+ characters<input type="password" id="secret" autocomplete="new-password"></label>' +
      btn('vault','Save password','vault','primary'));
    return
  }
  if (a === 'vault') return send(a, {name:$('#name').value, password:$('#secret').value});
  if (a === 'openSignup') {
    popup('New signup test', '<label>Signup URL<input type="url" id="signupUrl" placeholder="https://staging.example.com/signup" required></label>' +
      '<label>Report email<input type="email" id="signupRecipient" placeholder="you@example.com" required></label>' +
      '<label>Copy result and email (optional)<select id="signupField">' + options(S.reportFields, S.latestSignup?.field || 'Status') + '</select></label>' +
      '<p>Use a site you own that sends test mail to this VM’s Mailpit. The report excludes passwords and codes.</p>' +
      btn('quickSignup', 'Register and email report', 'mail', 'primary'));
    $('#signupUrl').value = S.latestSignup?.url || '';
    $('#signupRecipient').value = S.latestSignup?.recipient || '';
    return
  }
  if (a === 'quickSignup') {
    const url = $('#signupUrl'), recipient = $('#signupRecipient');
    if (!url.reportValidity() || !recipient.reportValidity()) return;
    const button = $('[data-a="quickSignup"]');
    button.disabled = true;
    button.textContent = 'Running test and sending report…';
    try {
      await send(a, {url: url.value, recipient: recipient.value, field: $('#signupField').value})
    } finally {
      button.disabled = false;
      button.textContent = 'Register and email report'
    }
    return
  }
  if (a === 'register') {
    if (!confirm('Create and verify one test account on ' + id + '?')) return;
    popup('Registering test account', '<p>Waiting for signup, Mailpit delivery and site confirmation. This can take a minute.</p>');
    try {
      await send(a, {name: id})
    } finally {
      modal.close()
    }
    return
  }
  if (a === 'sitecheck') return send(a, {name: id});
  if (a === 'connect') {
    popup('Authorize GitHub', '<p>Use your OAuth app with device flow enabled. Only read:user is requested.</p><label>Client ID<input id="client"></label>' + btn('github', 'Request device code', 'github', 'primary'));
    return
  }
  if (a === 'github') return send(a, {
    client: $('#client').value
  });
  if (a === 'disconnect') return send(a, {
    service: id
  });
  if (a === 'logout') {
    S = await api(a);
    draft = null;
    undo = [];
    redo = [];
    frame = null;
    login();
    return
  }
  if (['ack', 'check', 'listen', 'refresh'].includes(a)) return send(a, {
    id
  }, a === 'check' ? 'studio' : undefined)
}
async function act(a, id) {
  if (busy) return;
  busy = true;
  seq++;
  try {
    await action(a, id)
  } catch (e) {
    toast(e.message)
  } finally {
    busy = false
  }
}
document.addEventListener('click', e => {
  const t = e.target.closest('[data-a]');
  if (t) act(t.dataset.a, t.dataset.id)
});
document.addEventListener('keydown', e => {
  if (e.target.matches('.tr') && e.key === 'Enter') e.target.click()
});
document.addEventListener('submit', async e => {
  e.preventDefault();
  if (e.target.id === 'login') try {
    S = await api('login', {
      password: e.target.elements.password.value
    });
    render()
  } catch (e) {
    toast(e.message)
  }
});
window.onhashchange = () => {
  document.body.classList.remove('opened');
  render();
  window.scrollTo(0, 0)
};
async function init() {
  document.documentElement.classList.toggle('dark', localStorage.relayTheme === 'dark');
  try {
    const res = await api('state');
    if (res) S = res;
    else if (S.demo) S = await api('login');
    render()
  } catch (e) {
    toast(e.message)
  }
}
setInterval(async () => {
  if (!S || S.locked || busy || modal.open || draft || $('#touchloop[data-active], #tl-inbox:not([hidden]), #tl-reuse:checked')) return;
  const fast = ['running', 'starting', 'waiting'].includes(S.active?.state);
  if (!fast && Date.now() - (window.lastCheck || 0) < 5000) return;
  window.lastCheck = Date.now();
  const n = seq;
  try {
    const state = await api('state');
    if (!state || n !== seq || busy || modal.open || draft) return;
    if (JSON.stringify(S) !== JSON.stringify(state) || fast) {
      const completed = S.active && !state.active;
      S = state;
      render();
      alerts();
      if (completed) toast(S.runs[0].message)
    }
  } catch {
    toast('Connection interrupted. Retrying…')
  }
}, 850);
init();
