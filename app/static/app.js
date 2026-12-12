// Harmonic Composition front end: menus built from /api/schema, a piece script behind them, and the results.
'use strict';
const $ = (s, el = document) => el.querySelector(s);
let SCHEMA = [];
let config = {};
let last = null;

const status = (text, kind = '') => { const el = $('#status'); el.textContent = text; el.className = 'status ' + kind; };

async function api(path, options = {}) {
  const res = await fetch(path, { headers: { 'Content-Type': 'application/json' }, ...options });
  const body = res.headers.get('content-type')?.includes('json') ? await res.json() : await res.text();
  if (!res.ok) throw new Error(body?.detail || body || res.statusText);
  return body;
}

// ---- config paths
function getPath(obj, path) { return path.split('.').reduce((o, k) => (o == null ? undefined : o[k]), obj); }
function setPath(obj, path, value) {
  const keys = path.split('.'); let o = obj;
  keys.slice(0, -1).forEach(k => { if (o[k] == null || typeof o[k] !== 'object') o[k] = {}; o = o[k]; });
  if (value === undefined) delete o[keys.at(-1)]; else o[keys.at(-1)] = value;
  if (typeof renderStages === 'function') renderStages();
}

// ---- menus
function fieldControl(f) {
  const wrap = document.createElement('label'); wrap.className = 'field';
  const name = document.createElement('span'); name.textContent = f.label; wrap.append(name);
  let input;
  const value = getPath(config, f.path);
  if (f.type === 'select') {
    input = document.createElement('select');
    f.choices.forEach(([v, l]) => { const o = new Option(l, v); input.add(o); });
    if (value != null && ![...input.options].some(o => o.value === String(value))) input.add(new Option(String(value), String(value)));
    input.value = value == null ? '' : String(value);
    input.onchange = () => setPath(config, f.path, input.value);
  } else if (f.type === 'number') {
    input = document.createElement('input'); input.type = 'number'; input.min = f.min; input.max = f.max; input.step = f.step;
    input.value = value ?? '';
    input.onchange = () => setPath(config, f.path, input.value === '' ? undefined : Number(input.value));
  } else if (f.type === 'range') {
    input = document.createElement('div'); input.className = 'range';
    const r = document.createElement('input'); r.type = 'range'; r.min = f.min; r.max = f.max; r.step = f.step;
    r.value = value ?? f.min; r.setAttribute('aria-label', f.label);
    const out = document.createElement('output'); out.textContent = Number(r.value).toFixed(2);
    r.oninput = () => { out.textContent = Number(r.value).toFixed(2); setPath(config, f.path, Number(r.value)); };
    input.append(r, out);
  } else if (f.type === 'bool') {
    input = document.createElement('input'); input.type = 'checkbox'; input.checked = value !== false;
    input.onchange = () => setPath(config, f.path, input.checked);
  } else if (f.type === 'multi') {
    input = document.createElement('div'); input.className = 'multi';
    const chosen = new Set((value || []).map(String));
    f.choices.forEach(([v, l]) => {
      const lab = document.createElement('label'); const c = document.createElement('input'); c.type = 'checkbox';
      c.checked = chosen.has(v);
      c.onchange = () => { c.checked ? chosen.add(v) : chosen.delete(v);
        setPath(config, f.path, f.choices.map(x => x[0]).filter(x => chosen.has(x))); };
      lab.append(c, ' ' + l); input.append(lab);
    });
  } else if (f.type === 'textarea') {
    input = document.createElement('textarea'); input.value = value ?? '';
    input.onchange = () => setPath(config, f.path, input.value);
  } else {
    input = document.createElement('input'); input.type = 'text'; input.value = value ?? '';
    input.onchange = () => setPath(config, f.path, input.value);
  }
  wrap.append(input);
  if (f.help) { const h = document.createElement('small'); h.textContent = f.help; wrap.append(h); }
  return wrap;
}

function renderSettings() {
  const box = $('#settings');
  const open = new Set([...box.querySelectorAll('details[open]')].map(d => d.dataset.id));
  box.innerHTML = '';
  SCHEMA.forEach((sec, i) => {
    const d = document.createElement('details'); d.dataset.id = sec.id;
    d.open = open.size ? open.has(sec.id) : i === 0;
    const s = document.createElement('summary'); s.textContent = sec.label; d.append(s);
    if (sec.help) { const p = document.createElement('p'); p.className = 'help'; p.textContent = sec.help; d.append(p); }
    sec.fields.forEach(f => d.append(fieldControl(f)));
    box.append(d);
  });
}

// ---- script
async function showScript() {
  const box = $('#script'); box.disabled = true;           // no typing until the current script has arrived
  try { box.value = (await api('/api/script/dump', { method: 'POST', body: JSON.stringify({ config }) })).yaml; }
  finally { box.disabled = false; }
}
async function applyScript(text) {
  const r = await api('/api/script/parse', { method: 'POST', body: JSON.stringify({ yaml: text }) });
  config = r.config; renderSettings(); renderStages(); await showScript();
  if (GATES.slice(0, 3).some(g => authored(g.id))) selectTab('sheet');
}

// ---- results
function renderResults(r) {
  last = r;
  const base = `/runs/${r.run}/`;
  const links = [];
  if (r.files.score_pdf) links.push(`<a href="${base}${r.files.score_pdf}" target="_blank" rel="noopener">Score (PDF)</a>`);
  links.push(`<a href="${base}${r.files.midi_zip}" title="Whole-song MIDI file per part, all from bar 1: Live Arrangement View">Arrange: whole-song MIDI (zip)</a>`);
  if (r.files.live_zip) links.push(`<a href="${base}${r.files.live_zip}" title="One clip per part per section, one scene per section: Live Session View">Session: clips per section (zip)</a>`);
  if (r.files.launch_sheet) links.push(`<a href="${base}${r.files.launch_sheet}" target="_blank" rel="noopener">Launch sheet</a>`);
  links.push(`<a href="${base}${r.files.resolved}">Resolved script</a>`);
  if (r.files.groove_lab) links.push(`<a href="${base}${r.files.groove_lab}" download>Groove Lab composition (JSON)</a>`);
  if (r.files.sheet) links.push(`<a href="${base}${r.files.sheet}" target="_blank" rel="noopener">Sheet</a>`);
  $('#files').innerHTML = links.join(' · ');
  $('#score').innerHTML = r.pages.length
    ? r.pages.map((p, i) => `<img src="${base}${p}" alt="Score page ${i + 1}" loading="lazy">`).join('')
    : `<p class="muted">${r.score_skipped ? 'LilyPond is not installed on this server, so no score was engraved.' : 'No score pages.'}</p>`;
  $('#chart').textContent = r.chart;
  $('#parts').innerHTML = '<table><thead><tr><th>Part</th><th>Channel</th><th>Notes</th><th>Range (MIDI)</th><th>Kept</th></tr></thead><tbody>'
    + r.parts.map(p => `<tr><td>${esc(p.name)}</td><td>${p.channel}</td><td>${p.notes}</td><td>${p.lowest ?? '–'}–${p.highest ?? '–'}</td>`
      + `<td>${p.kept == null ? '–' : Math.round(p.kept * 100) + '%'}</td></tr>`).join('') + '</tbody></table>';
  renderPlan(r);
  renderCurves(r);
}

function renderPlan(r) {
  const W = 900, H = 170, top = 18, bottom = 34, left = 28, bars = r.bars;
  const x = b => left + (b - 1) / bars * (W - left - 8), y = lv => top + (5 - lv) / 5 * (H - top - bottom);
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Density level per phrase">`;
  for (let lv = 1; lv <= 5; lv++) svg += `<text x="4" y="${y(lv) + 4}">${lv}</text>`;
  const split = r.plan.some(p => p.sound_level != null);
  r.plan.forEach((p, i) => {
    const end = i + 1 < r.plan.length ? r.plan[i + 1].bar : bars + 1;
    const x0 = x(p.bar) + 1, w = Math.max(1, x(end) - x(p.bar) - 2);
    if (split) {
      const h = w / 2 - 0.5;
      svg += `<rect class="bar" x="${x0}" y="${y(p.sound_level)}" width="${h}" height="${y(0) - y(p.sound_level)}" opacity="0.85"><title>Bars ${p.bar}–${end - 1}: sound level ${p.sound_level} (target ${p.sound_target ?? p.target})</title></rect>`;
      svg += `<rect class="bar act" x="${x0 + h + 1}" y="${y(p.activity_level)}" width="${h}" height="${y(0) - y(p.activity_level)}" opacity="0.85"><title>Bars ${p.bar}–${end - 1}: activity level ${p.activity_level} (target ${p.activity_target ?? p.target})</title></rect>`;
    } else {
      svg += `<rect class="bar" x="${x0}" y="${y(p.level)}" width="${w}" height="${y(0) - y(p.level)}" opacity="0.8"><title>Bars ${p.bar}–${end - 1}: level ${p.level} (target ${p.target})</title></rect>`;
    }
    svg += `<line class="target" x1="${x(p.bar)}" x2="${x(end)}" y1="${y(p.target)}" y2="${y(p.target)}"/>`;
    if (p.section_start) svg += `<text x="${x(p.bar) + 2}" y="${H - 8}">${esc(p.section)}</text>`;
  });
  svg += '</svg>';
  $('#plan').innerHTML = `<div class="plan">${svg}</div><p class="muted">${split ? 'Left bar: sound level (pads, line participation). Right bar: activity level (bass, sequencers, drums, line density). ' : ''}Bars are the level used in each phrase; dashed lines are the target from the chosen shape.</p>`;
}

function renderCurves(r) {
  const c = r.curves;
  if (!c) { $('#curves').innerHTML = '<p class="muted">No curves were used. Choose a curve in the Curves menu (step 2) and generate again.</p>'; return; }
  const W = 900, H = 200, top = 12, bottom = 34, left = 28, bars = c.bars;
  const x = b => left + b / bars * (W - left - 8), y = v => top + (1 - v) * (H - top - bottom);
  const line = (vals, cls) => `<polyline class="${cls}" fill="none" points="${vals.map((v, i) => `${x(i + 0.5).toFixed(1)},${y(v).toFixed(1)}`).join(' ')}"/>`;
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Sound, activity and energy curves over the piece">`;
  [0, 0.5, 1].forEach(v => { svg += `<text x="4" y="${y(v) + 4}">${v}</text><line class="target" x1="${left}" x2="${W - 8}" y1="${y(v)}" y2="${y(v)}"/>`; });
  c.sections.forEach(s => {
    svg += `<line class="target" x1="${x(s.start)}" x2="${x(s.start)}" y1="${top}" y2="${H - bottom}"/>`;
    svg += `<text x="${x(s.start) + 2}" y="${H - 8}">${esc(s.identity)} ${s.occurrence}</text>`;
  });
  svg += line(c.curves.sound, 'c-sound') + line(c.curves.activity, 'c-activity') + line(c.curves.energy, 'c-energy') + '</svg>';
  const ids = [...new Set(Object.values(c.entries || {}))];
  const what = c.chain ? c.chain.map(e => e.entry.replace(/_/g, ' ')).join(' then ') : ids.map(e => e.replace(/_/g, ' ')).join(', ');
  const rows = c.sections.map(s => `<tr><td>${esc(s.identity)} ${s.occurrence}</td><td>${s.bars}</td><td>${s.sound.toFixed(2)}</td><td>${s.activity.toFixed(2)}</td>`
    + `<td>${s.energy.toFixed(2)}</td><td>${s.balance.toFixed(2)}</td><td>${s.order.toFixed(2)}</td><td>${s.similarity.toFixed(2)}</td></tr>`).join('');
  $('#curves').innerHTML = `<p class="muted">Curve: ${esc(what)} (${c.shape_led ? 'shape-led' : 'form-led'}${c.balance != null ? ', balance ' + esc(c.balance) : ''}). `
    + 'Lines: sound, activity and energy (the mean of the two). The curves are recorded with the piece. '
    + (c.density === 'curve' ? 'The density plan follows the energy curve.' : c.density === 'curve_split' ? 'The density plan follows sound (pads, line participation) and activity (bass, sequencers, drums, line density) separately.' : 'The density plan does not follow them (set the Density plan shape to follow a curve).') + '</p>'
    + `<div class="plan curves">${svg}</div>`
    + '<table><thead><tr><th>Section</th><th>Bars</th><th>Sound</th><th>Activity</th><th>Energy</th><th>Balance</th><th>Order</th><th>Similarity</th></tr></thead>'
    + `<tbody>${rows}</tbody></table>`;
}

const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));


// ---- stages: song and curves -> structure -> harmony -> parts, each reviewed and accepted before the next
const GATES = [
  { id: 'curves', label: 'Song and curves', tab: 'curves' },
  { id: 'structure', label: 'Structure', tab: 'structure' },
  { id: 'harmony', label: 'Harmony', tab: 'chart' },
  { id: 'parts', label: 'Parts', tab: 'score' },
];
const accepted = {};            // gate id -> the key of the settings it was accepted with
let previews = {};              // 'structure' | 'harmony' -> { keys: {gate: key}, data }
let viewGate = 'curves';

const part = (...paths) => JSON.stringify(paths.map(p => getPath(config, p) ?? null));
function keyOf(id) {
  const keys = {
    curves: () => part('piece', 'curve', 'structure.model'),
    structure: () => keyOf('curves') + part('structure', 'stages.structure_variant', 'orchestration'),
    harmony: () => keyOf('structure') + part('harmony', 'stages.harmony_variant'),
    parts: () => keyOf('harmony') + JSON.stringify(config),
  };
  return keys[id]();
}
// A stage the script itself supplies counts as accepted: written structure, written curve levels, written chords.
const AUTHORED = { curves: c => getPath(c, 'curve.curve') === 'explicit', structure: c => getPath(c, 'structure.model') === 'explicit',
  harmony: c => getPath(c, 'harmony.style') === 'chart' };
const authored = id => !!(AUTHORED[id] && AUTHORED[id](config));
function gateState(id) {
  if (authored(id)) return 'written';
  const pv = id === 'harmony' ? previews.harmony : previews.structure;
  if (accepted[id] != null) return accepted[id] === keyOf(id) ? 'accepted' : 'stale';
  return pv && pv.keys[id] === keyOf(id) ? 'previewed' : 'not run';
}
const gatesOn = () => $('#gates-on').checked;
function currentGate() { return (GATES.find(g => !['accepted', 'written'].includes(gateState(g.id))) || GATES[3]).id; }

function renderStages() {
  const bar = $('#stage-bar'); if (!bar) return;
  const cur = currentGate();
  bar.innerHTML = GATES.map((g, i) => {
    const st = gateState(g.id);
    const text = g.id === 'parts' ? (last && st !== 'stale' ? 'generated' : 'not run') : st === 'written' ? 'in the script' : st;
    return `<li class="${st} ${g.id === viewGate ? 'current' : ''}" data-gate="${g.id}" tabindex="0" role="button">`
      + `<b>${i + 1}. ${g.label}</b><span class="state">${g.id === cur ? 'up next · ' : ''}${text}</span></li>`;
  }).join('');
  bar.querySelectorAll('li').forEach(li => { li.onclick = () => { viewGate = li.dataset.gate; showGate(); renderStages(); }; });
  renderStageActions();
}

function renderStageActions() {
  const box = $('#stage-actions'); box.innerHTML = '';
  const g = viewGate, st = gateState(g);
  const btn = (label, fn, cls = '') => { const b = document.createElement('button'); b.type = 'button'; b.textContent = label;
    if (cls) b.className = cls; b.onclick = fn; box.append(b); return b; };
  const note = t => { const n = document.createElement('span'); n.className = 'note'; n.textContent = t; box.append(n); };
  if (g === 'parts') {
    note('Generate parts builds the score, MIDI files and density plan from the accepted stages.');
    return;
  }
  if (st === 'written') {
    btn('Preview', () => runPreview(g));
    note('Written in the script, so it counts as accepted. Preview it, or see the Sheet tab.');
    return;
  }
  btn(st === 'not run' || st === 'stale' ? 'Preview' : 'Refresh', () => runPreview(g));
  btn(g === 'curves' ? 'New seed' : 'New variant', () => newVariant(g));
  const ok = btn('Accept', () => acceptGate(g), 'primary');
  ok.disabled = st !== 'previewed';
  note(st === 'accepted' ? 'Accepted. Changing earlier settings will mark this stale.'
    : st === 'stale' ? 'Settings changed since this was accepted. Preview and accept again.'
    : st === 'previewed' ? 'Review it, then accept to move on, or take a new variant.' : 'Preview to see this stage.');
}

function showGate() { const g = GATES.find(x => x.id === viewGate); if (g && g.id !== 'parts') selectTab(g.tab); }

async function runPreview(gate) {
  const stage = gate === 'harmony' ? 'harmony' : 'structure';
  status('Previewing…');
  try {
    const data = await api('/api/preview', { method: 'POST', body: JSON.stringify({ config, stage }) });
    const keys = stage === 'harmony' ? { harmony: keyOf('harmony') } : { curves: keyOf('curves'), structure: keyOf('structure') };
    previews[stage] = { keys, data };
    if (stage === 'harmony') { $('#chart').textContent = data.chart; }
    else { renderStructure(data); renderCurves(data); renderPlan(data); }
    showGate(); renderStages();
    status(stage === 'harmony' ? 'Harmony previewed. Accept it to go on to parts.'
      : `Previewed ${data.bars} bars in ${data.sections.length} sections.`, 'ok');
  } catch (e) { status(e.message, 'error'); }
}

function newVariant(gate) {
  if (gate === 'curves') { setPath(config, 'piece.seed', Math.floor(Math.random() * 9000) + 1000); renderSettings(); }
  else if (gate === 'structure') setPath(config, 'stages.structure_variant', (getPath(config, 'stages.structure_variant') || 0) + 1);
  else setPath(config, 'stages.harmony_variant', (getPath(config, 'stages.harmony_variant') || 0) + 1);
  runPreview(gate);
}

function acceptGate(gate) {
  accepted[gate] = keyOf(gate);
  viewGate = currentGate(); renderStages(); showGate();
  status(viewGate === 'parts' ? 'All three stages accepted. Choose Generate parts.' : `Accepted. Next: ${GATES.find(g => g.id === viewGate).label}.`, 'ok');
}

const PALETTE = ['#2f5d8a', '#8a4f2f', '#3f7a4f', '#7a3f6f', '#6a6a2a', '#2f7a7a', '#8a2f4f', '#4f4f8a'];
function renderStructure(r) {
  const W = 900, left = 28, right = 8, bars = r.bars, x = b => left + b / bars * (W - left - right);
  const ids = [...new Set(r.sections.map(s => s.identity))];
  const colour = id => PALETTE[ids.indexOf(id) % PALETTE.length];
  const yBlock = 6, hBlock = 40, yCurve = 70, hCurve = 90, yDens = 190, hDens = 70, H = yDens + hDens + 24;
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Structure timeline: sections, phrases, curves and density plan">`;
  r.sections.forEach(s => {
    svg += `<rect class="sec" x="${x(s.start)}" y="${yBlock}" width="${x(s.start + s.bars) - x(s.start)}" height="${hBlock}" fill="${colour(s.identity)}"><title>${esc(s.identity)} ${s.occurrence}: bars ${s.start + 1}–${s.start + s.bars} (${s.bars} bars, phrases ${s.phrases.join('+')})</title></rect>`;
    const w = x(s.start + s.bars) - x(s.start);
    if (w > 34) svg += `<text class="lab" x="${x(s.start) + 4}" y="${yBlock + 16}">${esc(s.identity)} ${s.occurrence}</text><text class="lab" x="${x(s.start) + 4}" y="${yBlock + 32}">${s.bars}</text>`;
    let b = s.start; s.phrases.slice(0, -1).forEach(n => { b += n; svg += `<line class="phr" x1="${x(b)}" x2="${x(b)}" y1="${yBlock + 24}" y2="${yBlock + hBlock}"/>`; });
    svg += `<text x="${x(s.start) + 2}" y="${yDens + hDens + 16}">${s.start + 1}</text>`;
  });
  const yv = v => yCurve + (1 - v) * hCurve;
  const c = r.curves;
  if (c) {
    [0, 0.5, 1].forEach(v => { svg += `<text x="4" y="${yv(v) + 4}">${v}</text><line class="plan target" x1="${left}" x2="${W - right}" y1="${yv(v)}" y2="${yv(v)}"/>`; });
    const line = (vals, cls) => `<polyline class="${cls}" points="${vals.map((v, i) => `${x(i + 0.5).toFixed(1)},${yv(v).toFixed(1)}`).join(' ')}"/>`;
    svg += line(c.curves.sound, 'c-sound') + line(c.curves.activity, 'c-activity') + line(c.curves.energy, 'c-energy');
  } else svg += `<text x="${left}" y="${yCurve + 30}">No curve chosen (Curves menu).</text>`;
  const yl = lv => yDens + (5 - lv) / 5 * hDens;
  const split = (r.plan || []).some(p => p.sound_level != null);
  (r.plan || []).forEach((p, i) => {
    const end = i + 1 < r.plan.length ? r.plan[i + 1].bar : bars + 1;
    const x0 = x(p.bar - 1) + 1, w = Math.max(1, x(end - 1) - x(p.bar - 1) - 2);
    if (split) { const h = w / 2 - 0.5;
      svg += `<rect class="dens" x="${x0}" y="${yl(p.sound_level)}" width="${h}" height="${yDens + hDens - yl(p.sound_level)}"><title>Bars ${p.bar}–${end - 1}: sound level ${p.sound_level}</title></rect>`;
      svg += `<rect class="dens act" x="${x0 + h + 1}" y="${yl(p.activity_level)}" width="${h}" height="${yDens + hDens - yl(p.activity_level)}"><title>Bars ${p.bar}–${end - 1}: activity level ${p.activity_level}</title></rect>`;
    } else svg += `<rect class="dens plain" x="${x0}" y="${yl(p.level)}" width="${w}" height="${yDens + hDens - yl(p.level)}"><title>Bars ${p.bar}–${end - 1}: level ${p.level}</title></rect>`;
  });
  svg += `<text x="4" y="${yDens + 10}">5</text><text x="4" y="${yDens + hDens}">0</text></svg>`;
  const legend = '<div class="legend"><span>Top: sections (colour = identity, ticks = phrases, number = bars)</span>'
    + (c ? '<span><i style="background:#1f6f8b"></i>sound</span><span><i style="background:#b5651d"></i>activity</span><span><i style="background:currentColor"></i>energy</span>' : '')
    + `<span>Bottom: density level per phrase${split ? ' (left sound, right activity)' : ''}, five-level scale</span></div>`;
  const rows = r.sections.map(s => `<tr><td>${esc(s.identity)} ${s.occurrence}</td><td>${s.start + 1}</td><td>${s.bars}</td><td>${s.phrases.join(' + ')}</td></tr>`).join('');
  const target = r.length_target && r.length_target !== r.bars ? ` (asked for ${esc(r.length_target)})` : '';
  $('#structure').innerHTML = `<p class="muted">${r.bars} bars${target}, ${esc(r.meter)}, ${esc(r.tempo)} bpm, ${esc(r.key)}, seed ${esc(r.seed)}.</p>`
    + `<div class="timeline">${svg}</div>${legend}`
    + '<table><thead><tr><th>Section</th><th>Starts at bar</th><th>Bars</th><th>Phrases</th></tr></thead>'
    + `<tbody>${rows}</tbody></table>`;
}

// ---- sheet: the one-page view of a script (sections, chords, curves, density levels)
let sheetKey = null, sheetHtml = '';
async function drawSheet() {
  const key = JSON.stringify(config);
  $('#sheet-note').textContent = 'Drawing…';
  try {
    sheetHtml = (await api('/api/sheet', { method: 'POST', body: JSON.stringify({ config }) })).html;
    $('#sheet-frame').srcdoc = sheetHtml; sheetKey = key;
    $('#sheet-note').textContent = 'Drawn from the current settings.';
  } catch (e) { $('#sheet-note').textContent = ''; status(e.message, 'error'); }
}

// ---- actions
async function generate() {
  if (gatesOn() && currentGate() !== 'parts') {
    viewGate = currentGate(); renderStages(); showGate();
    status(`Review the stages first: ${GATES.find(g => g.id === viewGate).label} is next. Untick "Review each stage" to skip.`, 'error'); return;
  }
  const b = $('#generate'); b.disabled = true; status('Generating…');
  try {
    const t0 = performance.now();
    const r = await api('/api/generate', { method: 'POST', body: JSON.stringify({ config, score: true }) });
    renderResults(r); renderStages();
    const secs = ((performance.now() - t0) / 1000).toFixed(1);
    if (r.export_error) status(`Generated ${r.bars} bars in ${secs} s. ${r.export_error}`, 'error');
    else status(`Generated ${r.bars} bars in ${secs} s.` + (r.exported ? ` Copied to ${r.exported}.` : ''), 'ok');
  } catch (e) { status(e.message, 'error'); } finally { b.disabled = false; }
}

async function loadList() {
  const ex = await api('/api/examples'); const sel = $('#examples');
  ex.forEach(n => sel.add(new Option(n, n)));
  const saved = await api('/api/pieces'); const s2 = $('#saved');
  [...s2.options].slice(1).forEach(o => o.remove());
  saved.forEach(p => s2.add(new Option(`${p.name} (${p.modified.slice(0, 16).replace('T', ' ')})`, p.name)));
}

function selectTab(name) {
  document.querySelectorAll('.tabs button').forEach(b => b.setAttribute('aria-selected', String(b.dataset.tab === name)));
  document.querySelectorAll('.tab').forEach(p => { p.hidden = p.dataset.panel !== name; });
  if (name === 'script') showScript().catch(e => status(e.message, 'error'));
  if (name === 'sheet' && sheetKey !== JSON.stringify(config)) drawSheet();
}

async function init() {
  const h = await api('/health');
  $('#version').textContent = `app ${h.version} · engine ${h.engine}` + (h.lilypond ? '' : ' · no LilyPond');
  const s = await api('/api/schema');
  SCHEMA = s.sections; config = s.defaults; renderSettings();
  await loadList();
  document.querySelectorAll('.tabs button').forEach(b => { b.onclick = () => selectTab(b.dataset.tab); });
  $('#generate').onclick = generate;
  $('#gates-on').onchange = renderStages;
  renderStages();
  $('#apply-script').onclick = () => applyScript($('#script').value).then(() => status('Script applied.', 'ok')).catch(e => status(e.message, 'error'));
  $('#refresh-script').onclick = () => showScript();
  $('#draw-sheet').onclick = drawSheet;
  $('#download-sheet').onclick = async () => {
    if (sheetKey !== JSON.stringify(config)) await drawSheet();
    if (!sheetHtml) return;
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([sheetHtml], { type: 'text/html' }));
    a.download = (String(config.piece?.title || 'piece').replace(/[^A-Za-z0-9]+/g, '_') || 'piece') + '_sheet.html'; a.click();
    URL.revokeObjectURL(a.href);
  };
  $('#examples').onchange = async e => {
    if (!e.target.value) return;
    try { await applyScript((await api('/api/examples/' + encodeURIComponent(e.target.value))).yaml); status(`Loaded example ${e.target.value}.`, 'ok'); }
    catch (err) { status(err.message, 'error'); } e.target.value = '';
  };
  $('#saved').onchange = async e => {
    if (!e.target.value) return;
    try { await applyScript((await api('/api/pieces/' + encodeURIComponent(e.target.value))).yaml);
      $('#save-name').value = e.target.value; status(`Opened ${e.target.value}.`, 'ok'); }
    catch (err) { status(err.message, 'error'); } e.target.value = '';
  };
  $('#save').onclick = async () => {
    const name = $('#save-name').value.trim() || String(config.piece?.title || '').trim();
    if (!name) { status('Give the script a name first.', 'error'); return; }
    try { const y = (await api('/api/script/dump', { method: 'POST', body: JSON.stringify({ config }) })).yaml;
      await api('/api/pieces/' + encodeURIComponent(name), { method: 'PUT', body: JSON.stringify({ yaml: y }) });
      await loadList(); status(`Saved ${name}.`, 'ok'); }
    catch (e) { status(e.message, 'error'); }
  };
  $('#upload').onchange = async e => {
    const f = e.target.files[0]; if (!f) return;
    try { await applyScript(await f.text()); status(`Loaded ${f.name}.`, 'ok'); } catch (err) { status(err.message, 'error'); }
    e.target.value = '';
  };
  $('#download-script').onclick = async () => {
    const y = (await api('/api/script/dump', { method: 'POST', body: JSON.stringify({ config }) })).yaml;
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([y], { type: 'text/yaml' }));
    a.download = (String(config.piece?.title || 'piece').replace(/[^A-Za-z0-9]+/g, '_') || 'piece') + '.yaml'; a.click();
    URL.revokeObjectURL(a.href);
  };
  status('Ready. Choose settings or load an example, then Generate.');
}

init().catch(e => status('Could not start: ' + e.message, 'error'));
