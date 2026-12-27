/* Studio Playbooks: presentation helpers (30 Nov 2026).

   Builds the readable parts of a playbook that studio_library.js places on the
   page: the swimlane flowchart (Mermaid, rendered lazily when its panel opens),
   the impact tiles (time by hand, time now, saved per run and per month), the
   linked bots, skills and scheduled tasks as clickable chips, and the step
   timeline with formatted text. Kept apart from the list and editor logic so
   either can change without the other. */
(function(){
  'use strict';
  const NL = {
    flow: 'Flow', flow_show: 'Flow tonen', flow_hint: 'Wie doet wat, in welke volgorde. Elke baan is een rol.',
    impact: 'Impact', by_hand: 'Met de hand', now: 'Nu', measured: 'gemeten', estimated: 'geschat', entered: 'ingevuld',
    saved_run: 'Bespaard per keer', per_month: 'Per maand', times_month: '× per maand', min: 'min', hours: 'u',
    no_value: 'Nog geen tijdwaarde. Vul in hoeveel tijd dit met de hand kost en hoe vaak het voorkomt, of laat de AI een schatting maken.',
    fill_in: 'Invullen', estimate: 'Schat met AI', estimating: 'AI schat…', adjust: 'Aanpassen',
    linked: 'Gekoppeld', bots: 'Bots', skills: 'Skills', tasks: 'Geplande taken', nothing_linked: 'Nog niets gekoppeld.', no_bot_skill: 'Nog geen bots of skills gekoppeld.',
    task_missing: 'Deze geplande taak is niet gevonden. Misschien heeft hij een andere naam gekregen.',
    copy: 'Kopieer', copied: 'Gekopieerd', prompt: 'Prompt voor de Super Agent',
    k_human: 'Mens', k_agent: 'Super Agent', k_bot: 'Bot', k_task: 'Geplande taak', step: 'Stap',
    saved_month_short: 'u/mnd bespaard', unknown_short: 'impact onbekend'
  };
  const EN = {
    flow: 'Flow', flow_show: 'Show flow', flow_hint: 'Who does what, in which order. Each lane is a role.',
    impact: 'Impact', by_hand: 'By hand', now: 'Now', measured: 'measured', estimated: 'estimated', entered: 'entered',
    saved_run: 'Saved per run', per_month: 'Per month', times_month: '× per month', min: 'min', hours: 'h',
    no_value: 'No time value yet. Enter how long this takes by hand and how often it happens, or let the AI estimate it.',
    fill_in: 'Fill in', estimate: 'Estimate with AI', estimating: 'AI estimating…', adjust: 'Adjust',
    linked: 'Linked', bots: 'Bots', skills: 'Skills', tasks: 'Scheduled tasks', nothing_linked: 'Nothing linked yet.', no_bot_skill: 'No bots or skills linked yet.',
    task_missing: 'This scheduled task was not found. It may have been renamed.',
    copy: 'Copy', copied: 'Copied', prompt: 'Prompt for the Super Agent',
    k_human: 'Person', k_agent: 'Super Agent', k_bot: 'Bot', k_task: 'Scheduled task', step: 'Step',
    saved_month_short: 'h/mo saved', unknown_short: 'impact unknown'
  };
  const lang = () => ((document.documentElement.lang || 'nl').toLowerCase().startsWith('en') ? 'en' : 'nl');
  const w = k => (lang() === 'en' ? EN : NL)[k] || NL[k] || k;
  const H = v => (typeof esc === 'function' ? esc(String(v ?? '')) : String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])));
  const toast = m => { if (typeof showToast === 'function') showToast(m); };
  const fmtNum = n => (n == null ? '·' : Number(n).toLocaleString(lang() === 'en' ? 'en-GB' : 'nl-NL', { maximumFractionDigits: 1 }));
  const ic = (key, size = 14) => window.SPStudio?.icon?.(key, size) || '';
  const ICON = { get human(){ return ic('human'); }, get agent(){ return ic('agent'); }, get bot(){ return ic('bot'); }, get task(){ return ic('task'); } };

  // ── Actor kind ───────────────────────────────────────────────────────────
  function actorKind(actor, links){
    const a = String(actor || '').toLowerCase().trim();
    if (!a) return 'human';
    if (/super\s*agent|\bagent\b|\bai\b/.test(a)) return 'agent';
    if (/geplande|scheduled|\btaak\b|\btask\b|cron|automati/.test(a)) return 'task';
    const bots = ((links && links.bots) || []).map(b => String(b).toLowerCase());
    if (/\bbot\b/.test(a) || bots.some(b => b && (a.includes(b) || b.includes(a)))) return 'bot';
    return 'human';
  }
  function actorPill(actor, links){
    const k = actorKind(actor, links);
    return `<span class="pbx-actor kind-${k}" title="${H(w('k_' + k))}"><span aria-hidden="true">${ICON[k]}</span>${H(actor || w('k_' + k))}</span>`;
  }

  // ── Flowchart ────────────────────────────────────────────────────────
  // A swimlane chart in plain HTML: one row per role, one column per step,
  // connectors drawn in an SVG overlay once the layout is known. On narrow
  // screens the same markup stacks into a vertical flow (CSS only).
  function lanesOf(list, links){
    const lanes = [];
    list.forEach((s, i) => {
      const name = String(s.actor || '').trim() || w('k_human');
      let lane = lanes.find(l => l.name.toLowerCase() === name.toLowerCase());
      if (!lane) { lane = { name, kind: actorKind(name, links), steps: [] }; lanes.push(lane); }
      lane.steps.push(i);
    });
    return lanes;
  }
  function flowBody(steps, links, compact){
    const list = (steps || []).filter(s => s && (s.title || s.actor));
    if (!list.length) return '';
    if (compact) {
      return `<ol class="pbx-miniflow">${list.map((s, i) => { const k = actorKind(s.actor, links); return `<li class="kind-${k}"><span class="pbx-mini-num">${i + 1}</span><span class="pbx-mini-title">${H(s.title || w('step') + ' ' + (i + 1))}</span><span class="pbx-mini-actor">${ICON[k]} ${H(s.actor || w('k_' + k))}</span></li>`; }).join('')}</ol>`;
    }
    const lanes = lanesOf(list, links);
    const n = list.length;
    const cells = lanes.map((lane, r) => {
      const head = `<div class="pbx-lane-head kind-${lane.kind}" style="grid-row:${r + 1};grid-column:1"><span aria-hidden="true">${ICON[lane.kind]}</span>${H(lane.name)}</div>`;
      const band = `<div class="pbx-lane-band kind-${lane.kind}" style="grid-row:${r + 1};grid-column:2 / span ${n}" aria-hidden="true"></div>`;
      const nodes = lane.steps.map(i => `<div class="pbx-node kind-${lane.kind} ${i === n - 1 ? 'last' : ''}" data-pbx-node="${i}" style="grid-row:${r + 1};grid-column:${i + 2};--o:${i}"><span class="pbx-node-num">${i + 1}</span><span class="pbx-node-body"><span class="pbx-node-title">${H(list[i].title || w('step') + ' ' + (i + 1))}</span><span class="pbx-node-actor">${ICON[lane.kind]} ${H(lane.name)}</span></span></div>`).join('');
      return head + band + nodes;
    }).join('');
    return `<div class="pbx-lanes-wrap"><div class="pbx-lanes" style="--pbx-steps:${n};--pbx-lanes:${lanes.length}">${cells}<svg class="pbx-wires" aria-hidden="true"></svg></div></div>`;
  }
  function flowPanel(key, steps, links, opts){
    const o = opts || {};
    const body = flowBody(steps, links, !!o.compact);
    if (!body) return '';
    let open = !!o.open;
    try { const st = JSON.parse(localStorage.getItem('sp-pbx-flow') || '{}'); if (key in st) open = !!st[key]; } catch (_e) {}
    const legend = ['human', 'agent', 'bot', 'task'].map(k => `<span class="pbx-actor kind-${k}"><span aria-hidden="true">${ICON[k]}</span>${H(w('k_' + k))}</span>`).join('');
    return `<details class="pbx-flow ${o.compact ? 'compact' : ''}" data-pbx-flow="${H(key)}" ${open ? 'open' : ''}>
      <summary><span class="om-chev" aria-hidden="true"></span><strong>${H(o.compact ? w('flow_show') : w('flow'))}</strong>${o.compact ? '' : `<span class="om-small om-muted">${H(w('flow_hint'))}</span>`}</summary>
      <div class="pbx-flow-body">${body}${o.compact ? '' : `<div class="pbx-legend">${legend}</div>`}</div></details>`;
  }
  function drawWires(lanesEl){
    const svg = lanesEl.querySelector('svg.pbx-wires');
    if (!svg) return;
    const box = lanesEl.getBoundingClientRect();
    if (!box.width || getComputedStyle(svg).display === 'none') { svg.innerHTML = ''; return; }
    svg.setAttribute('width', lanesEl.scrollWidth); svg.setAttribute('height', lanesEl.scrollHeight);
    const nodes = [...lanesEl.querySelectorAll('[data-pbx-node]')].sort((a, b) => a.dataset.pbxNode - b.dataset.pbxNode);
    let d = '';
    for (let k = 0; k < nodes.length - 1; k++) {
      const a = nodes[k].getBoundingClientRect(), b = nodes[k + 1].getBoundingClientRect();
      const x1 = a.right - box.left, y1 = a.top + a.height / 2 - box.top, x2 = b.left - box.left - 4, y2 = b.top + b.height / 2 - box.top;
      const mx = (x1 + x2) / 2;
      d += `<path d="M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}" marker-end="url(#pbxArrow)"/>`;
    }
    svg.innerHTML = `<defs><marker id="pbxArrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z"/></marker></defs>${d}`;
  }
  const observed = new WeakSet();
  function renderOpenFlows(root){
    void resolveTaskLabels(root);
    root.querySelectorAll('details.pbx-flow[open] .pbx-lanes').forEach(el => {
      requestAnimationFrame(() => drawWires(el));
      if (!observed.has(el) && typeof ResizeObserver === 'function') { observed.add(el); new ResizeObserver(() => drawWires(el)).observe(el); }
    });
  }
  function onFlowToggle(d){
    try { const st = JSON.parse(localStorage.getItem('sp-pbx-flow') || '{}') || {}; st[d.dataset.pbxFlow] = d.open; localStorage.setItem('sp-pbx-flow', JSON.stringify(st)); } catch (_e) {}
    if (d.open) renderOpenFlows(d);
  }

  // ── Impact ───────────────────────────────────────────────────────────────
  function impactBadge(im){
    if (!im || !im.known) return `<span class="pbx-impact-badge muted">⏱ ${H(w('unknown_short'))}</span>`;
    if (im.saved_hours_month != null) return `<span class="pbx-impact-badge">⏱ ${fmtNum(im.saved_hours_month)} ${H(w('saved_month_short'))}</span>`;
    return `<span class="pbx-impact-badge">⏱ −${fmtNum(im.saved_per_run)} ${H(w('min'))}</span>`;
  }
  function impactBlock(pb, editable, busy){
    const im = pb.impact || {};
    if (!im.known) {
      return `<section class="pbx-impact empty" aria-label="${H(w('impact'))}"><div><strong>${H(w('impact'))}</strong><p class="om-small om-muted">${H(w('no_value'))}</p></div>
        ${editable ? `<div class="pbx-impact-actions"><button type="button" class="sm-btn" data-pbx-value-edit>${H(w('fill_in'))}</button><button type="button" class="sm-btn primary" data-pbx-estimate ${busy ? 'disabled' : ''}>${busy ? H(w('estimating')) : ic('spark', 16) + H(w('estimate'))}</button></div>` : ''}</section>`;
    }
    const nowTag = im.now_measured ? w('measured') : (im.source === 'ai_estimate' ? w('estimated') : w('entered'));
    const beforeTag = im.source === 'ai_estimate' ? w('estimated') : w('entered');
    const tile = (label, value, unit, tag, cls) => `<div class="pbx-tile ${cls || ''}"><span class="pbx-tile-label">${H(label)}</span><span class="pbx-tile-value">${value}<small>${H(unit)}</small></span>${tag ? `<span class="pbx-tile-tag">${H(tag)}</span>` : ''}</div>`;
    const note = (pb.value && pb.value.note) ? `<p class="om-small om-muted pbx-impact-note">${H(pb.value.note)}</p>` : '';
    return `<section class="pbx-impact" aria-label="${H(w('impact'))}">
      <div class="pbx-impact-head"><strong>${H(w('impact'))}</strong>${editable ? `<span class="pbx-impact-actions"><button type="button" class="sm-btn" data-pbx-value-edit>${H(w('adjust'))}</button><button type="button" class="sm-btn" data-pbx-estimate ${busy ? 'disabled' : ''}>${busy ? H(w('estimating')) : ic('spark', 16) + H(w('estimate'))}</button></span>` : ''}</div>
      <div class="pbx-tiles">
        ${tile(w('by_hand'), fmtNum(im.minutes_before), ' ' + w('min'), beforeTag)}
        ${tile(w('now'), fmtNum(im.minutes_now), ' ' + w('min'), nowTag)}
        ${tile(w('saved_run'), fmtNum(im.saved_per_run), ' ' + w('min'), '', 'good')}
        ${tile(w('per_month'), im.saved_hours_month != null ? fmtNum(im.saved_hours_month) : '·', ' ' + w('hours'), im.per_month ? `${im.per_month}${w('times_month')}` : '', 'good strong')}
      </div>${note}</section>`;
  }

  // ── Links ────────────────────────────────────────────────────────────────
  function botTitle(name){ try { if (typeof _cronBotTitle === 'function') return _cronBotTitle(name) || name; } catch (_e) {} return name; }
  function linksBlock(links){
    const l = links || {};
    const group = (kind, icon, items, label) => (items || []).length ? `<div class="pbx-link-group"><span class="pbx-link-label">${H(label)}</span>${items.map(n => `<button type="button" class="pbx-link kind-${kind}" data-pbx-link="${kind}" data-name="${H(n)}" title="${H(n)}"><span aria-hidden="true">${icon}</span><span data-pbx-label>${H(kind === 'bot' ? botTitle(n) : n)}</span></button>`).join('')}</div>` : '';
    // The scheduled tasks have their own block (static/studio_tasks.js).
    const html = group('bot', ic('bot'), l.bots, w('bots')) + group('skill', ic('skill'), l.skills, w('skills')) + (window.SPStudioTasks ? '' : group('task', ic('task'), l.tasks, w('tasks')));
    return `<section class="pbx-links" aria-label="${H(w('linked'))}"><strong>${H(w('linked'))}</strong>${html || `<span class="om-small om-muted">${H(w(window.SPStudioTasks ? 'no_bot_skill' : 'nothing_linked'))}</span>`}</section>`;
  }
  function linkCounts(links){
    const l = links || {};
    const parts = [['bot', l.bots, 'bots'], ['skill', l.skills, 'skills'], ...(window.SPStudioTasks ? [] : [['task', l.tasks, 'tasks']])].filter(([, a]) => (a || []).length).map(([i, a, label]) => `<span title="${H(w(label) + ': ' + a.join(', '))}">${ic(i)} ${a.length}</span>`);
    return parts.length ? `<span class="pbx-counts">${parts.join('')}</span>` : '';
  }
  // The list of the bot screen: fresh for a minute and cleared when a task changes.
  async function crons(){
    try { return typeof _botJobsAll === 'function' ? await _botJobsAll() : (await api('/api/crons?all_profiles=1', { timeoutToast: false })).jobs || []; } catch (_e) { return []; }
  }
  function findJob(all, name){
    const n = String(name || '').toLowerCase().trim();
    return all.find(j => String(j.id || '').toLowerCase() === n) || all.find(j => String(j.name || '').toLowerCase().trim() === n) || all.find(j => n && String(j.name || '').toLowerCase().includes(n));
  }
  async function resolveTaskLabels(root){
    const chips = [...root.querySelectorAll('[data-pbx-link="task"]')];
    if (!chips.length) return;
    const all = await crons();
    chips.forEach(c => { const job = findJob(all, c.dataset.name); const label = c.querySelector('[data-pbx-label]'); if (job && job.name && label) label.textContent = job.name; });
  }
  async function openLink(kind, name){
    try {
      if (kind === 'skill') { if (typeof switchPanel === 'function') await switchPanel('skills'); if (typeof openSkill === 'function') await openSkill(name); return; }
      if (kind === 'bot') { if (typeof switchPanel === 'function') await switchPanel('profiles'); if (typeof openProfileDetail === 'function') openProfileDetail(name); return; }
      if (kind === 'task') {
        if (typeof switchPanel === 'function') await switchPanel('tasks');
        const listed = (typeof _cronList !== 'undefined' && Array.isArray(_cronList)) ? _cronList : [];
        const job = findJob(listed, name) || findJob(await crons(), name);
        if (job && typeof openCronDetail === 'function') openCronDetail(job); else toast(w('task_missing'));
      }
    } catch (e) { toast((e && e.message) || String(e)); }
  }

  // ── Steps ────────────────────────────────────────────────────────────────
  function md(text){
    const t = String(text || '');
    if (!t.trim()) return '';
    if (typeof renderMd === 'function') { try { return renderMd(t); } catch (_e) {} }
    return H(t).replace(/\n/g, '<br>');
  }
  function promptHtml(s, i, tryLabel, saveLabel){
    if (!s.prompt) return '';
    return `<div class="pbx-prompt"><div class="pbx-prompt-head"><span>${ic('prompts')} ${H(w('prompt'))}</span><span class="pbx-prompt-actions"><button type="button" class="sm-btn" data-pbx-copy="${i}">${H(w('copy'))}</button><button type="button" class="sm-btn" data-pb-try="${i}">${H(tryLabel)}</button><button type="button" class="sm-btn" data-pb-save-prompt="${i}">${H(saveLabel)}</button></span></div><pre>${H(s.prompt)}</pre></div>`;
  }
  function stepsHtml(pb, o){
    const opts = o || {};
    return `<ol class="pbx-steps">${(pb.steps || []).map((s, i) => {
      const k = actorKind(s.actor, pb.links);
      const done = opts.run && opts.run.done.has(i);
      const head = opts.run
        ? `<label class="pbx-check"><input type="checkbox" data-pb-done="${i}" ${done ? 'checked' : ''}><span class="pbx-step-title">${H(s.title || w('step') + ' ' + (i + 1))}</span></label>`
        : `<h3 class="pbx-step-title">${H(s.title || w('step') + ' ' + (i + 1))}</h3>`;
      return `<li class="pbx-step kind-${k} ${done ? 'done' : ''}"><div class="pbx-rail" aria-hidden="true"><span class="pbx-num">${done ? '✓' : i + 1}</span></div>
        <div class="pbx-step-body"><div class="pbx-step-head">${head}${actorPill(s.actor, pb.links)}</div>
        ${s.text ? `<div class="pbx-md">${md(s.text)}</div>` : ''}${promptHtml(s, i, opts.tryLabel || 'Chat', opts.saveLabel || 'Save')}
        ${(s.media || []).length ? `<div class="pb-media-row">${(s.media || []).map((m, j) => opts.media(m, i, j)).join('')}</div>` : ''}</div></li>`;
    }).join('')}</ol>`;
  }
  async function copyPrompt(pb, i){
    const s = (pb.steps || [])[i];
    if (!s || !s.prompt) return;
    try { await navigator.clipboard.writeText(s.prompt); toast(w('copied')); } catch (_e) { toast(s.prompt); }
  }

  window.SPPlaybookView = { w, actorKind, actorPill, flowBody, flowPanel, renderOpenFlows, onFlowToggle, impactBadge, impactBlock, linksBlock, linkCounts, openLink, stepsHtml, copyPrompt, md, fmtNum };
})();
