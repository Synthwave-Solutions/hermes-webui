/* Studio "Roadmap" (22 Nov 2026): the quickscan roadmap, with proof that it runs.

   The roadmap that belongs to a quickscan (months and weeks, a start group
   and one group per block, steering sessions, a card per block, systems and
   process diagrams) is kept by the server (/api/studio/roadmap). Each row
   and each block can be linked to what exists in this environment: scheduled
   tasks, bots, skills, use cases and playbooks. The server works out the
   evidence and the status of every row on each read; nothing here decides
   a status or access.

   The Gantt reuses the chart of the backlog roadmap (static/studio_roadmap.js,
   the .rm classes). Process diagrams go through the app's own Mermaid
   renderer, the link fields through the shared picker. The opportunity tree
   and the impact and effort matrix are not repeated here: they live in each
   use case, one click away. */
(function(){
  'use strict';
  const NL = {
    tab_plan: 'Roadmap', tab_systems: 'Systemen', tab_diagrams: 'Procesdiagrammen',
    intro: 'De roadmap uit de quickscan, met per onderdeel wat er in SynthPulse echt draait.',
    empty_h: 'Nog geen roadmap', empty: 'Zodra de roadmap uit de quickscan is geladen, zie je hier de planning en wat er al draait.',
    empty_edit: 'Laad de roadmap uit de quickscan als JSON. Daarna koppel je per onderdeel de taken, bots en skills die het uitvoeren.',
    import: 'Roadmap laden', import_h: 'Roadmap laden uit JSON', import_p: 'Plak het JSON-document van de roadmap of kies een bestand. Een bestaande roadmap wordt vervangen.',
    import_go: 'Laden', import_file: 'Bestand kiezen', import_chosen: 'Gekozen: {n}', import_bad: 'Dit is geen geldig JSON-document. Controleer of je het hele document hebt geplakt.', imported: 'Roadmap geladen', export: 'Downloaden als JSON', more: 'Meer', cancel: 'Annuleren',
    import_tech: 'Technische melding', import_retry: 'Pas het document aan en kies opnieuw Laden. Je tekst staat er nog.', import_unknown: 'Er ging iets mis bij het laden.',
    running: '{a} van {b} onderdelen draaien', built_n: '{n} gebouwd, nog niet gedraaid', planned_n: '{n} gepland',
    sum_week: 'Week {a} van {b}:', sum_before: 'Start op {d}:', sum_after: 'Planning van {n} weken voorbij:', built_s: '{n} gebouwd', and: 'en',
    measured_short: 'Gemeten besparing {h} uur per week',
    measured: 'Gemeten besparing per week', baseline: 'Volgens het ontwerp', hours: 'uur', version: 'Rapportversie', updated: 'bijgewerkt',
    wk: 'Week', today: 'Vandaag', steering: 'Stuurgroep', legend: 'Legenda', plan_of: 'Planning in {n} weken',
    k_fundament: 'Fundament', k_agent: 'Agent', k_werksessie: 'Werksessie', k_borging: 'Borging',
    s_planned: 'Gepland', s_in_progress: 'In uitvoering', s_built: 'Gebouwd', s_live: 'Draait', s_parked: 'Geparkeerd',
    derived: 'Afgeleid uit wat er draait', manual: 'Handmatig gezet', differs: 'Handmatig stond dit op {s}',
    weeks: 'week {a} tot en met {b}', week_one: 'week {a}', delivered: 'Opgeleverd op', note: 'Notitie', status: 'Status', save: 'Opslaan', close: 'Sluiten', saved: 'Opgeslagen',
    card: 'Blok', prerequisites: 'Randvoorwaarden', human_role: 'Rol van de mens', steps: 'Werkwijze', pilot: 'Pilotcriteria', ready_when: 'Klaar als',
    evidence: 'Bewijs', no_links: 'Nog niets gekoppeld. Koppel een taak, bot, skill of use case om te laten zien dat dit onderdeel draait.',
    links: 'Koppelingen', l_job: 'Geplande taken', l_bot: 'Bots', l_skill: 'Skills', l_use_case: 'Use cases', l_playbook: 'Playbooks', pick: 'Kies uit de lijst',
    t_job: 'Taak', t_bot: 'Bot', t_skill: 'Skill', t_use_case: 'Use case', t_playbook: 'Playbook',
    missing: 'Bestaat niet meer', hidden: 'Niet zichtbaar voor jou', on: 'Staat aan', off: 'Staat uit', never: 'Nog niet gedraaid', last_run: 'Laatste run',
    ok: 'gelukt', failed: 'mislukt', runs_30: '{n} runs in 30 dagen', saved_30: '{h} uur bespaard in 30 dagen', active: 'Actief', inactive: 'Niet actief in 30 dagen',
    tasks_n: 'taken: {n}', installed: 'Geïnstalleerd', disabled: 'Uitgezet', saves_week: 'bespaart {h} uur per week volgens het ontwerp',
    published: 'Gepubliceerd', draft: 'Concept', followed: '{n} keer gevolgd', open: 'Open',
    p_discover: 'Ontdekken', p_design: 'Inrichten', p_playbook: 'Bouwplan', p_build: 'Bouwen', p_measure: 'Meten',
    sys_name: 'Systeem', sys_status: 'Status', sys_note: 'Toelichting', sys_empty: 'Geen systemen in deze roadmap.',
    y_te_valideren: 'Te valideren', y_te_bevestigen: 'Te bevestigen', y_voorgesteld: 'Voorgesteld', y_onbekend: 'Onbekend', y_alleen_genoemd: 'Alleen genoemd', y_bevestigd: 'Bevestigd',
    dia_empty: 'Geen procesdiagrammen in deze roadmap.', notes: 'Bij deze planning', open_points: 'Governance, privacy en adoptie', pilot_all: 'Pilotcriteria',
    tree_hint: 'De kansenboom en de matrix van impact en moeite staan per use case in Studio.', tree_open: 'Naar de use cases',
    block_status: 'Blok', loading: 'Laden…', failed_load: 'De roadmap kon niet geladen worden.',
    import_failed: 'De roadmap is niet geladen. {m}', link_one: '1 koppeling', links_n: '{n} koppelingen', runs_30_one: '1 run in 30 dagen',
    today_tag: 'vandaag',
    ahead: 'Handmatig staat dit op {s}, maar dat blijkt nog niet uit wat er draait', hidden_item: 'Niet zichtbaar voor jou',
    block_link: 'Blok koppelen', block_link_hint: 'Koppel wat voor het hele blok geldt, zoals de bot of het playbook van dit blok.', block_save: 'Blok opslaan'
  };
  const EN = {
    tab_plan: 'Roadmap', tab_systems: 'Systems', tab_diagrams: 'Process diagrams',
    intro: 'The roadmap from the quickscan, with what really runs in SynthPulse per part.',
    empty_h: 'No roadmap yet', empty: 'Once the roadmap from the quickscan is loaded, the planning and what already runs show here.',
    empty_edit: 'Load the roadmap from the quickscan as JSON. Then link the tasks, bots and skills that carry out each part.',
    import: 'Load roadmap', import_h: 'Load roadmap from JSON', import_p: 'Paste the JSON document of the roadmap or choose a file. An existing roadmap is replaced.',
    import_go: 'Load', import_file: 'Choose file', import_chosen: 'Chosen: {n}', import_bad: 'This is not a valid JSON document. Check that you pasted the whole document.', imported: 'Roadmap loaded', export: 'Download as JSON', more: 'More', cancel: 'Cancel',
    import_tech: 'Technical message', import_retry: 'Adjust the document and choose Load again. Your text is still there.', import_unknown: 'Something went wrong while loading.',
    running: '{a} of {b} parts are running', built_n: '{n} built, not run yet', planned_n: '{n} planned',
    sum_week: 'Week {a} of {b}:', sum_before: 'Starts on {d}:', sum_after: 'Planning of {n} weeks is over:', built_s: '{n} built', and: 'and',
    measured_short: 'Measured saving {h} hours per week',
    measured: 'Measured saving per week', baseline: 'By design', hours: 'hours', version: 'Report version', updated: 'updated',
    wk: 'Week', today: 'Today', steering: 'Steering session', legend: 'Legend', plan_of: 'Planning in {n} weeks',
    k_fundament: 'Foundation', k_agent: 'Agent', k_werksessie: 'Team session', k_borging: 'Safeguarding',
    s_planned: 'Planned', s_in_progress: 'In progress', s_built: 'Built', s_live: 'Running', s_parked: 'Parked',
    derived: 'Derived from what runs', manual: 'Set by hand', differs: 'By hand this was {s}',
    weeks: 'week {a} to {b}', week_one: 'week {a}', delivered: 'Delivered on', note: 'Note', status: 'Status', save: 'Save', close: 'Close', saved: 'Saved',
    card: 'Block', prerequisites: 'Prerequisites', human_role: 'Role of the human', steps: 'Way of working', pilot: 'Pilot criteria', ready_when: 'Ready when',
    evidence: 'Evidence', no_links: 'Nothing linked yet. Link a task, bot, skill or use case to show that this part runs.',
    links: 'Links', l_job: 'Scheduled tasks', l_bot: 'Bots', l_skill: 'Skills', l_use_case: 'Use cases', l_playbook: 'Playbooks', pick: 'Pick from the list',
    t_job: 'Task', t_bot: 'Bot', t_skill: 'Skill', t_use_case: 'Use case', t_playbook: 'Playbook',
    missing: 'No longer exists', hidden: 'Not visible to you', on: 'Switched on', off: 'Switched off', never: 'Not run yet', last_run: 'Last run',
    ok: 'completed', failed: 'failed', runs_30: '{n} runs in 30 days', saved_30: '{h} hours saved in 30 days', active: 'Active', inactive: 'Not active in 30 days',
    tasks_n: 'tasks: {n}', installed: 'Installed', disabled: 'Switched off', saves_week: 'saves {h} hours per week by design',
    published: 'Published', draft: 'Draft', followed: 'followed {n} times', open: 'Open',
    p_discover: 'Discover', p_design: 'Design', p_playbook: 'Build plan', p_build: 'Build', p_measure: 'Measure',
    sys_name: 'System', sys_status: 'Status', sys_note: 'Explanation', sys_empty: 'No systems in this roadmap.',
    y_te_valideren: 'To validate', y_te_bevestigen: 'To confirm', y_voorgesteld: 'Proposed', y_onbekend: 'Unknown', y_alleen_genoemd: 'Only mentioned', y_bevestigd: 'Confirmed',
    dia_empty: 'No process diagrams in this roadmap.', notes: 'About this planning', open_points: 'Governance, privacy and adoption', pilot_all: 'Pilot criteria',
    tree_hint: 'The opportunity tree and the impact and effort matrix live in each use case in Studio.', tree_open: 'To the use cases',
    block_status: 'Block', loading: 'Loading…', failed_load: 'The roadmap could not be loaded.',
    import_failed: 'The roadmap was not loaded. {m}', link_one: '1 link', links_n: '{n} links', runs_30_one: '1 run in 30 days',
    today_tag: 'today',
    ahead: 'By hand this is {s}, but what runs does not show that yet', hidden_item: 'Not visible to you',
    block_link: 'Link the block', block_link_hint: 'Link what holds for the whole block, such as the bot or the playbook of this block.', block_save: 'Save block'
  };
  const lang = () => ((document.documentElement.lang || 'nl').toLowerCase().startsWith('en') ? 'en' : 'nl');
  const w = (k, v) => { let s = (lang() === 'en' ? EN : NL)[k] || NL[k] || k; if (v) for (const [a, b] of Object.entries(v)) s = s.replace('{' + a + '}', b); return s; };
  const H = v => (typeof esc === 'function' ? esc(String(v ?? '')) : String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])));
  const call = (p, o) => api(p, Object.assign({ timeoutToast: false }, o || {}));
  const post = (p, b) => call(p, { method: 'POST', body: JSON.stringify(b) });
  const toast = m => { if (typeof showToast === 'function') showToast(m); };
  const errMsg = e => (e && e.message) || String(e);
  const DAY = 86400000;
  const LINK_TYPES = ['job', 'bot', 'skill', 'use_case', 'playbook'];
  const loc = () => (lang() === 'en' ? 'en-GB' : 'nl-NL');
  const num = v => Number(v || 0).toLocaleString(loc(), { maximumFractionDigits: 1 });
  const day = s => new Date(String(s).slice(0, 10) + 'T00:00:00Z');
  const fmt = (d, o) => new Intl.DateTimeFormat(loc(), Object.assign({ timeZone: 'UTC' }, o)).format(d);
  const when = ts => (ts ? fmt(new Date(ts * 1000), { day: 'numeric', month: 'short', year: 'numeric' }) : '');
  const dateText = iso => (iso ? fmt(day(iso), { day: 'numeric', month: 'short', year: 'numeric' }) : '');
  const RANK = { planned: 0, in_progress: 1, built: 2, live: 3 };
  // The mark in the chart is for one case only: the status set by hand claims more than the evidence shows.
  // That a linked row moved past 'planned' by itself is progress, and is told in the panel, not flagged.
  const ahead = st => !!st.differs && (st.manual === 'parked' || (RANK[st.manual] || 0) > (RANK[st.status] || 0));
  const linkCount = n => (n === 1 ? w('link_one') : w('links_n', { n: String(n) }));

  // ── Import refusals in the person's language ───────────────────────────────
  // The server says in English what is wrong with a document (api/studio_roadmap.py).
  // The known refusals become Dutch here; the original stays readable as a small
  // technical line, so support can still see exactly what the server said.
  const FIELD_NL = { name: 'naam', title: 'titel', id: 'id', short: 'korte naam', summary: 'samenvatting', prerequisites: 'randvoorwaarden',
    human_role: 'rol van de mens', steps: 'werkwijze', pilot_criteria: 'pilotcriteria', ready_when: 'klaar als', delivered_at: 'opleverdatum',
    note: 'notitie', notes: 'notities', start_week: 'startweek', weeks: 'aantal weken', start_date: 'startdatum', planning_note: 'planningsnotitie',
    open_points: 'open punten', link: 'koppeling', roadmap: 'de roadmap', phases: 'fases', groups: 'blokken', systems: 'systemen',
    diagrams: 'procesdiagrammen', proposal: 'voorstel', estimate: 'schatting', start: 'start', 'steering week': 'stuurgroepweek' };
  const PLACE_NL = { group: 'blok', row: 'onderdeel', phase: 'fase', system: 'systeem', diagram: 'procesdiagram' };
  const LINK_NL = { job: 'taak', bot: 'bot', skill: 'skill', 'use case': 'use case', playbook: 'playbook' };
  function fieldNl(raw){
    let rest = String(raw || '').trim(), m;
    const places = [];
    while ((m = /^(group|row|phase|system|diagram) (\d+)\s*/.exec(rest))) { places.push(PLACE_NL[m[1]] + ' ' + m[2]); rest = rest.slice(m[0].length); }
    if (/^safeguarding\b/.test(rest)) { places.push('borging'); rest = rest.replace(/^safeguarding\s*/, ''); }
    const field = !rest ? '' : FIELD_NL[rest] || rest.split(' ').map(x => FIELD_NL[x] || x).join(' ');
    const where = places.join(', ');
    return where && field ? where + ': ' + field : where || field;
  }
  const REFUSALS = [
    [/^(.+) cannot contain markup, links or click actions$/, m => `${fieldNl(m[1])} mag geen opmaakcode, links of klikacties bevatten.`],
    [/^(.+) cannot contain markup$/, m => `${fieldNl(m[1])} mag geen < of > bevatten.`],
    [/^(.+) contains a long dash; use a colon, a comma or parentheses$/, m => `${fieldNl(m[1])} bevat een lang streepje. Gebruik een dubbele punt, een komma of haakjes.`],
    [/^(.+) contains a control character$/, m => `${fieldNl(m[1])} bevat een onzichtbaar stuurteken.`],
    [/^(.+) must be text$/, m => `${fieldNl(m[1])} moet tekst zijn.`],
    [/^(.+) is at most (\d+) characters$/, m => `${fieldNl(m[1])} mag hoogstens ${m[2]} tekens lang zijn.`],
    [/^(.+) is required$/, m => `${fieldNl(m[1])} ontbreekt.`],
    [/^(.+) must be a list$/, m => `${fieldNl(m[1])} moet een lijst zijn.`],
    [/^(.+) has at most (\d+) entries$/, m => `${fieldNl(m[1])} mag hoogstens ${m[2]} items hebben.`],
    [/^(.+) has at most (\d+) links$/, m => `${fieldNl(m[1])} mag hoogstens ${m[2]} koppelingen hebben.`],
    [/^(.+) has at most (\d+) rows$/, m => `${fieldNl(m[1])} mag hoogstens ${m[2]} onderdelen hebben.`],
    [/^(.+) must be a whole number$/, m => `${fieldNl(m[1])} moet een heel getal zijn.`],
    [/^(.+) must be between (\d+) and (\d+)$/, m => `${fieldNl(m[1])} moet tussen ${m[2]} en ${m[3]} liggen.`],
    [/^(.+) must be an object$/, m => `${fieldNl(m[1])} heeft niet de juiste vorm.`],
    [/^Unknown field in (.+): (.+)$/, m => `Onbekend veld in ${fieldNl(m[1])}: ${m[2]}.`],
    [/^(.+) must be lowercase letters, digits, dashes or underscores$/, m => `${fieldNl(m[1])} mag alleen kleine letters, cijfers, - en _ bevatten.`],
    [/^(.+) must be a date such as (\S+)$/, m => `${fieldNl(m[1])} moet een datum zijn, zoals ${m[2]}.`],
    [/^A link is a job, bot, skill, use_case or playbook$/, () => 'Een koppeling is een taak, bot, skill, use case of playbook.'],
    [/^Invalid link reference$/, () => 'Een koppeling heeft een ongeldige verwijzing.'],
    [/^(.+): status is planned, in_progress, built, live or parked$/, m => `${fieldNl(m[1])}: de status moet planned, in_progress, built, live of parked zijn.`],
    [/^(.+): kind is fundament, agent, werksessie or borging$/, m => `${fieldNl(m[1])}: het soort moet fundament, agent, werksessie of borging zijn.`],
    [/^(.+): status is one of (.+)$/, m => `${fieldNl(m[1])}: de status moet een van deze zijn: ${m[2]}.`],
    [/^(.+) runs past the last week of the roadmap$/, m => `${fieldNl(m[1])} loopt door na de laatste week van de roadmap.`],
    [/^report_version is required/, () => 'De rapportversie ontbreekt (bijvoorbeeld 1.0).'],
    [/^start_date is required/, () => 'De startdatum ontbreekt: de maandag van week 1.'],
    [/^steering_weeks must be a list of week numbers$/, () => 'De stuurgroepweken moeten een lijst met weeknummers zijn.'],
    [/^(.+): row id (.+) is used twice$/, m => `${fieldNl(m[1])}: onderdeel-id ${m[2]} komt twee keer voor.`],
    [/^(.+): id (.+) is used twice$/, m => `${fieldNl(m[1])}: id ${m[2]} komt twee keer voor.`],
    [/^(.+): id is used twice$/, m => `${fieldNl(m[1])}: dit id komt twee keer voor.`],
    [/^(.+): phase (.+) is not one of the phases$/, m => `${fieldNl(m[1])}: fase ${m[2]} staat niet bij de fases van deze roadmap.`],
    [/^groups needs between 1 and (\d+) blocks$/, m => `De roadmap heeft tussen 1 en ${m[1]} blokken nodig.`],
    [/^(.+) needs a Mermaid source$/, m => `${fieldNl(m[1])} heeft een Mermaid-bron nodig.`],
    [/^(.+) must start with flowchart TD$/, m => `${fieldNl(m[1])} moet beginnen met flowchart TD.`],
    [/^Linked (.+) not found: (.+)$/, m => `De gekoppelde ${LINK_NL[m[1]] || m[1]} ${m[2]} bestaat niet of is niet zichtbaar voor jou.`],
    [/^The roadmap must be a JSON document$/, () => 'De roadmap moet een JSON-document zijn.'],
    [/^The roadmap document is too large$/, () => 'Het roadmapdocument is te groot.'],
    [/^Only organisation admins and assigned consultants or developers change the roadmap$/,
      () => 'Alleen beheerders van de organisatie en de toegewezen Agentic Consultant of Agentic Developer laden de roadmap.'],
    [/^The roadmap is for people with a place in the organisation and for assigned partners$/,
      () => 'De roadmap is er voor mensen uit de organisatie en het toegewezen team van Synthwave.']
  ];
  // { msg, tech }: the sentence for the person and the server's own words (empty when they are the same).
  function importProblem(raw){
    const text = String(raw || '').trim();
    if (lang() === 'en') return { msg: text || w('import_unknown'), tech: '' };
    for (const [re, make] of REFUSALS) {
      const m = re.exec(text);
      if (m) { const msg = make(m); return { msg: msg.charAt(0).toUpperCase() + msg.slice(1), tech: text }; }
    }
    return { msg: w('import_unknown'), tech: text };
  }

  const P = { host: null, data: null, tab: 'plan', open: '', phaseOpen: '', error: '', importing: false, importError: null, importText: '', importFile: '', options: null, token: 0 };

  // ── Reading ────────────────────────────────────────────────────────────────
  async function load(){
    const token = ++P.token;
    try { const d = await call('/api/studio/roadmap'); if (token !== P.token) return; P.data = d; P.error = ''; }
    catch (e) { if (token !== P.token) return; P.data = null; P.error = errMsg(e) || w('failed_load'); }
    paint();
  }
  function roadmap(){ return P.data && P.data.roadmap; }
  function rowState(id){ return ((P.data && P.data.rows) || {})[id] || { status: 'planned', manual: 'planned', derived: false, differs: false, evidence: [] }; }
  function phaseOf(group){ const r = roadmap(); return group && group.phase ? (r.phases || []).find(p => p.id === group.phase) || null : null; }
  function findRow(id){
    for (const g of roadmap().groups || []) for (const row of g.rows || []) if (row.id === id) return { row, group: g };
    return null;
  }

  // ── Top strip ──────────────────────────────────────────────────────────────
  // One sentence that answers "how far are we", a bar with the same counts, and the quieter facts after it.
  function stripHtml(){
    const u = P.data.rollup, r = roadmap();
    const total = Math.max(0, u.rows_total || 0), live = u.rows_live || 0, built = u.rows_built || 0, planned = u.rows_planned || 0;
    const first = day(r.start_date), today = day(P.data.today || new Date().toISOString());
    const index = Math.floor((today - first) / DAY / 7);
    const phase = index < 0 ? w('sum_before', { d: fmt(first, { day: 'numeric', month: 'long' }) })
      : index >= r.weeks ? w('sum_after', { n: String(r.weeks) }) : w('sum_week', { a: String(index + 1), b: String(r.weeks) });
    const sentence = `${phase} ${w('running', { a: String(live), b: String(total) })}, ${w('built_s', { n: String(built) })} ${w('and')} ${w('planned_n', { n: String(planned) })}.`;
    const pct = n => total ? (100 * n / total).toFixed(2) + '%' : '0%';
    const other = Math.max(0, total - live - built - planned);
    const bar = `<div class="pl-progress" role="img" aria-label="${H(sentence)}"><span class="pl-pg s-live" style="width:${pct(live)}"></span><span class="pl-pg s-built" style="width:${pct(built)}"></span><span class="pl-pg s-in_progress" style="width:${pct(other)}"></span></div>`;
    const facts = [w('measured_short', { h: num(u.measured_hours_week_saved) }) + (u.baseline_hours_week_saved ? ' (' + w('baseline').toLowerCase() + ' ' + num(u.baseline_hours_week_saved) + ' ' + w('hours') + ')' : ''),
      w('version') + ' ' + r.report_version + (r.updated_at ? ', ' + w('updated') + ' ' + when(r.updated_at) : '')];
    return `<div class="pl-strip pl-summary" data-tour="studio-quickscan-strip"><p class="pl-sentence">${H(sentence)}</p>${bar}
      <p class="pl-facts">${facts.map(f => `<span>${H(f)}</span>`).join('')}</p></div>`;
  }

  // ── Gantt ──────────────────────────────────────────────────────────────────
  function headHtml(r, weeks, nowIndex, todayPct){
    const months = [];
    for (const d of weeks) {
      const key = d.getUTCFullYear() + '-' + d.getUTCMonth(), last = months[months.length - 1];
      if (last && last.key === key) last.span++; else months.push({ key, span: 1, d });
    }
    const steer = new Set(r.steering_weeks || []);
    return `<div class="rm-row rm-head" aria-hidden="true"><div class="rm-left"></div><div class="rm-track rm-months">${months.map((m, i) =>
        `<span style="grid-column:span ${m.span}">${m.span > 2 ? H(fmt(m.d, { month: 'long' }) + (m.d.getUTCMonth() === 0 || i === 0 ? ' ' + m.d.getUTCFullYear() : '')) : m.span === 2 ? H(fmt(m.d, { month: 'short' }).replace('.', '')) : ''}</span>`).join('')}</div></div>
      <div class="rm-row rm-head rm-weeks" aria-hidden="true"><div class="rm-left">${H(w('wk'))}</div><div class="rm-track">${weeks.map((d, i) =>
        `<span class="${i === nowIndex ? 'now' : ''}" title="${H(fmt(d, { day: 'numeric', month: 'short' }))}">${i + 1}</span>`).join('')}</div></div>
      ${nowIndex >= 0 ? `<div class="rm-row rm-head pl-today-row"><div class="rm-left"></div><div class="rm-track" style="--rm-today:${todayPct}"><span class="pl-today-tag" data-pl-today>${H(w('today_tag'))}</span></div></div>` : ''}
      <div class="rm-row rm-head pl-steering"><div class="rm-left">${H(w('steering'))}</div><div class="rm-track">${weeks.map((_d, i) =>
        steer.has(i + 1) ? `<span class="pl-star" style="grid-column:${i + 1}" title="${H(w('steering'))}, ${H(w('week_one', { a: String(i + 1) }).toLowerCase())}" role="img" aria-label="${H(w('steering'))}, ${H(w('week_one', { a: String(i + 1) }).toLowerCase())}">★</span>` : '').join('')}</div></div>`;
  }
  function span(row){ return row.weeks > 1 ? w('weeks', { a: String(row.start_week), b: String(row.start_week + row.weeks - 1) }) : w('week_one', { a: String(row.start_week) }); }
  function rowHtml(row, group, todayPct){
    const st = rowState(row.id), open = P.open === row.id;
    const label = `${row.name}: ${w('k_' + row.kind)}, ${w('s_' + st.status)}, ${span(row)}`;
    return `<div class="rm-row rm-item${open ? ' open' : ''}" data-pl-row="${H(row.id)}"><div class="rm-left">
        <button type="button" class="rm-title" data-pl-open="${H(row.id)}" aria-expanded="${open}">${H(row.name)}</button>
        <span class="rm-sub"><span>${H(w('k_' + row.kind))}</span><span class="pl-row-status s-${H(st.status)}"><i aria-hidden="true"></i>${H(w('s_' + st.status))}</span>${(row.links || []).length ? `<span class="om-chip pl-linked">${H(linkCount((row.links || []).length))}</span>` : ''}${ahead(st) ? `<span class="om-badge warn pl-differs" title="${H(w('ahead', { s: w('s_' + st.manual).toLowerCase() }))}" role="img" aria-label="${H(w('ahead', { s: w('s_' + st.manual).toLowerCase() }))}">!</span>` : ''}</span></div>
      <div class="rm-track" style="--rm-today:${todayPct}">
        <button type="button" class="rm-bar pl-bar s-${H(st.status)} k-${H(row.kind)}" style="grid-column:${row.start_week} / span ${row.weeks}" data-pl-open="${H(row.id)}" aria-expanded="${open}" aria-label="${H(label)}" title="${H(label)}"><span>${row.weeks >= 3 ? H(w('s_' + st.status)) : ''}</span></button>
      </div></div>${open ? panelHtml(row, group) : ''}`;
  }
  function ganttHtml(){
    const r = roadmap(), first = day(r.start_date);
    const weeks = Array.from({ length: r.weeks }, (_x, i) => new Date(first.getTime() + i * 7 * DAY));
    const today = day(P.data.today || new Date().toISOString());
    const pos = (today - first) / DAY / (r.weeks * 7);
    const todayPct = pos >= 0 && pos <= 1 ? (pos * 100).toFixed(3) + '%' : '-10%';
    const nowIndex = pos >= 0 && pos < 1 ? Math.floor(pos * r.weeks) : -1;
    const blocks = Object.fromEntries((P.data.rollup.blocks || []).map(b => [b.id, b]));
    return `${legendHtml()}<div class="rm-scroll"><div class="rm-chart pl-chart" style="--rm-n:${r.weeks}" role="group" aria-label="${H(w('plan_of', { n: String(r.weeks) }))}">${headHtml(r, weeks, nowIndex, todayPct)}
        ${(r.groups || []).map(g => { const b = blocks[g.id] || { rows_total: 0, rows_live: 0 }; return `<section class="rm-group"><div class="rm-row rm-group-head"><div class="rm-left"><strong>${H(g.name)}</strong></div><div class="rm-track pl-group-track"><span class="pl-group-count">${H(w('running', { a: String(b.rows_live), b: String(b.rows_total) }))}</span></div></div>
          ${(g.rows || []).map(row => rowHtml(row, g, todayPct)).join('')}</section>`; }).join('')}</div></div>`;
  }
  // The key sits above the chart, where the eye starts; every row also says its status in words.
  function legendHtml(){
    return `<div class="rm-legend pl-legend" role="group" aria-label="${H(w('legend'))}"><span class="pl-legend-title">${H(w('legend'))}:</span>${['planned', 'in_progress', 'built', 'live', 'parked'].map(s => `<span><i class="rm-bar pl-bar s-${s}" aria-hidden="true"></i>${H(w('s_' + s))}</span>`).join('')}
        <span><i class="rm-bar pl-bar s-planned k-fundament" aria-hidden="true"></i>${H(w('k_fundament'))}</span><span><span class="pl-star" aria-hidden="true">★</span>${H(w('steering'))}</span><span><i class="rm-now" aria-hidden="true"></i>${H(w('today'))}</span></div>`;
  }

  // ── Side panel of a row ────────────────────────────────────────────────────
  function evidenceHtml(e){
    const type = `<span class="om-badge">${H(w('t_' + e.type))}</span>`;
    const head = (name, dot) => `<span class="om-dot ${dot}"></span><div class="om-row-main"><div class="om-row-title">${H(name)} ${type}</div>`;
    if (!e.found) return `<div class="om-row pl-ev">${head(e.ref, 'error')}<div class="om-row-sub">${H(w('missing'))}</div></div></div>`;
    if (!e.visible) return `<div class="om-row pl-ev pl-ev-hidden"><span class="om-dot ${e.live ? 'ok' : 'new'}"></span><div class="om-row-main"><div class="om-row-title">${type}</div><div class="om-row-sub">${H(w('hidden'))}</div></div></div>`;
    let sub = [], dot = 'new', go = '';
    if (e.type === 'job') {
      dot = e.live ? 'ok' : e.last_result === 'failed' ? 'error' : 'new';
      sub = [e.enabled ? w('on') : w('off'), e.schedule, e.last_run_at ? `${w('last_run')}: ${when(e.last_run_at)}${e.last_result ? ' (' + w(e.last_result === 'ok' ? 'ok' : 'failed') + ')' : ''}` : w('never'),
             e.runs_30d === 1 ? w('runs_30_one') : e.runs_30d || !e.last_run_at ? w('runs_30', { n: String(e.runs_30d || 0) }) : '', e.hours_saved_30d ? w('saved_30', { h: num(e.hours_saved_30d) }) : ''];
      go = 'tasks';
    } else if (e.type === 'bot') {
      dot = e.active ? 'ok' : 'new';
      sub = [e.active ? w('active') : w('inactive'), w('tasks_n', { n: String(e.tasks_total || 0) }), (e.tasks || []).slice(0, 3).map(t => t.name).join(', ')];
      go = 'profiles';
    } else if (e.type === 'skill') {
      dot = e.enabled ? 'ok' : 'new';
      sub = [w('installed'), e.enabled ? w('on') : w('disabled')];
      go = 'skills';
    } else if (e.type === 'use_case') {
      dot = e.phase === 'measure' || e.phase === 'build' ? 'ok' : 'new';
      sub = [w('p_' + (e.phase || 'discover')), e.hours_week_saved != null ? w('saves_week', { h: num(e.hours_week_saved) }) : ''];
    } else {
      dot = e.published ? 'ok' : 'new';
      sub = [e.published ? w('published') : w('draft'), w('followed', { n: String(e.runs || 0) })];
    }
    // A task and a bot open on that task or bot; a skill opens the Skills screen.
    const action = e.type === 'job' && e.job_id ? `data-pl-job="${H(e.job_id)}" data-pl-store="${H(e.store || '')}" data-pl-bot="${H(e.bot || '')}"`
      : e.type === 'bot' ? `data-pl-bot-open="${H(e.ref)}"`
      : go ? `data-pl-nav="${go}"` : `data-pl-go="${H(e.type)}" data-pl-ref="${H(e.ref)}"`;
    return `<div class="om-row pl-ev">${head(e.name || e.ref, dot)}<div class="om-row-sub">${H(sub.filter(Boolean).join(' · '))}</div></div>
      <div class="om-row-actions"><button type="button" class="sm-btn" ${action}>${H(w('open'))}</button></div></div>`;
  }
  function listHtml(title, items){
    return items && items.length ? `<div class="pl-card-part"><h5>${H(title)}</h5><ul>${items.map(i => `<li>${H(i)}</li>`).join('')}</ul></div>` : '';
  }
  function cardHtml(phase){
    if (!phase) return '';
    const ps = ((P.data.phases || {})[phase.id]) || { status: 'planned', evidence: [] };
    return `<section class="pl-card"><h4>${H(w('card'))}: ${H(phase.name)} <span class="om-badge pl-s s-${H(ps.status)}">${H(w('s_' + ps.status))}</span></h4>
      ${phase.summary ? `<p>${H(phase.summary)}</p>` : ''}
      ${listHtml(w('prerequisites'), phase.prerequisites)}
      ${phase.human_role ? `<div class="pl-card-part"><h5>${H(w('human_role'))}</h5><p>${H(phase.human_role)}</p></div>` : ''}
      ${listHtml(w('steps'), phase.steps)}${listHtml(w('pilot'), phase.pilot_criteria)}
      ${phase.ready_when ? `<div class="pl-card-part pl-ready"><h5>${H(w('ready_when'))}</h5><p>${H(phase.ready_when)}</p></div>` : ''}
      ${(ps.evidence || []).length ? `<div class="pl-card-part" data-pl-phase-evidence><h5>${H(w('evidence'))}</h5><div class="om-list">${ps.evidence.map(evidenceHtml).join('')}</div></div>` : ''}
      ${P.data.editable ? phaseEditHtml(phase) : ''}</section>`;
  }
  const linkFields = item => { const csv = t => (item.links || []).filter(l => l.type === t).map(l => l.ref).join(','); return LINK_TYPES.map(t => `<label>${H(w('l_' + t))}<input name="link_${t}" data-sp-picker data-sp-source="plan:${t}" data-sp-multi="1" data-sp-custom="0" placeholder="${H(w('pick'))}" value="${H(csv(t))}"></label>`).join(''); };
  // The block card links what holds for the whole block. Folded away until somebody wants it.
  function phaseEditHtml(phase){
    return `<details class="pl-card-links" ${P.phaseOpen === phase.id ? 'open' : ''} data-pl-phase-links="${H(phase.id)}"><summary>${H(w('block_link'))}${(phase.links || []).length ? ` <span class="om-chip pl-linked">${H(linkCount(phase.links.length))}</span>` : ''}</summary>
      <form class="pl-edit pl-phase-edit" data-pl-form="${H(phase.id)}" data-pl-target="phase"><p class="om-small om-muted">${H(w('block_link_hint'))}</p>
        <div class="rm-edit-fields"><label>${H(w('status'))}<select name="status" class="om-select">${(P.data.statuses || []).map(s => `<option value="${H(s)}" ${phase.status === s ? 'selected' : ''}>${H(w('s_' + s))}</option>`).join('')}</select></label></div>
        <div class="rm-edit-fields pl-links">${linkFields(phase)}</div>
        <div class="rm-edit-actions"><button type="submit" class="sm-btn primary">${H(w('block_save'))}</button></div></form></details>`;
  }
  function editHtml(row){
    return `<form class="pl-edit" data-pl-form="${H(row.id)}" data-pl-target="row">
      <div class="rm-edit-fields">
        <label>${H(w('status'))}<select name="status" class="om-select">${(P.data.statuses || []).map(s => `<option value="${H(s)}" ${row.status === s ? 'selected' : ''}>${H(w('s_' + s))}</option>`).join('')}</select></label>
        <label>${H(w('delivered'))}<input type="date" name="delivered_at" value="${H(row.delivered_at || '')}"></label>
        <label class="pl-wide">${H(w('note'))}<input type="text" name="note" maxlength="400" value="${H(row.note || '')}"></label>
      </div>
      <div class="rm-edit-fields pl-links">${linkFields(row)}</div>
      <div class="rm-edit-actions"><button type="submit" class="sm-btn primary">${H(w('save'))}</button><button type="button" class="sm-btn" data-pl-close>${H(w('close'))}</button></div></form>`;
  }
  function panelHtml(row, group){
    const st = rowState(row.id);
    const facts = [w('k_' + row.kind), span(row), row.delivered_at ? w('delivered').toLowerCase() + ' ' + dateText(row.delivered_at) : ''].filter(Boolean).join(' · ');
    return `<div class="rm-edit pl-panel" data-pl-panel role="region" aria-label="${H(row.name)}">
      <div class="pl-panel-head"><span class="om-badge pl-s s-${H(st.status)}">${H(w('s_' + st.status))}</span><span class="om-small om-muted">${H(st.derived ? w('derived') : w('manual'))}${st.differs ? ' · ' + H(w('differs', { s: w('s_' + st.manual).toLowerCase() })) : ''}</span>
        ${P.data.editable ? '' : `<button type="button" class="sm-btn pl-panel-close" data-pl-close>${H(w('close'))}</button>`}</div>
      <p class="rm-edit-facts">${H(facts)}${row.note ? ' · ' + H(row.note) : ''}</p>
      <div class="pl-panel-grid"><section><h4>${H(w('evidence'))}</h4>${st.evidence.length ? `<div class="om-list">${st.evidence.map(evidenceHtml).join('')}</div>` : `<p class="om-small om-muted">${H(w('no_links'))}</p>`}
        ${P.data.editable ? editHtml(row) : ''}</section>${cardHtml(phaseOf(group))}</div></div>`;
  }

  // ── Other tabs ─────────────────────────────────────────────────────────────
  function systemsHtml(){
    const rows = roadmap().systems || [];
    if (!rows.length) return `<div class="om-empty"><p>${H(w('sys_empty'))}</p></div>`;
    return `<div class="om-table-wrap"><table class="om-table pl-systems"><thead><tr><th>${H(w('sys_name'))}</th><th>${H(w('sys_status'))}</th><th>${H(w('sys_note'))}</th></tr></thead>
      <tbody>${rows.map(s => `<tr><td><strong>${H(s.name)}</strong></td><td><span class="om-badge ${s.status === 'bevestigd' ? 'ok' : s.status === 'onbekend' ? 'warn' : ''}">${H(w('y_' + s.status))}</span></td><td class="pl-wrap">${H(s.note || '')}</td></tr>`).join('')}</tbody></table></div>`;
  }
  function diagramsHtml(){
    const rows = roadmap().diagrams || [];
    if (!rows.length) return `<div class="om-empty"><p>${H(w('dia_empty'))}</p></div>`;
    const phases = Object.fromEntries((roadmap().phases || []).map(p => [p.id, p.name]));
    return rows.map(d => `<section class="om-card pl-diagram"><h4>${H(d.title)}${d.phase && phases[d.phase] ? ` <span class="om-badge">${H(phases[d.phase])}</span>` : ''}</h4>
      <div class="mermaid-block" data-mermaid-id="plan-${H(d.id)}">${H(d.source)}</div></section>`).join('');
  }
  function notesHtml(){
    const r = roadmap(), n = r.notes || {};
    const texts = [r.planning_note, n.proposal, n.estimate, n.start].filter(Boolean);
    const part = (title, items) => (items && items.length ? `<div class="pl-card-part"><h5>${H(title)}</h5><ul>${items.map(i => `<li>${H(i)}</li>`).join('')}</ul></div>` : '');
    const body = (texts.length ? `<div class="pl-card-part"><h5>${H(w('notes'))}</h5>${texts.map(t => `<p>${H(t)}</p>`).join('')}</div>` : '') + part(w('prerequisites'), r.prerequisites) + part(w('pilot_all'), r.pilot_criteria) + part(w('open_points'), r.open_points);
    return `<section class="om-card pl-notes">${body}<div class="pl-card-part pl-tree-hint"><p>${H(w('tree_hint'))}</p><button type="button" class="sm-btn" data-pl-usecases>${H(w('tree_open'))}</button></div></section>`;
  }
  // The pasted text survives every repaint, and a refusal sits right under the buttons, in the
  // person's language, with what the server said as a small technical line below it.
  function importHtml(){
    const e = P.importError;
    return `<section class="om-card pl-import" data-pl-import><h4>${H(w('import_h'))}</h4><p class="om-small om-muted">${H(w('import_p'))}</p>
      <textarea rows="8" spellcheck="false" aria-label="${H(w('import_h'))}" data-pl-json placeholder='{"report_version": "1.0", "start_date": "2026-12-07", "weeks": 20, "groups": []}'${e ? ' aria-describedby="plImportError" aria-invalid="true"' : ''}>${H(P.importText)}</textarea>
      <div class="rm-edit-actions pl-import-actions"><button type="button" class="sm-btn primary" data-pl-import-go>${H(w('import_go'))}</button>
        <button type="button" class="sm-btn pl-file" data-pl-file-pick>${H(w('import_file'))}</button><input type="file" accept="application/json,.json" data-pl-file class="pl-file-input" tabindex="-1" aria-hidden="true">
        ${P.importFile ? `<span class="om-small om-muted pl-file-name" data-pl-file-name>${H(w('import_chosen', { n: P.importFile }))}</span>` : ''}
        <button type="button" class="sm-btn" data-pl-import-cancel>${H(w('cancel'))}</button></div>
      ${e ? `<div class="pl-import-error" id="plImportError" role="alert" tabindex="-1" data-pl-import-error><p class="pl-import-error-main">${H(w('import_failed', { m: e.msg }))}</p>
        <p class="pl-import-error-hint">${H(w('import_retry'))}</p>${e.tech ? `<p class="pl-import-error-tech"><span>${H(w('import_tech'))}:</span> <code>${H(e.tech)}</code></p>` : ''}</div>` : ''}</section>`;
  }

  // ── Paint ──────────────────────────────────────────────────────────────────
  function paint(){
    const host = P.host;
    if (!host || !host.isConnected) return;
    if (P.error) { host.innerHTML = `<div class="rm pl"><div class="om-empty"><p>${H(P.error)}</p></div></div>`; return; }
    if (!P.data) { host.innerHTML = `<div class="rm pl"><div class="wp-skeleton" aria-busy="true" aria-label="${H(w('loading'))}"><span></span><span></span></div></div>`; return; }
    const editable = !!P.data.editable;
    if (!roadmap()) {
      host.innerHTML = `<div class="rm pl"><p class="om-intro">${H(w('intro'))}</p>${P.importing ? importHtml() : `<div class="om-empty"><h3>${H(w('empty_h'))}</h3><p>${H(w(editable ? 'empty_edit' : 'empty'))}</p>${editable ? `<div class="om-actions"><button type="button" class="sm-btn primary" data-pl-import-open>${H(w('import'))}</button></div>` : ''}</div>`}</div>`;
      return;
    }
    const tabs = `<div class="om-seg pl-tabs" role="tablist">${[['plan', 'tab_plan'], ['systems', 'tab_systems'], ['diagrams', 'tab_diagrams']].map(([k, l]) => `<button type="button" role="tab" aria-selected="${P.tab === k}" aria-pressed="${P.tab === k}" data-pl-tab="${k}">${H(w(l))}</button>`).join('')}</div>`;
    // Loading stays a button; the download is a rare, technical action and sits behind More.
    const actions = editable ? `<span class="pl-actions"><button type="button" class="sm-btn" data-pl-import-open>${H(w('import'))}</button>
      <details class="pl-more" data-pl-more><summary class="sm-btn" aria-haspopup="true">${H(w('more'))}</summary><div class="pl-more-menu" role="group" aria-label="${H(w('more'))}">
        <button type="button" class="pl-more-item" data-pl-export>${H(w('export'))}</button></div></details></span>` : '';
    const main = P.tab === 'systems' ? systemsHtml() : P.tab === 'diagrams' ? diagramsHtml() : ganttHtml() + notesHtml();
    host.innerHTML = `<div class="rm pl" data-tour="studio-quickscan-roadmap"><p class="om-intro">${H(w('intro'))}</p>${stripHtml()}
      <div class="rm-bar-row">${tabs}${actions}</div>${P.importing ? importHtml() : ''}${main}</div>`;
    if (P.tab === 'diagrams') renderDiagrams(host);
    if (P.open && editable) void mountPickers();
  }
  function renderDiagrams(host) {
    if (typeof renderMermaidBlocks === 'function') { try { renderMermaidBlocks(host); fitDiagrams(host, 40); } catch (_e) {} }
  }
  // The inline viewer opens a diagram at the height of its frame, so a wide diagram runs off the side.
  // Those are fitted once, the way the viewer's own fit button does it. The diagrams arrive a moment after the paint.
  function fitDiagrams(host, tries){
    let waiting = false;
    for (const block of host.querySelectorAll('.pl-diagram .mermaid-block')) {
      const viewer = block.querySelector('.mermaid-viewer'), s = viewer && viewer._mermaidViewer;
      if (!s) { waiting = true; continue; }
      if (viewer.dataset.plFitted) continue;
      viewer.dataset.plFitted = '1';
      try { if (s.box && s.viewport && s.box.width * s.scale > s.viewport.clientWidth + 1 && typeof s.fit === 'function') s.fit(); } catch (_e) {}
    }
    if (waiting && tries > 0) setTimeout(() => { if (host.isConnected && !host.hidden) fitDiagrams(host, tries - 1); }, 250);
  }
  async function mountPickers(){
    if (!window.SpPicker) return;
    if (!P.options) { try { P.options = await call('/api/studio/roadmap/options'); } catch (_e) { P.options = {}; } }
    const names = {};
    for (const st of [...Object.values(P.data.rows || {}), ...Object.values(P.data.phases || {})]) for (const e of st.evidence || []) names[e.type + ':' + e.ref] = e.visible && e.name ? e.name : w(e.found ? 'hidden_item' : 'missing');
    for (const t of LINK_TYPES) window.SpPicker.sources['plan:' + t] = () => {
      const known = P.options[t] || [], have = new Set(known.map(o => o.value));
      // What is linked already stays choosable under a label, also when it is not in the viewer's own list.
      const extra = Object.keys(names).filter(k => k.startsWith(t + ':') && !have.has(k.slice(t.length + 1))).map(k => ({ value: k.slice(t.length + 1), label: names[k] }));
      return known.concat(extra);
    };
    if (P.host) for (const form of P.host.querySelectorAll('[data-pl-form]')) window.SpPicker.mountAll(form);
  }

  // ── Changing ───────────────────────────────────────────────────────────────
  async function send(body, okMsg){
    try { P.data = await post('/api/studio/roadmap', body); toast(okMsg || w('saved')); return true; }
    catch (e) { return errMsg(e); }
  }
  async function runImport(text){
    let doc;
    P.importText = text;
    try { doc = JSON.parse(text); } catch (e) { P.importError = { msg: w('import_bad'), tech: errMsg(e) }; paint(); focusImportError(); return; }
    if (doc && typeof doc === 'object' && doc.roadmap && !doc.groups) doc = doc.roadmap;
    if (doc && typeof doc === 'object') { delete doc.updated_at; delete doc.updated_by; delete doc.version; }
    const result = await send({ op: 'import', roadmap: doc }, w('imported'));
    if (result === true) { P.importing = false; P.importError = null; P.importText = ''; P.importFile = ''; P.open = ''; P.options = null; paint(); return; }
    P.importError = importProblem(result);
    paint(); focusImportError();
  }
  // The refusal is announced (role=alert) and takes the focus, so it is read where the button was pressed.
  function focusImportError(){
    const box = P.host && P.host.querySelector('[data-pl-import-error]');
    if (box) { box.focus({ preventScroll: true }); box.scrollIntoView({ block: 'nearest' }); }
  }
  function closeMore(host, refocus){
    const menu = host && host.querySelector('[data-pl-more][open]');
    if (!menu) return;
    menu.open = false;
    if (refocus) { const summary = menu.querySelector('summary'); if (summary) summary.focus(); }
  }
  function closeImport(){ P.importing = false; P.importError = null; P.importText = ''; P.importFile = ''; }
  function exportJson(){
    const blob = new Blob([JSON.stringify(roadmap(), null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = 'roadmap.json';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  async function go(type, ref){
    if (type === 'use_case' && window.SPStudio) return window.SPStudio.openUseCase(ref);
    if (type === 'playbook' && window.SPLibrary) { if (window.SPStudio) window.SPStudio.setTab('playbooks'); return window.SPLibrary.openPlaybook(ref); }
  }
  function bind(host){
    if (host.dataset.plBound) return;
    host.dataset.plBound = '1';
    host.addEventListener('click', async ev => {
      const el = ev.target.closest('button');
      if (!el || !host.contains(el)) return;
      if (el.dataset.plTab) { P.tab = el.dataset.plTab; P.open = ''; P.phaseOpen = ''; paint(); return; }
      if (el.dataset.plOpen) {
        const id = el.dataset.plOpen;
        P.open = P.open === id ? '' : id; paint();
        const focus = P.open ? host.querySelector('[data-pl-panel] select, [data-pl-panel] button') : host.querySelector(`[data-pl-row="${CSS.escape(id)}"] .rm-title`);
        if (focus) focus.focus();
        return;
      }
      if (el.hasAttribute('data-pl-close')) { const id = P.open; P.open = ''; paint(); const back = host.querySelector(`[data-pl-row="${CSS.escape(id)}"] .rm-title`); if (back) back.focus(); return; }
      if (el.hasAttribute('data-pl-import-open')) { closeImport(); P.importing = true; closeMore(host); paint(); const ta = host.querySelector('[data-pl-json]'); if (ta) ta.focus(); return; }
      if (el.hasAttribute('data-pl-import-cancel')) { closeImport(); paint(); return; }
      if (el.hasAttribute('data-pl-import-go')) { el.disabled = true; await runImport((host.querySelector('[data-pl-json]') || {}).value || ''); return; }
      if (el.hasAttribute('data-pl-file-pick')) { const input = host.querySelector('[data-pl-file]'); if (input) input.click(); return; }
      if (el.hasAttribute('data-pl-export')) { exportJson(); closeMore(host, true); return; }
      if (el.hasAttribute('data-pl-usecases')) { if (window.SPStudio) window.SPStudio.setTab('usecases'); return; }
      if (el.dataset.plJob) {
        if (typeof openCronFromBot === 'function') await openCronFromBot(el.dataset.plJob, el.dataset.plStore || 'default', el.dataset.plBot || el.dataset.plStore || 'default');
        else if (typeof switchPanel === 'function') await switchPanel('tasks');
        return;
      }
      if (el.dataset.plBotOpen) { if (typeof switchPanel === 'function') await switchPanel('profiles'); if (typeof openProfileDetail === 'function') openProfileDetail(el.dataset.plBotOpen); return; }
      if (el.dataset.plNav) { if (typeof switchPanel === 'function') await switchPanel(el.dataset.plNav); return; }
      if (el.dataset.plGo) { await go(el.dataset.plGo, el.dataset.plRef); }
    });
    host.addEventListener('input', ev => { if (ev.target && ev.target.matches && ev.target.matches('[data-pl-json]')) P.importText = ev.target.value; });
    // The More menu closes on Escape and when the focus or a click goes elsewhere.
    host.addEventListener('keydown', ev => { const menu = ev.target.closest && ev.target.closest('[data-pl-more]'); if (menu && ev.key === 'Escape' && menu.open) { ev.stopPropagation(); closeMore(host, true); } });
    document.addEventListener('click', ev => { if (P.host === host && !(ev.target.closest && ev.target.closest('[data-pl-more]'))) closeMore(host); });
    host.addEventListener('toggle', ev => { const d = ev.target; if (d && d.dataset && d.dataset.plPhaseLinks) P.phaseOpen = d.open ? d.dataset.plPhaseLinks : (P.phaseOpen === d.dataset.plPhaseLinks ? '' : P.phaseOpen); }, true);
    host.addEventListener('change', ev => {
      const input = ev.target;
      if (!input.hasAttribute || !input.hasAttribute('data-pl-file') || !input.files || !input.files[0]) return;
      const reader = new FileReader(), name = input.files[0].name || '';
      reader.onload = () => {
        P.importText = String(reader.result || ''); P.importFile = name; P.importError = null; paint();
        const pick = host.querySelector('[data-pl-file-pick]'); if (pick) pick.focus();
      };
      reader.readAsText(input.files[0]);
    });
    host.addEventListener('submit', async ev => {
      const form = ev.target.closest('[data-pl-form]');
      if (!form) return;
      ev.preventDefault();
      const fd = new FormData(form), links = [];
      for (const t of LINK_TYPES) for (const ref of String(fd.get('link_' + t) || '').split(',').map(s => s.trim()).filter(Boolean)) links.push({ type: t, ref });
      const phase = form.dataset.plTarget === 'phase';
      const body = { op: 'update', target: phase ? 'phase' : 'row', id: form.dataset.plForm, status: String(fd.get('status') || 'planned'), links };
      if (!phase) Object.assign(body, { delivered_at: String(fd.get('delivered_at') || ''), note: String(fd.get('note') || '') });
      const result = await send(body);
      if (result !== true) toast(result);
      P.phaseOpen = phase && result !== true ? form.dataset.plForm : '';
      paint();
    });
    host.addEventListener('keydown', ev => { if (ev.key === 'Escape' && P.open && ev.target.closest('[data-pl-panel]') && !ev.target.closest('.sp-picker')) { ev.stopPropagation(); const id = P.open; P.open = ''; paint(); const back = host.querySelector(`[data-pl-row="${CSS.escape(id)}"] .rm-title`); if (back) back.focus(); } });
  }

  async function render(host){
    P.host = host;
    bind(host);
    paint();                 // at once with what is known, then the fresh evidence
    await load();
  }
  window.SPPlan = { render, renderDiagrams, title: () => w('tab_plan') };
})();
