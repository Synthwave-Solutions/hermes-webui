// Task scripts editor: read and edit the script of a scheduled task and every
// file it calls, with an AI revision step that always goes through a diff.
// Backend: api/cron_scripts.py (cron admins only). Entry: openCronScriptEditor(jobId).
(function(){
  'use strict';
  const T = (k, fb) => (typeof t === 'function' && t(k) && t(k) !== k) ? t(k) : fb;
  const E = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const toast = (m, type) => { try { if (typeof showToast === 'function') showToast(m, 3500, type); } catch(_){} };

  let S = null; // editor state

  async function call(path, body, timeoutMs){
    const opts = body
      ? {method:'POST', body: JSON.stringify(body), timeoutMs: timeoutMs || 60000, retries: 0, timeoutToast: false}
      : {timeoutMs: timeoutMs || 60000, fresh: true};
    return api(path, opts);
  }

  function fileState(path){ return S && S.files.find(f => f.path === path); }
  function isDirty(f){ return f && typeof f.buffer === 'string' && f.buffer !== f.content; }
  function anyDirty(){ return !!(S && S.files.some(isDirty)); }

  function statusLabel(st){
    return ({
      missing: T('cron_scripts_missing', 'bestand ontbreekt'),
      too_large: T('cron_scripts_too_large', 'te groot om hier te tonen'),
      binary: T('cron_scripts_binary', 'binair bestand'),
      hidden: T('cron_scripts_hidden', 'afgeschermd (gevoelig bestand)'),
      outside_home: T('cron_scripts_outside', 'buiten de thuismap'),
      unreadable: T('cron_scripts_unreadable', 'niet leesbaar'),
    })[st] || st;
  }

  // ── diff (LCS on lines, compact hunks) ──────────────────────────────────
  function lineDiff(a, b){
    const A = a.split('\n'), B = b.split('\n');
    let pre = 0; while (pre < A.length && pre < B.length && A[pre] === B[pre]) pre++;
    let suf = 0; while (suf < A.length - pre && suf < B.length - pre && A[A.length-1-suf] === B[B.length-1-suf]) suf++;
    const a2 = A.slice(pre, A.length - suf), b2 = B.slice(pre, B.length - suf);
    const n = a2.length, m = b2.length;
    const ops = [];
    for (let i = 0; i < pre; i++) ops.push([' ', A[i], i+1, i+1]);
    if (n * m > 6e6){
      a2.forEach((l,i) => ops.push(['-', l, pre+i+1, null]));
      b2.forEach((l,j) => ops.push(['+', l, null, pre+j+1]));
    } else {
      const W = m + 1, L = new Uint32Array((n + 1) * W);
      for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--)
        L[i*W+j] = a2[i] === b2[j] ? L[(i+1)*W+j+1] + 1 : Math.max(L[(i+1)*W+j], L[i*W+j+1]);
      let i = 0, j = 0;
      while (i < n && j < m){
        if (a2[i] === b2[j]){ ops.push([' ', a2[i], pre+i+1, pre+j+1]); i++; j++; }
        else if (L[(i+1)*W+j] >= L[i*W+j+1]){ ops.push(['-', a2[i], pre+i+1, null]); i++; }
        else { ops.push(['+', b2[j], null, pre+j+1]); j++; }
      }
      while (i < n){ ops.push(['-', a2[i], pre+i+1, null]); i++; }
      while (j < m){ ops.push(['+', b2[j], null, pre+j+1]); j++; }
    }
    for (let k = 0; k < suf; k++){ const ia = A.length - suf + k, ib = B.length - suf + k; ops.push([' ', A[ia], ia+1, ib+1]); }
    return ops;
  }

  function diffHtml(a, b){
    const ops = lineDiff(a, b), CTX = 3;
    const keep = new Array(ops.length).fill(false);
    let adds = 0, dels = 0;
    ops.forEach((o, k) => { if (o[0] !== ' '){ o[0] === '+' ? adds++ : dels++; for (let x = Math.max(0,k-CTX); x <= Math.min(ops.length-1,k+CTX); x++) keep[x] = true; } });
    if (!adds && !dels) return {html: `<div class="cs-diff-empty">${E(T('cron_scripts_no_change','Geen wijzigingen.'))}</div>`, adds, dels};
    let out = '', gap = false;
    ops.forEach((o, k) => {
      if (!keep[k]){ if (!gap){ out += '<div class="cs-diff-gap">⋯</div>'; gap = true; } return; }
      gap = false;
      const cls = o[0] === '+' ? 'add' : o[0] === '-' ? 'del' : 'ctx';
      out += `<div class="cs-diff-line ${cls}"><span class="cs-ln">${o[2] || ''}</span><span class="cs-ln">${o[3] || ''}</span><span class="cs-sign">${o[0] === ' ' ? '' : o[0]}</span><span class="cs-code">${E(o[1]) || ' '}</span></div>`;
    });
    return {html: out, adds, dels};
  }

  // ── rendering ───────────────────────────────────────────────────────────
  function render(){
    if (!S) return;
    const root = S.el;
    const list = S.files.map(f => {
      const active = f.path === S.active ? ' active' : '';
      const dirty = isDirty(f) ? '<span class="cs-dirty" title="niet opgeslagen">●</span>' : '';
      const badge = f.entry ? `<span class="cs-badge">${E(T('cron_scripts_entry','start'))}</span>` : '';
      const st = f.status ? `<span class="cs-file-status">${E(statusLabel(f.status))}</span>` : '';
      const name = f.display.split('/').pop();
      return `<button type="button" class="cs-file${active}${f.status ? ' disabled' : ''}" data-path="${E(f.path)}" style="padding-left:${10 + f.depth * 14}px" title="${E(f.display)}">
        <span class="cs-file-name">${f.depth ? '↳ ' : ''}${E(name)}</span>${badge}${dirty}${st}</button>`;
    }).join('');
    const f = fileState(S.active);
    let main = '';
    if (!f){
      main = `<div class="cs-empty">${E(T('cron_scripts_none','Deze taak heeft geen script.'))}</div>`;
    } else if (f.status){
      main = `<div class="cs-empty">${E(f.display)}: ${E(statusLabel(f.status))}</div>`;
    } else if (S.proposal && S.proposal.path === f.path){
      const p = S.proposal, d = diffHtml(f.buffer, p.content);
      const chk = p.check && !p.check.ok ? `<div class="cs-check bad">${E(T('cron_scripts_check_failed','Syntaxcontrole faalt'))} (${E(p.check.tool)}): ${E(p.check.message || '')}</div>` : (p.check && p.check.tool !== 'none' ? `<div class="cs-check ok">✓ ${E(p.check.tool)}</div>` : '');
      main = `<div class="cs-proposal">
          <div class="cs-proposal-head"><strong>${E(T('cron_scripts_ai_proposal','Voorstel van AI'))}</strong>
            <span class="cs-diffstat"><span class="add">+${d.adds}</span> <span class="del">-${d.dels}</span></span></div>
          ${p.summary ? `<div class="cs-summary">${E(p.summary)}</div>` : ''}
          ${chk}
          <div class="cs-diff">${d.html}</div>
          <div class="cs-actions">
            <button type="button" class="cron-btn run" data-act="accept">${E(T('cron_scripts_accept','Overnemen in editor'))}</button>
            <button type="button" class="cron-btn" data-act="reject">${E(T('cron_scripts_reject','Verwerpen'))}</button>
          </div></div>`;
    } else if (S.showDiff){
      const d = diffHtml(f.content, f.buffer);
      main = `<div class="cs-proposal"><div class="cs-proposal-head"><strong>${E(T('cron_scripts_your_changes','Jouw wijzigingen'))}</strong>
          <span class="cs-diffstat"><span class="add">+${d.adds}</span> <span class="del">-${d.dels}</span></span></div>
          <div class="cs-diff">${d.html}</div></div>`;
    } else {
      main = `<textarea class="cs-editor" spellcheck="false" autocomplete="off" autocapitalize="off" ${f.editable ? '' : 'readonly'}></textarea>`;
    }
    const refs = f && !f.status ? [
      f.referenced_by && f.referenced_by.length ? `${E(T('cron_scripts_called_by','Aangeroepen door'))}: ${f.referenced_by.map(p => E((fileState(p)||{display:p}).display.split('/').pop())).join(', ')}` : '',
      f.refs && f.refs.length ? `${E(T('cron_scripts_calls','Roept aan'))}: ${f.refs.map(p => E(p.split('/').pop())).join(', ')}` : '',
    ].filter(Boolean).join(' · ') : '';
    const canAct = f && !f.status;
    root.querySelector('.cs-body').innerHTML = `
      <aside class="cs-files"><div class="cs-files-title">${E(T('cron_scripts_files','Bestanden'))}</div>${list}
        ${S.truncated ? `<div class="cs-note">${E(T('cron_scripts_truncated','Niet alle verwijzingen getoond (limiet).'))}</div>` : ''}</aside>
      <section class="cs-main">
        <div class="cs-toolbar">
          <div class="cs-path" title="${E(f ? f.display : '')}">${E(f ? f.display : '')}${f && !f.editable && !f.status ? ` <span class="cs-badge">${E(T('cron_scripts_readonly','alleen lezen'))}</span>` : ''}</div>
          <div class="cs-toolbar-actions">
            ${canAct ? `<button type="button" class="cron-btn" data-act="diff" ${isDirty(f) ? '' : 'disabled'}>${E(S.showDiff ? T('cron_scripts_edit','Bewerken') : T('cron_scripts_show_diff','Wijzigingen'))}</button>
            <button type="button" class="cron-btn" data-act="revert" ${isDirty(f) ? '' : 'disabled'}>${E(T('cron_scripts_revert','Terugdraaien'))}</button>
            <button type="button" class="cron-btn run" data-act="save" ${isDirty(f) && f.editable ? '' : 'disabled'}>${E(T('cron_scripts_save','Opslaan'))}</button>` : ''}
          </div>
        </div>
        ${refs ? `<div class="cs-refs">${refs}</div>` : ''}
        <div class="cs-main-body">${main}</div>
        ${canAct && f.editable ? `<div class="cs-ai">
          <textarea class="cs-ai-input" rows="2" placeholder="${E(T('cron_scripts_ai_placeholder','Vraag de AI om een wijziging, bijv. "stuur het rapport om 07:30 in plaats van 08:00" of "voeg een --dry-run toe"'))}">${E(S.aiDraft || '')}</textarea>
          <button type="button" class="cron-btn run" data-act="ai" ${S.aiBusy ? 'disabled' : ''}>${S.aiBusy ? E(T('cron_scripts_ai_busy','AI denkt na…')) : E(T('cron_scripts_ai_go','Voorstel maken'))}</button>
        </div>` : ''}
      </section>`;
    const ta = root.querySelector('.cs-editor');
    if (ta){
      ta.value = f.buffer;
      if (S.scroll && S.scroll[f.path] != null) ta.scrollTop = S.scroll[f.path];
      ta.addEventListener('input', () => {
        const wasDirty = isDirty(f);
        f.buffer = ta.value;
        if (wasDirty !== isDirty(f)) { const pos = [ta.selectionStart, ta.selectionEnd, ta.scrollTop]; render(); const t2 = root.querySelector('.cs-editor'); if (t2){ t2.focus(); t2.setSelectionRange(pos[0], pos[1]); t2.scrollTop = pos[2]; } }
      });
      ta.addEventListener('scroll', () => { S.scroll[f.path] = ta.scrollTop; });
      ta.addEventListener('keydown', ev => {
        if (ev.key === 'Tab' && !ev.shiftKey){ ev.preventDefault(); const s = ta.selectionStart, e = ta.selectionEnd; ta.setRangeText('    ', s, e, 'end'); ta.dispatchEvent(new Event('input')); }
        if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 's'){ ev.preventDefault(); save(); }
      });
    }
    const ai = root.querySelector('.cs-ai-input');
    if (ai){
      ai.addEventListener('input', () => { S.aiDraft = ai.value; });
      ai.addEventListener('keydown', ev => { if (ev.key === 'Enter' && (ev.ctrlKey || ev.metaKey)){ ev.preventDefault(); askAi(); } });
    }
  }

  // ── actions ─────────────────────────────────────────────────────────────
  async function ensureContent(f){
    if (!f || f.status || typeof f.content === 'string') return;
    const r = await call(`/api/crons/script/file?job_id=${encodeURIComponent(S.jobId)}&path=${encodeURIComponent(f.path)}`);
    f.content = r.content; f.sha = r.sha; f.editable = r.editable;
  }

  async function select(path){
    const f = fileState(path);
    if (!f) return;
    S.active = path; S.showDiff = false;
    try { await ensureContent(f); } catch (e){ toast(e.message || String(e), 'error'); }
    if (typeof f.content === 'string' && typeof f.buffer !== 'string') f.buffer = f.content;
    render();
  }

  async function save(force){
    const f = fileState(S.active);
    if (!f || !isDirty(f) || S.saving) return;
    S.saving = true;
    try {
      const r = await call('/api/crons/script/save', {job_id: S.jobId, path: f.path, content: f.buffer, sha: f.sha, force: !!force});
      if (r.saved){
        f.content = f.buffer; f.sha = r.sha; S.showDiff = false;
        toast(`${T('cron_scripts_saved','Opgeslagen')} · backup ${r.backup}`, 'success');
        render();
      } else if (r.unchanged){
        f.content = f.buffer; render();
      } else if (r.check && !r.check.ok){
        const msg = `${T('cron_scripts_check_failed','Syntaxcontrole faalt')} (${r.check.tool}):\n${r.check.message || ''}\n\n${T('cron_scripts_force_q','Toch opslaan?')}`;
        S.saving = false;
        if (window.confirm(msg)) return save(true);
      }
    } catch (e){
      toast(e.message || String(e), 'error');
    } finally { S.saving = false; }
  }

  async function askAi(){
    const f = fileState(S.active);
    const instr = (S.aiDraft || '').trim();
    if (!f || !instr || S.aiBusy) return;
    S.aiBusy = true; render();
    try {
      const r = await call('/api/crons/script/ai', {job_id: S.jobId, path: f.path, instruction: instr, content: f.buffer}, 300000);
      S.proposal = {path: f.path, content: r.content, summary: r.summary, check: r.check};
    } catch (e){
      toast(e.message || String(e), 'error');
    } finally { S.aiBusy = false; render(); }
  }

  function onClick(ev){
    const fileBtn = ev.target.closest('.cs-file');
    if (fileBtn && S.el.contains(fileBtn)){ select(fileBtn.dataset.path); return; }
    const act = ev.target.closest('[data-act]');
    if (!act) return;
    const f = fileState(S.active);
    switch (act.dataset.act){
      case 'close': close(); break;
      case 'save': save(); break;
      case 'revert': if (f && window.confirm(T('cron_scripts_revert_q','Alle niet-opgeslagen wijzigingen in dit bestand weggooien?'))){ f.buffer = f.content; S.showDiff = false; render(); } break;
      case 'diff': S.showDiff = !S.showDiff; render(); break;
      case 'ai': askAi(); break;
      case 'accept': if (f && S.proposal){ f.buffer = S.proposal.content; S.proposal = null; S.aiDraft = ''; render(); toast(T('cron_scripts_accepted','Overgenomen. Controleer en sla op.')); } break;
      case 'reject': S.proposal = null; render(); break;
    }
  }

  function onKey(ev){
    if (ev.key === 'Escape' && S){ ev.preventDefault(); close(); }
  }

  function close(){
    if (!S) return;
    if (anyDirty() && !window.confirm(T('cron_scripts_close_q','Er zijn niet-opgeslagen wijzigingen. Toch sluiten?'))) return;
    document.removeEventListener('keydown', onKey, true);
    S.el.remove();
    S = null;
  }

  async function openCronScriptEditor(jobId){
    if (!jobId) return;
    if (S) close();
    if (S) return;
    const el = document.createElement('div');
    el.className = 'cs-overlay';
    el.setAttribute('role', 'dialog');
    el.setAttribute('aria-modal', 'true');
    el.innerHTML = `<div class="cs-window">
        <header class="cs-head"><div class="cs-title">📜 <span class="cs-title-text">${E(T('cron_scripts_title','Scripts van deze taak'))}</span></div>
          <button type="button" class="cs-close" data-act="close" aria-label="${E(T('close','Sluiten'))}">✕</button></header>
        <div class="cs-body"><div class="cs-empty">${E(T('loading','Laden…'))}</div></div></div>`;
    document.body.appendChild(el);
    S = {jobId, el, files: [], active: null, scroll: {}, aiDraft: '', aiBusy: false, proposal: null, showDiff: false};
    el.addEventListener('click', onClick);
    document.addEventListener('keydown', onKey, true);
    try {
      const tree = await call(`/api/crons/script?job_id=${encodeURIComponent(jobId)}`);
      if (!S || S.el !== el) return;
      S.files = tree.files || []; S.truncated = !!tree.truncated;
      el.querySelector('.cs-title-text').textContent = `${T('cron_scripts_title','Scripts van deze taak')} · ${tree.job_name || jobId}`;
      S.files.forEach(f => { if (typeof f.content === 'string') f.buffer = f.content; });
      const first = S.files.find(f => !f.status) || S.files[0];
      if (first) await select(first.path); else render();
    } catch (e){
      const msg = (e && e.message) || String(e);
      el.querySelector('.cs-body').innerHTML = `<div class="cs-empty">${E(msg)}</div>`;
    }
  }

  // Which jobs get the button: script jobs, agent jobs with a pre-run script,
  // and agent jobs whose prompt names a script file.
  function cronJobHasScripts(job){
    if (!job) return false;
    if (job.no_agent || String(job.script || '').trim()) return true;
    return /[\w\-/.]+\.(py|sh|js|mjs)\b/.test(String(job.prompt || ''));
  }

  function cronScriptButtonHtml(job){
    if (!cronJobHasScripts(job) || !job.id) return '';
    return `<button type="button" class="cron-btn cs-open-btn" onclick="openCronScriptEditor('${E(job.id)}')">📜 ${E(T('cron_scripts_open','Scripts bekijken en bewerken'))}</button>`;
  }

  window.openCronScriptEditor = openCronScriptEditor;
  window.cronJobHasScripts = cronJobHasScripts;
  window.cronScriptButtonHtml = cronScriptButtonHtml;
  window._csLineDiff = lineDiff;
})();
