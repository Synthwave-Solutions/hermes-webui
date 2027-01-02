/* Use Case Studio (8 Nov 2026): discover, design, playbook, build, measure.

   Left: the conversation (type, or speak with the browser's dictation).
   Right: the canvas of the current phase. Model steps run on the server
   (/api/studio/step); building runs here through the existing routes so it
   happens under the person's own rights and governance:
     task       POST /api/crons/create (paused, with value, team, category)
     skill      POST /api/skills/save (non-admin skills wait for approval)
     human      POST /api/kanban/tasks
     connection a link to Connections (people connect accounts themselves)
   Nothing is enabled or sent without a click. */
(function(){
  'use strict';
  const NL = {
    nav_jobs: 'Geplande taken', l_jobs: 'Welke taak hoort waarbij en wat levert het op', built_h: 'Wat er gebouwd is', task_not_linked: 'Gemaakt, maar nog niet gekoppeld aan deze use case.', task_unsure: 'Er kwam geen antwoord. Kijk bij Geplande taken of de taak er staat.', task_no_bot: 'Gemaakt, maar de bot {bot} is nog niet gekozen. Kies hem bij de taak.',
    generating_discover: 'De kansenboom wordt uitgewerkt…', generating_design: 'Het procesontwerp wordt uitgewerkt…', generating_playbook: 'Het automationplan wordt uitgewerkt…',
    nav_discover: 'Ontdekken en plannen', nav_library: 'Bibliotheek', nav_todo: 'nog invullen', launch_h: 'Naar een onderdeel',
    l_usecases: 'Knelpunten uitwerken tot een oplossing', l_backlog: 'Alle ideeën op volgorde van prioriteit', l_roadmap: 'Wie doet wat in welke week',
    l_playbooks: 'Werkwijzen stap voor stap', l_prompts: 'Gedeelde opdrachten voor de chat', l_profile: 'Doelen, systemen en regels voor AI',
    l_chart: 'Afdelingen, teams en hun bots', l_teams: 'Leden en rollen aanpassen', l_mgmt: 'Opbrengst en tijdwinst per team',
    choose_hint: 'Kies hierboven een oplossing om verder te gaan.', cron_day: 'Elke dag om {t}', cron_work: 'Elke werkdag om {t}', cron_week: 'Elke {d} om {t}', cron_month: 'Elke maand op dag {d} om {t}', resumed: 'Je lege quickscan staat weer klaar',
    workshop_start: "Start een quickscan",
    workshop_title: "Vind de volgende use case",
    workshop_intro: "Breng een knelpunt uit het dagelijks werk in kaart. Bespreek het met de AI-consultant of werk het in tekst uit.",
    quickscan: "Quickscan",
    deepdive: "Proces-deepdive",
    plan_title: "Synthwave Automation Plan",
    ask_discover: "Welk terugkerend werk kost je team tijd? Neem me mee in de laatste keer dat het gebeurde.",
    ask_chosen: "Welke oplossing wil je met het team in het klein testen?",
    ask_design: "Hoe verliep het laatste concrete geval, van aanvraag tot overdracht?",
    ask_playbook: "Wat moet de pilot aantonen, en wie beslist of de werkwijze door kan?",
    type_answer: "Antwoord typen",
    start_interview: "Start spraakinterview",
    end_interview: "Beëindig gesprek",
    connecting: "Verbinden…",
    mute_mic: "Microfoon uit",
    unmute_mic: "Microfoon aan",
    unavailable: "Spraak is nu niet beschikbaar. Je kunt het interview in tekst voortzetten.",
    captions: "Live gesprek",
    share_hint: "Laat je werkwijze zien via je camera of scherm.",
    audio_only: "Video is niet beschikbaar in deze verbinding. Je kunt verder praten.",
    exception_h: "Uitzonderingen en overdracht",
    pilot_h: "Pilot en acceptatie",
    requirements: "Eerst regelen",
    ready_when: "Klaar als",
    open_owner: "Eigenaar te bevestigen",
    unknown_time: "Nog te meten",
    compare: "Vergelijk oplossingen",
    visual_goal: "Gewenste uitkomst",
    visual_opportunity: "Knelpunt",
    visual_solution: "Oplossing en praktijktest",
    n_goal: 'Gewenst doel', n_pain: 'Knelpunt', n_opp: 'Kans', n_sol: 'Oplossing', untitled: 'Naamloze use case', cause: 'Oorzaak', test: 'Kleinste test',
    q_quick: 'Snelle winst', q_big: 'Grote inzet', q_fill: 'Opvulling', q_pit: 'Geldput',
    tab_uc: 'Use cases', tab_backlog: 'Backlog', tab_pb: 'Playbooks', nav_work: 'Werk', nav_home: 'Overzicht', setup_h: 'Nog even instellen', none_in_view: 'Niets in deze weergave', none_in_view_p: 'Kies een andere weergave om meer use cases te zien.', nav_me: 'Over jou', nav_prompts: 'Prompts', nav_profile: 'Organisatieprofiel', nav_org: 'Organisatie', nav_chart: 'Organigram', nav_teams: 'Teams beheren', nav_mgmt: 'Management', nav_recent: 'Recent', nav_help: 'Uitleg over dit scherm', conv_hide: 'Gesprek verbergen', conv_show: 'Gesprek tonen', view_matrix: 'Matrix', view_tree: 'Kansenboom', to_backlog: 'Naar backlog', in_backlog: 'In backlog', all_to_backlog: 'Alle kansen naar de backlog', make_pb: 'Maak er een Playbook van', no_goal: 'Overig',
    studio: 'Studio', intro: 'Ontdek waar AI je werk overneemt, richt het proces in en laat de Super Agent het bouwen.',
    new_uc: 'Nieuwe quickscan', team: 'Team', none: 'Geen team', title_ph: 'Naam van deze use case', back: 'Use cases',
    p_discover: 'Quickscan', p_design: 'Proces-deepdive', p_playbook: 'Automationplan', p_build: 'Bouwen', p_measure: 'Meten',
    conv: 'Gesprek', send: 'Verstuur', speak: 'Praten', listening: 'Luistert…', thinking: 'De Super Agent denkt na…',
    ph_discover: 'Vertel over je werk: wat doe je elke week, wat kost veel tijd, wat gaat er mis?',
    ph_design: 'Beschrijf hoe het proces nu loopt, stap voor stap: wie doet wat, in welk systeem, hoe lang?',
    ph_playbook: 'Extra wensen voor het bouwplan (optioneel), bijvoorbeeld ritme of wie het nakijkt.',
    g_processes: 'Huidige processen', g_processes_d: 'Beschrijf wat je team dagelijks doet',
    g_pain: 'Knelpunten', g_pain_d: 'Wat kost te veel tijd of moeite?', g_goals: 'Doelen', g_goals_d: 'Wat zou je willen verbeteren?',
    topics: 'Voorbeeldonderwerpen', t1: 'E-mail en communicatie afhandelen', t2: 'Documenten verwerken en beoordelen',
    t3: 'Gegevens invoeren en rapporteren', t4: 'Klanten opvolgen',
    goals: 'Doelen', opps: 'Kansen en oplossingen', impact: 'Impact', effort: 'Moeite', choose: 'Kies', chosen: 'Gekozen',
    quick_win: 'Snel resultaat', next_design: 'Verder naar inrichten', next_playbook: 'Maak het bouwplan', next_build: 'Droogrun',
    as_is: 'Zoals het nu gaat', to_be: 'Zoals het wordt', metrics: 'Succesmetingen', reuse: 'Bestaat al',
    bl_title: 'Nulmeting', bl_freq: 'Hoe vaak', bl_freq_unknown: 'nog bepalen', bl_min: 'Handwerk per keer', bl_hours: 'Uren per week', freq_day: 'per dag', freq_week: 'per week', freq_month: 'per maand', decision: 'Beslissing', replaces: 'Vervangt stap', data: 'Data', d_public: 'Openbaar', d_internal: 'Intern', d_confidential: 'Vertrouwelijk', d_personal: 'Persoonsgegevens', open_q: 'Nog nodig voor het bouwen',
    a_bot: 'Nieuwe bot, alleen voor jou zichtbaar, werkt voor het team', instructions: 'Instructies', live: 'Live praten', live_stop: 'Stop live', live_on: 'Live gesprek met de Super Agent: hij vult het werkvlak terwijl je praat. Wat je zegt komt ook in het tekstvak.', open_work: 'Open werk', conn_ok: 'Al verbonden', conn_req: 'Aangevraagd bij beheer', conn_none: 'Niet in de catalogus; vraag het aan via Verbindingen',
    b_scout:'Scout', b_swarm:'Swarm', b_screen:'Bot Screen', b_cli:'CLI', b_mcp:'MCP', b_tool:'Tool', advisory:'Voorstel · controleer rechten en richt dit apart in. Studio activeert dit niet.', b_task: 'Geplande taak', b_skill: 'Skill', b_bot: 'Bot', b_human: 'Blijft mens', b_connection: 'Koppeling', b_custom: 'Maatwerk',
    include: 'Meenemen', name: 'Naam', schedule: 'Ritme (cron)', prompt: 'Opdracht', before: 'Min. eerst', now: 'Min. nu', per: 'Per',
    per_run: 'keer', per_day: 'dag', per_week: 'week', description: 'Beschrijving', content: 'Werkwijze', who: 'Wie', what: 'Wat',
    provider: 'Systeem', save: 'Opslaan', saved: 'Opgeslagen', regenerate: 'Opnieuw voorstellen',
    dry_title: 'Droogrun: dit gaat er gebeuren', dry_note: 'Taken worden gepauzeerd aangemaakt. Niets wordt verstuurd of aangezet tot jij dat doet.',
    a_task: 'Nieuwe geplande taak, gepauzeerd, met waarde', a_skill: 'Nieuwe skill (bij niet-beheerders eerst ter goedkeuring)',
    a_human: 'Taak op het Kanban-bord voor een mens', a_connection: 'Koppeling: zelf verbinden via Verbindingen', a_reuse: 'Hergebruik bestaand',
    build: 'Bouwen', building: 'Bezig met bouwen…', built: 'Klaar', failed: 'Mislukt', skipped: 'Overgeslagen',
    confirm_build: 'Weet je het zeker? De onderdelen hieronder worden aangemaakt onder jouw rechten.',
    open_task: 'Open geplande taken', open_skills: 'Open skills', open_kanban: 'Open Kanban', open_conn: 'Open Verbindingen', open_mgmt: 'Open Management',
    measure_intro: 'Zet de taken aan na een testrun. Hier zie je daarna wat deze use case echt oplevert. In Management tellen ook de keren mee waarin er niets te doen was.',
    discuss: 'Bespreek in chat', delete: 'Verwijderen', confirm_delete: 'Use case verwijderen?', empty_list: 'Nog geen use cases. Begin met een gesprek over je werk.',
    components: 'onderdelen', built_n: 'gebouwd', need_input: 'Vertel eerst iets, dan gaat de Super Agent aan de slag.',
    chat_prompt: 'Ik werk in Studio aan de use case "{t}". Help me verder: {s}',
    consultant: 'Agentic Consultant', consultant_none: 'Nog niet toegewezen', nav_progress: 'Voortgang', nav_plan: 'Roadmap',
    pg_intro: 'Hoe ver elke use case is, wie van Synthwave meewerkt en wat het per week oplevert.',
    pg_uc: 'Use case', pg_team: 'Team', pg_phase: 'Fase', pg_consultant: 'Agentic Consultant', pg_saved: 'Uren per week bespaard', pg_measured: 'Gemeten (30 dagen)',
    read_only: 'Je kunt deze use case bekijken, niet wijzigen.',
    pg_empty: 'Nog geen use cases. Start een quickscan: daarin vind je samen uit wat de Super Agent kan overnemen.', pg_total: '{n} use cases, samen {h} uur per week bespaard volgens het ontwerp.', pg_live: 'In meetfase: {n}.', pg_not_measured: 'nog niet gemeten', pg_unknown: 'nog niet bepaald', pg_hours: 'uur'
  };
  const EN = {
    nav_jobs: 'Scheduled tasks', l_jobs: 'Which task belongs where and what it gives back', built_h: 'What was built', task_not_linked: 'Made, but not linked to this use case yet.', task_unsure: 'There was no answer. Look under Scheduled tasks to see if the task is there.', task_no_bot: 'Made, but the bot {bot} is not chosen yet. Choose it at the task.',
    generating_discover: 'Preparing the opportunity tree…', generating_design: 'Preparing the process design…', generating_playbook: 'Preparing the automation plan…',
    nav_discover: 'Discover and plan', nav_library: 'Library', nav_todo: 'to fill in', launch_h: 'Go to a section',
    l_usecases: 'Turn bottlenecks into a solution', l_backlog: 'Every idea in priority order', l_roadmap: 'Who does what in which week',
    l_playbooks: 'Ways of working, step by step', l_prompts: 'Shared instructions for the chat', l_profile: 'Goals, systems and rules for AI',
    l_chart: 'Departments, teams and their bots', l_teams: 'Change members and roles', l_mgmt: 'Results and time saved per team',
    choose_hint: 'Choose a solution above to continue.', cron_day: 'Every day at {t}', cron_work: 'Every weekday at {t}', cron_week: 'Every {d} at {t}', cron_month: 'Every month on day {d} at {t}', resumed: 'Your empty quickscan is ready again',
    workshop_start: "Start a quickscan",
    workshop_title: "Find your next use case",
    workshop_intro: "Explore a bottleneck from daily work. Talk it through with the AI consultant or work through the interview in writing.",
    quickscan: "Quickscan",
    deepdive: "Process deep dive",
    plan_title: "Synthwave Automation Plan",
    ask_discover: "Which recurring task takes your team time? Walk me through the last time it happened.",
    ask_chosen: "Which solution would you like to test on a small scale?",
    ask_design: "What happened in the most recent case, from request to handover?",
    ask_playbook: "What should the pilot demonstrate, and who decides whether to proceed?",
    type_answer: "Type an answer",
    start_interview: "Start voice interview",
    end_interview: "End interview",
    connecting: "Connecting…",
    mute_mic: "Mute microphone",
    unmute_mic: "Unmute microphone",
    unavailable: "Voice is currently unavailable. You can continue the interview in writing.",
    captions: "Live conversation",
    share_hint: "Show your workflow using your camera or screen.",
    audio_only: "Video is unavailable on this connection. You can keep talking.",
    exception_h: "Exceptions and handover",
    pilot_h: "Pilot acceptance criteria",
    requirements: "Prerequisites",
    ready_when: "Ready when",
    open_owner: "Owner to confirm",
    unknown_time: "To be measured",
    compare: "Compare solutions",
    visual_goal: "Desired outcome",
    visual_opportunity: "Bottleneck",
    visual_solution: "Solution and experiment",
    n_goal: 'Desired outcome', n_pain: 'Pain point', n_opp: 'Opportunity', n_sol: 'Solution', untitled: 'Untitled use case', cause: 'Cause', test: 'Smallest test',
    q_quick: 'Quick wins', q_big: 'Big bets', q_fill: 'Fill-ins', q_pit: 'Money pit',
    tab_uc: 'Use cases', tab_backlog: 'Backlog', tab_pb: 'Playbooks', nav_work: 'Work', nav_home: 'Overview', setup_h: 'Finish setting up', none_in_view: 'Nothing in this view', none_in_view_p: 'Choose another view to see more use cases.', nav_me: 'About you', nav_prompts: 'Prompts', nav_profile: 'Organisation profile', nav_org: 'Organisation', nav_chart: 'Org chart', nav_teams: 'Manage teams', nav_mgmt: 'Management', nav_recent: 'Recent', nav_help: 'How this screen works', conv_hide: 'Hide conversation', conv_show: 'Show conversation', view_matrix: 'Matrix', view_tree: 'Opportunity tree', to_backlog: 'To backlog', in_backlog: 'In backlog', all_to_backlog: 'All opportunities to the backlog', make_pb: 'Turn it into a Playbook', no_goal: 'Other',
    studio: 'Studio', intro: 'Discover where AI takes work off your hands, design the process and let the Super Agent build it.',
    new_uc: 'New quickscan', team: 'Team', none: 'No team', title_ph: 'Name of this use case', back: 'Use cases',
    p_discover: 'Quickscan', p_design: 'Process deep dive', p_playbook: 'Automation plan', p_build: 'Build', p_measure: 'Measure',
    conv: 'Conversation', send: 'Send', speak: 'Speak', listening: 'Listening…', thinking: 'The Super Agent is thinking…',
    ph_discover: 'Tell about your work: what do you do every week, what takes a lot of time, what goes wrong?',
    ph_design: 'Describe how the process runs now, step by step: who does what, in which system, how long?',
    ph_playbook: 'Extra wishes for the build plan (optional), for example rhythm or who reviews.',
    g_processes: 'Current processes', g_processes_d: 'Describe what your team does every day',
    g_pain: 'Pain points', g_pain_d: 'What takes too much time or effort?', g_goals: 'Goals', g_goals_d: 'What would you like to improve?',
    topics: 'Example topics', t1: 'Handling email and communication', t2: 'Processing and reviewing documents',
    t3: 'Entering data and reporting', t4: 'Following up customers',
    goals: 'Goals', opps: 'Opportunities and solutions', impact: 'Impact', effort: 'Effort', choose: 'Choose', chosen: 'Chosen',
    quick_win: 'Quick win', next_design: 'Continue to design', next_playbook: 'Make the build plan', next_build: 'Dry run',
    as_is: 'As it is', to_be: 'As it will be', metrics: 'Success measures', reuse: 'Already exists',
    bl_title: 'Baseline', bl_freq: 'How often', bl_freq_unknown: 'to be determined', bl_min: 'Manual work per run', bl_hours: 'Hours per week', freq_day: 'per day', freq_week: 'per week', freq_month: 'per month', decision: 'Decision', replaces: 'Replaces step', data: 'Data', d_public: 'Public', d_internal: 'Internal', d_confidential: 'Confidential', d_personal: 'Personal data', open_q: 'Still needed to build',
    a_bot: 'New bot, visible to you only, works for the team', instructions: 'Instructions', live: 'Talk live', live_stop: 'Stop live', live_on: 'Live conversation with the Super Agent: it fills the canvas while you talk. What you say also lands in the text box.', open_work: 'Open work', conn_ok: 'Already connected', conn_req: 'Requested from admins', conn_none: 'Not in the catalogue; request it in Connections',
    b_scout:'Scout', b_swarm:'Swarm', b_screen:'Bot Screen', b_cli:'CLI', b_mcp:'MCP', b_tool:'Tool', advisory:'Proposal · verify permissions and configure separately. Studio will not activate it.', b_task: 'Scheduled task', b_skill: 'Skill', b_bot: 'Bot', b_human: 'Stays human', b_connection: 'Connection', b_custom: 'Custom',
    include: 'Include', name: 'Name', schedule: 'Rhythm (cron)', prompt: 'Instruction', before: 'Min. before', now: 'Min. now', per: 'Per',
    per_run: 'run', per_day: 'day', per_week: 'week', description: 'Description', content: 'Way of working', who: 'Who', what: 'What',
    provider: 'System', save: 'Save', saved: 'Saved', regenerate: 'Propose again',
    dry_title: 'Dry run: this is what will happen', dry_note: 'Tasks are created paused. Nothing is sent or switched on until you do it.',
    a_task: 'New scheduled task, paused, with its value', a_skill: 'New skill (for non-admins first for approval)',
    a_human: 'Task on the Kanban board for a person', a_connection: 'Connection: connect yourself in Connections', a_reuse: 'Reuse existing',
    build: 'Build', building: 'Building…', built: 'Done', failed: 'Failed', skipped: 'Skipped',
    confirm_build: 'Are you sure? The parts below are created under your own rights.',
    open_task: 'Open scheduled tasks', open_skills: 'Open skills', open_kanban: 'Open Kanban', open_conn: 'Open Connections', open_mgmt: 'Open Management',
    measure_intro: 'Switch the tasks on after a test run. Then you see here what this use case really gives back. Management also counts the times when there was nothing to do.',
    discuss: 'Discuss in chat', delete: 'Delete', confirm_delete: 'Delete this use case?', empty_list: 'No use cases yet. Start with a conversation about your work.',
    components: 'components', built_n: 'built', need_input: 'Tell something first, then the Super Agent gets to work.',
    chat_prompt: 'I am working in Studio on the use case "{t}". Help me further: {s}',
    consultant: 'Agentic Consultant', consultant_none: 'Not assigned yet', nav_progress: 'Progress', nav_plan: 'Roadmap',
    pg_intro: 'How far each use case is, who from Synthwave works on it and what it saves per week.',
    pg_uc: 'Use case', pg_team: 'Team', pg_phase: 'Phase', pg_consultant: 'Agentic Consultant', pg_saved: 'Hours saved per week', pg_measured: 'Measured, 30 days',
    read_only: 'You can view this use case, not change it.',
    pg_empty: 'No use cases yet. Start a quickscan: together you find out what the Super Agent can take over.', pg_total: '{n} use cases, together {h} hours saved per week by design.', pg_live: 'Being measured: {n}.', pg_not_measured: 'not measured yet', pg_unknown: 'to be determined', pg_hours: 'hours'
  };
  const lang = () => ((document.documentElement.lang || 'nl').toLowerCase().startsWith('en') ? 'en' : 'nl');
  const w = (k, v) => { let s = (lang() === 'en' ? EN : NL)[k] || NL[k] || k; if (v) for (const [a, b] of Object.entries(v)) s = s.replace('{' + a + '}', b); return s; };
  const H = v => (typeof esc === 'function' ? esc(String(v ?? '')) : String(v ?? ''));
  const $id = id => document.getElementById(id);
  const toast = m => { if (typeof showToast === 'function') showToast(m); };
  const call = (p, o) => api(p, Object.assign({ timeoutToast: false }, o || {}));
  const post = (p, b) => call(p, { method: 'POST', body: JSON.stringify(b) });
  const errMsg = e => (e && e.message) || String(e);
  const PHASES = ['discover', 'design', 'playbook', 'build', 'measure'];

  const St = { partners: [], progress: null, list: null, teams: [], doc: null, busy: false, listening: false, rec: null, draft: '', building: false, presetTeam: '', tab: 'home', backTab: '', scope: null, oppView: 'tree', backlogged: new Set(), counts: {}, me: null,
    convOpen: (() => { try { return localStorage.getItem('sp-studio-conv') !== '0'; } catch (_e) { return true; } })() };

  function root(){ return $id('mainStudio'); }
  function head(actions, title){
    const r = root();
    if (!r) return null;
    if (!r.querySelector('.main-view-body')) r.innerHTML = `<div class="main-view-header"><div><div class="main-view-title" data-st-title-h></div></div><div class="om-head-actions" data-st-actions></div></div><div class="main-view-body"><div class="om-wrap st-wrap" data-st-body></div></div>`;
    r.querySelector('[data-st-title-h]').textContent = title || w('tab_uc');
    r.querySelector('[data-st-actions]').innerHTML = actions || '';
    return r.querySelector('[data-st-body]');
  }

  async function loadList(){
    try {
      const d = await call('/api/studio/usecases'); St.list = d.usecases || []; St.teams = d.teams || []; St.audiences = d.audiences || {};
      St.partners = d.partners || [];
      if (window.SPPartners) window.SPPartners.set(St.partners);
    }
    catch (e) { St.list = []; toast(errMsg(e)); }
  }
  // Who the viewer is in the structure; arrives after the first paint and then adds the lens.
  function loadScope(){
    if (!window.SPScope) return;
    window.SPScope.load().then(c => { const first = !St.scope; St.scope = c; if (first && !St.doc && St.tab === 'usecases' && _currentPanel === 'studio') renderList(); }).catch(() => {});
  }
  async function loadCounts(){
    const [bl, pb, me, pr, pf, pm] = await Promise.all([
      call('/api/studio/backlog').catch(() => null), call('/api/studio/playbooks').catch(() => null),
      St.me ? Promise.resolve(St.me) : call('/api/org/structure/me').catch(() => ({ can_view: false, can_manage: false })),
      call('/api/studio/prompts').catch(() => null), call('/api/studio/profile').catch(() => null), call('/api/studio/profile?who=me').catch(() => null)]);
    St.personEmpty = !!pm && !pm.updated_at;
    St.counts = { backlog: bl ? (bl.items || []).filter(i => !['live', 'parked'].includes(i.status)).length : null, playbooks: pb ? (pb.playbooks || []).length : null,
                  prompts: pr ? (pr.prompts || []).length : null };
    St.profileEmpty = !!pf && !pf.context;
    St.profileEditable = !!(pf && pf.editable);
    St.me = me;
    void window.SPStudioTasks?.allowed?.().then(open => { if (St.jobsOpen !== open) { St.jobsOpen = open; renderSide(); } });
  }
  async function open(id){
    if (St.live || St.voiceStarting) await stopLive(false);
    St.voiceError = false;
    try { St.doc = await call('/api/studio/usecase?id=' + encodeURIComponent(id)); St.draft = ''; St.oppView = St.doc.ui_view || 'tree'; }
    catch (e) { toast(errMsg(e)); St.doc = null; }
    render();
  }
  async function save(fields, quiet){
    const id = St.doc.id;
    try {
      const result = await post('/api/studio/usecase',{id,...fields});
      if (St.doc?.id !== id) return;
      St.doc = result;
      if (!quiet) toast(w('saved'));
    }
    catch (e) { toast(errMsg(e)); }
    if ('title' in fields || 'phase' in fields) { await loadList(); renderSide(); }
  }
  function toTop(){ const box = root()?.querySelector('.main-view-body'); if (box) box.scrollTop = 0; }
  async function step(name, input){
    if (St.busy) return;
    const id = St.doc.id;
    let saved = false;
    St.busy = name; render(); toTop();
    try {
      // The model can retry once for malformed JSON. Keep the same request in flight.
      const result = await call('/api/studio/step', {method:'POST', retries:0, timeoutMs:390000,
        body:JSON.stringify({id,step:name,input:input || '',revision:St.doc.updated_at})});
      if (St.doc?.id !== id) return;
      saved = true; St.doc = result; St.oppView = result.ui_view || 'tree';
      if (St.draft.trim() === (input || '').trim()) St.draft = '';
    }
    catch (e) { toast(errMsg(e)); }
    finally { St.busy = false; render(); }
    if (saved) toTop();
    await loadList(); renderSide();
    return saved;
  }

  async function prepare(id, solutionId, revision){
    if (St.busy || St.preparing) return;
    St.preparing = true;
    try {
      await window.SPStudio.openUseCase(id);
      const doc = St.doc;
      if (doc?.id !== id || doc.editable === false || _currentPanel !== 'studio') return;
      if (revision != null && revision !== doc.updated_at) throw Error(SPPortfolio.t('scopeChanged'));
      const active = () => St.doc?.id === id && _currentPanel === 'studio';
      const match = allSolutions(doc).find(s => s.id === solutionId);
      if (!match || (doc.selected && doc.selected !== match.id && doc.selected !== match.opp.id)) throw Error(SPPortfolio.t('scopeChanged'));
      if (doc.selected && doc.playbook?.components?.length && (!doc.plan_solution || doc.plan_solution === match.id)) { await save({phase:'playbook'},true); if(active())render(); return; }
      if (!doc.selected) {
        const selected = await post('/api/studio/usecase',{id,selected:match.id,revision:doc.updated_at});
        if (!active()) return;
        St.doc = selected;
      }
      const needsDesign = !doc.selected || !St.doc.process?.to_be?.length || (St.doc.process_solution && St.doc.process_solution !== match.id);
      if (needsDesign && !await step('design','')) return;
      if (active() && St.doc.process?.to_be?.length) await step('playbook','');
    } catch(e) { toast(errMsg(e)); }
    finally { St.preparing = false; }
  }

  // ── Landing ────────────────────────────────────────────────────────────────
  function tabsHtml(){
    return `<div class="om-seg st-tabs" role="tablist">${[['usecases', 'tab_uc'], ['backlog', 'tab_backlog'], ['playbooks', 'tab_pb']].map(([k, l]) => `<button type="button" role="tab" aria-selected="${St.tab === k}" aria-pressed="${St.tab === k}" data-st-tab="${k}">${H(w(l))}</button>`).join('')}</div>`;
  }
  // The two "finish setting up" pointers share one calm card: one row each, no second primary button.
  function setupHtml(){
    const me = St.personEmpty && window.SPIntake ? `<div class="st-setup-row st-me-hint">${icon('me')}<span>${H(window.SPIntake.hintMe())}</span><button type="button" class="sm-btn" data-st-hub-go="me">${H(window.SPIntake.openMe())}</button></div>` : '';
    const org = St.profileEmpty && St.profileEditable && window.SPPrompts ? `<div class="st-setup-row st-org-hint">${icon('profile')}<span>${H(window.SPPrompts.pfHint())}</span><button type="button" class="sm-btn" data-st-hub-go="profile">${H(window.SPPrompts.pfOpen())}</button></div>` : '';
    return me || org ? `<section class="om-card st-setup" aria-label="${H(w('setup_h'))}"><div class="st-setup-label">${H(w('setup_h'))}</div>${me}${org}</section>` : '';
  }
  // The partner named on a use case: their badge with the name, or nothing.
  function consultantBadge(email){
    const P = window.SPPartners, p = P && email ? P.get(email) : null;
    return p ? `<span class="om-badge sp-partner" title="${H(P.label(p.role))}">${H(P.name(p))} · ${H(P.short(p.role))}</span>` : '';
  }
  const hours = v => (v == null ? '' : Number(v).toLocaleString(lang() === 'en' ? 'en-GB' : 'nl-NL', { maximumFractionDigits: 1 }));
  // Progress for the customer: use case, phase, consultant, hours saved per week.
  function progressHtml(){
    const d = St.progress;
    if (!d) return `<div class="wp-skeleton" aria-busy="true"><span></span><span></span></div>`;
    if (d.error) return `<div class="om-empty"><p>${H(d.error)}</p></div>`;
    const rows = d.use_cases || [];
    const P = window.SPPartners;
    const team = P ? P.teamHtml(false) : '';
    if (!rows.length) return `<p class="om-intro">${H(w('pg_intro'))}</p><div class="om-empty"><p>${H(w('pg_empty'))}</p><div class="om-actions"><button type="button" class="sm-btn primary" data-st-new>${H(w('new_uc'))}</button></div></div>${team}`;
    // The answer first (how many, what it saves), then the list, then who works on it.
    const live = rows.filter(r => r.phase === 'measure').length;
    return `<p class="om-intro">${H(w('pg_intro'))}</p>
      <p class="st-progress-sum">${H(w('pg_total', { n: String(d.totals.use_cases), h: hours(d.totals.hours_week_saved) }))}${live ? ' ' + H(w('pg_live', { n: String(live) })) : ''}</p>
      <div class="om-table-wrap st-progress"><table class="om-table"><thead><tr><th>${H(w('pg_uc'))}</th><th>${H(w('pg_phase'))}</th><th>${H(w('pg_consultant'))}</th><th class="num">${H(w('pg_saved'))}</th><th class="num">${H(w('pg_measured'))}</th></tr></thead>
        <tbody>${rows.map(r => `<tr><td><button type="button" class="om-link st-progress-open" data-st-open="${H(r.id)}">${H(r.title || w('untitled'))}</button><div class="om-small om-muted">${H(r.team_name || w('none'))}${r.owner_name ? ' · ' + H(r.owner_name) : ''}</div></td>
          <td><span class="om-badge">${H(w('p_' + (r.phase || 'discover')))}</span></td>
          <td>${r.consultant ? `${H(r.consultant_name || r.consultant)}` : `<span class="om-muted">${H(w('consultant_none'))}</span>`}</td>
          <td class="num">${r.hours_week_saved == null ? `<span class="om-muted">${H(w('pg_unknown'))}</span>` : H(hours(r.hours_week_saved)) + ' ' + H(w('pg_hours'))}</td>
          <td class="num">${r.measured_hours_saved_30d ? H(hours(r.measured_hours_saved_30d)) + ' ' + H(w('pg_hours')) : `<span class="om-muted">${H(w('pg_not_measured'))}</span>`}</td></tr>`).join('')}</tbody></table></div>
      ${team}`;
  }
  async function loadProgress(){
    try { St.progress = await call('/api/studio/summary'); if (window.SPPartners) window.SPPartners.set(St.progress.partners); }
    catch (e) { St.progress = { error: errMsg(e) }; }
    if (St.tab === 'progress' && !St.doc && _currentPanel === 'studio') renderList();
  }
  function cardHtml(r, sc){
    const teamName = k => (St.teams.find(t => t.key === k) || {}).name || (sc && k ? window.SPScope.teamName(sc, k) : '');
    const group = r.scan_scope === 'department' ? (St.audiences?.department?.[r.department] || r.department) : teamName(r.team);
    const audience = r.scan_scope ? [SPPortfolio.t(r.scan_scope),group].filter(Boolean).join(' · ')
      : teamName(r.team || (sc && window.SPScope.primaryTeam(sc,r.owner))) || w('none');
    const other = sc && r.owner && String(r.owner).toLowerCase() !== sc.email;
    return `<button type="button" class="st-card" data-st-open="${H(r.id)}">
          <span class="st-card-title ${r.title ? '' : 'st-side-untitled'}">${H(r.title || w('untitled'))}</span>
          <span class="om-muted om-small">${H(audience)} · ${H(w('p_' + (r.phase || 'discover')))}</span>
          <span class="st-card-meta">${consultantBadge(r.consultant)}<span class="om-badge">${H(r.components || 0)} ${H(w('components'))}</span>${r.built ? `<span class="om-badge ok">${H(r.built)} ${H(w('built_n'))}</span>` : ''}<span data-stk-badge="usecase:${H(r.id)}"></span>${other ? `<span class="st-card-owner">${window.SPScope.face(sc, r.owner, 'st-face-xs')}${H(window.SPScope.personName(r.owner))}</span>` : ''}</span>
        </button>`;
  }
  function renderList(){
    if (St.tab === 'home' && !window.SPWorkplace) St.tab = 'usecases';
    if (St.tab === 'home') {
      const body = head(`<button type="button" class="sm-btn primary" data-st-new>${ic('plus')}${H(w('new_uc'))}</button>`, w('nav_home'));
      if (body) window.SPWorkplace.render(body, { setup: setupHtml() });
      return;
    }
    if (St.tab === 'plan' && window.SPPlan) {
      const body = head('', w('nav_plan'));
      if (body) void window.SPPlan.render(body);
      return;
    }
    if (St.tab === 'progress') {
      const body = head('', w('nav_progress'));
      if (body) body.innerHTML = progressHtml();
      return;
    }
    if ((St.tab === 'me' || St.tab === 'profile') && window.SPIntake) {
      const body = head('', w(St.tab === 'me' ? 'nav_me' : 'nav_profile'));
      if (body) window.SPIntake.render(body, St.tab === 'me' ? 'me' : 'org');
      return;
    }
    if (St.tab === 'roadmap') {
      const body = head('', SPPortfolio.t('roadmap'));
      if (body) void SPPortfolio.render(body);
      return;
    }
    if (St.tab === 'prompts' && window.SPPrompts) {
      const body = head('', w('nav_prompts'));
      if (body) window.SPPrompts.render(body, 'prompts');
      return;
    }
    if (St.tab === 'jobs' && window.SPStudioTasks) {
      const body = head('', w('nav_jobs'));
      if (body) void window.SPStudioTasks.render(body);
      return;
    }
    if (St.tab !== 'usecases' && window.SPLibrary) {
      const body = head('', w(St.tab === 'backlog' ? 'tab_backlog' : 'tab_pb'));
      if (body) window.SPLibrary.render(body, St.tab, St.teams);
      return;
    }
    const body = head('', w('tab_uc'));
    if (!body) return;
    const rows = St.list || [];
    // The lens (mine, my team, organisation) and the grouping per team need the structure;
    // without it the list simply shows everything, as it always did.
    const sc = window.SPScope ? St.scope : null;
    let shown = rows.map(r => ({ row: r, owner: r.owner, team: r.team })), bar = '', lens = 'org';
    if (sc && rows.length) {
      shown = rows.map(r => ({ row: r, owner: r.owner, department:r.department, team: r.team || (r.department ? '' : window.SPScope.primaryTeam(sc,r.owner)) }));
      const counts = new Set(window.SPScope.lenses(sc).map(l => shown.filter(it => window.SPScope.match(sc, it, l)).length));
      if (counts.size > 1) {
        lens = window.SPScope.getLens(sc, 'usecases', 'org');
        bar = `<div class="st-lens-bar">${window.SPScope.barHtml(sc, 'usecases', shown, lens)}</div>`;
        shown = shown.filter(it => window.SPScope.match(sc, it, lens));
      }
    }
    const groups = sc && lens !== 'mine' && !shown.some(it=>it.department) ? window.SPScope.groupByTeam(sc, shown) : [];
    const cards = groups.length > 1
      ? groups.map(g => `<div class="st-group"><div class="st-group-label">${g.department && g.department !== g.name ? `<span>${H(g.department)}</span>` : ''}<strong>${H(g.name)}</strong><span class="om-side-count">${g.items.length}</span></div><div class="st-cards">${g.items.map(it => cardHtml(it.row, sc)).join('')}</div></div>`).join('')
      : `<div class="st-cards">${shown.map(it => cardHtml(it.row, sc)).join('')}</div>`;
    body.innerHTML = `<section class="st-workshop-entry"><div><h2>${H(w('workshop_title'))}</h2><p>${H(w('workshop_intro'))}</p>
        ${SPPortfolio.scanPicker(St.audiences,St.newAudience)}<div class="ucp-entry-actions"><button type="button" class="sm-btn primary" data-st-new>${ic('plus')}${H(w('workshop_start'))}</button><button type="button" class="sm-btn" data-st-hub-go="roadmap">${ic('roadmap')}${H(SPPortfolio.t('roadmap'))}</button></div></div>
        <ol class="st-workshop-path">${['visual_goal','visual_opportunity','visual_solution'].map(k => '<li>'+H(w(k))+'</li>').join('')}</ol></section>
      ${setupHtml()}${bar}
      ${!rows.length ? ''
      : shown.length ? `<div class="st-list" data-tour="studio-usecases">${cards}</div>`
      : `<div class="om-empty" data-tour="studio-usecases"><h3>${H(w('none_in_view'))}</h3><p>${H(w('none_in_view_p'))}</p></div>`}`;
    void window.SPStudioTasks?.mount?.(body);
  }

  // ── Use case ───────────────────────────────────────────────────────────────
  // How far the work itself has come. Looking back at an earlier step never locks a later one.
  function reached(doc){
    if ((doc.build_log || []).length) return 4;
    if (((doc.playbook || {}).components || []).length) return 3;
    if (((doc.process || {}).to_be || []).length) return 2;
    return doc.selected ? 1 : 0;
  }
  function hasResult(doc){
    const phase = doc.phase || 'discover';
    if (phase === 'discover') return !!(doc.opportunities || []).length;
    if (phase === 'design') return !!((doc.process || {}).to_be || []).length;
    if (phase === 'playbook') return !!((doc.playbook || {}).components || []).length;
    return true;
  }
  function stepper(doc){
    const cur = PHASES.indexOf(doc.phase || 'discover'), reach = reached(doc);
    return `<ol class="st-stepper" data-tour="studio-steps">${PHASES.map((p, i) => `<li><button type="button" data-st-phase="${p}" aria-current="${i === cur ? 'step' : 'false'}" class="${i !== cur && i < reach ? 'done' : ''}" ${i > Math.max(cur + 1, reach) ? 'disabled' : ''}><span>${i !== cur && i < reach ? ic('check', 13) : i + 1}</span><b class="st-step-label">${H(w('p_' + p))}</b></button></li>`).join('')}</ol>`;
  }
  function interviewHtml(doc){
    if (!St.live && !['discover','design','playbook'].includes(doc.phase || 'discover')) return '';
    const design = doc.phase === 'design', plan = doc.phase === 'playbook';
    const question = design ? doc.process?.questions?.[0] || w('ask_design') : plan ? w('ask_playbook')
      : doc.questions?.[0] || (doc.opportunities?.length ? w('ask_chosen') : SPPortfolio.opening(doc));
    const voice = doc.owner === window.__GOV_ME__?.email ? window.synPulseVoice : null;
    return `<section class="st-interview ${hasResult(doc) && !St.live ? 'compact' : ''}"><div><h2>${H(w(design ? 'deepdive' : plan ? 'plan_title' : 'quickscan'))}</h2>
      <p class="st-interview-question">${H(question)}</p></div>
      ${doc.editable === false ? '' : `<div class="st-interview-actions">
      ${voice ? `<button type="button" class="sm-btn primary" data-st-live aria-pressed="${!!St.live}" ${St.voiceStarting ? 'disabled' : ''}>${ic(St.live ? 'stop' : 'mic')}${H(w(St.voiceStarting ? 'connecting' : St.live ? 'end_interview' : 'start_interview'))}</button>` : ''}
      ${St.live ? `<button type="button" class="sm-btn" data-st-voice-mic>${H(w(voice.muted ? 'unmute_mic' : 'mute_mic'))}</button>` : ''}
      ${St.live?.video ? `<button type="button" class="sm-btn" data-st-share="camera" hidden></button>
        <button type="button" class="sm-btn" data-st-share="screen" hidden></button>` : ''}
      <button type="button" class="sm-btn" data-st-answer>${ic('type')}${H(w('type_answer'))}</button></div>`}
      ${St.live?.video ? `<div class="st-interview-media">
        <div><p role="status" data-st-share-status></p></div>
        <div data-st-preview></div></div>` : ''}
      ${St.voiceError ? `<p class="st-interview-status" role="status">${H(w('unavailable'))}</p>` : ''}</section>`;
  }
  function convHtml(doc){
    const notes = doc.notes || [];
    const ph = doc.phase === 'design' ? 'ph_design' : doc.phase === 'playbook' ? 'ph_playbook' : 'ph_discover';
    const canSend = ['discover', 'design', 'playbook'].includes(doc.phase || 'discover');
    const hasSpeech = !!(window.SpeechRecognition || window.webkitSpeechRecognition);
    return `<section class="st-conv" data-tour="studio-conversation" aria-label="${H(w('conv'))}">
      <div class="st-notes ${notes.length || St.busy ? '' : 'empty'}" aria-live="polite">${notes.map(n => `<div class="st-note ${n.role}">${H(n.text)}</div>`).join('')}${St.busy ? `<div class="st-note agent st-thinking">${H(w('thinking'))}</div>` : ''}</div>
      ${St.live ? `<div class="st-live-note"><strong>${H(w('captions'))}</strong><p data-st-caption></p></div>` : ''}
      ${St.live && St.live.tasks.length ? `<div class="st-live-tasks">${St.live.tasks.map(tk => `<div class="om-row"><span class="om-dot ${tk.status === 'done' ? 'ok' : tk.status === 'error' ? 'error' : 'new'}"></span><div class="om-row-main"><div class="om-row-title">${H(tk.title || '')}</div><div class="om-row-sub">${H(tk.status || '')}</div></div>${tk.session_id ? `<button type="button" class="sm-btn" data-st-open-session="${H(tk.session_id)}">${H(w('open_work'))}</button>` : ''}</div>`).join('')}</div>` : ''}
      ${doc.editable === false ? `<p class="om-small om-muted st-read-only" data-st-read-only>${H(w('read_only'))}</p>` : ''}
      ${canSend && doc.editable !== false ? `<form class="st-compose" data-st-send>
        <textarea name="input" rows="4" placeholder="${H(w(ph))}" aria-label="${H(w(ph))}">${H(St.draft)}</textarea>
        <div class="st-compose-actions">
          ${hasSpeech ? `<button type="button" class="sm-btn" data-st-mic aria-pressed="${St.listening}">${ic(St.listening ? 'stop' : 'mic')}${H(St.listening ? w('listening') : w('speak'))}</button>` : ''}
          <button type="button" class="sm-btn" data-st-chat>${ic('prompts')}${H(w('discuss'))}</button>
          <button type="submit" class="sm-btn primary" ${St.busy ? 'disabled' : ''}>${ic('send')}${H(w('send'))}</button>
        </div></form>` : ''}
    </section>`;
  }
  function guideHtml(){
    return `<div class="st-guide">${[['g_processes', 'g_processes_d'], ['g_pain', 'g_pain_d'], ['g_goals', 'g_goals_d']].map(([a, b]) => `<div class="om-card"><strong>${H(w(a))}</strong><p class="om-muted om-small">${H(w(b))}</p></div>`).join('')}</div>
      <p class="om-small om-muted" style="margin-top:14px">${H(w('topics'))}</p><div class="om-chips">${['t1', 't2', 't3', 't4'].map(k => `<button type="button" class="om-chip st-topic" data-st-topic="${H(w(k))}">${H(w(k))}</button>`).join('')}</div>`;
  }
  function allSolutions(doc){
    const out = [];
    (doc.opportunities || []).forEach((o, i) => (o.solutions || []).forEach((s, j) => out.push(Object.assign({}, s, { opp: o, label: (i + 1) + '.' + (j + 1) }))));
    return out;
  }
  function solRow(doc, s){
    const sel = doc.selected === s.id;
    const key = doc.id + ':' + s.id;
    return `<div class="om-row ${sel ? 'st-row-sel' : ''}"><span class="st-num st-num-wide">${H(s.label)}</span>
      <div class="om-row-main"><div class="om-row-title">${H(s.title)}</div><div class="om-row-sub">${H(s.how || '')}${s.test ? ' · ' + H(w('test')) + ': ' + H(s.test) : ''}</div></div>
      <div class="om-row-actions">${block(s.building_block)}<span class="om-small om-muted">${H(w('impact'))} ${s.impact} · ${H(w('effort'))} ${s.effort}</span>
        <button type="button" class="sm-btn" data-st-backlog="${H(s.id)}" ${St.backlogged.has(key) ? 'disabled' : ''}>${H(St.backlogged.has(key) ? w('in_backlog') : w('to_backlog'))}</button>
        <button type="button" class="sm-btn ${sel ? 'primary' : ''}" data-st-select="${H(s.id)}">${H(sel ? w('chosen') : w('choose'))}</button></div></div>`;
  }
  function matrixHtml(doc){
    const sols = allSolutions(doc);
    const pos = o => `left:${(o.effort - 1) / 4 * 86 + 4}%;bottom:${(o.impact - 1) / 4 * 82 + 6}%`;
    return `<div class="st-matrix" role="group" aria-label="${H(w('impact'))} / ${H(w('effort'))}">
        <span class="st-quad q1">${H(w('q_quick'))}</span><span class="st-quad q2">${H(w('q_big'))}</span><span class="st-quad q3">${H(w('q_fill'))}</span><span class="st-quad q4">${H(w('q_pit'))}</span>
        <span class="st-axis y" style="top:auto;bottom:50%;left:4px;writing-mode:vertical-rl;transform:rotate(180deg)">${H(w('impact'))} ↑</span><span class="st-axis x" style="bottom:4px;right:50%;transform:translateX(50%)">${H(w('effort'))} →</span>
        ${sols.map(s => `<button type="button" class="st-dot ${doc.selected === s.id ? 'sel' : ''}" style="${pos(s)}" data-st-select="${H(s.id)}" title="${H(s.title + ' (' + s.opp.title + ')')}">${H(s.label)}</button>`).join('')}
      </div>
      <div class="st-opp-list">${(doc.opportunities || []).map((o, i) => `<div class="om-card st-opp-card"><div class="st-opp-head"><span class="st-node-kind">${H(w('n_opp'))} ${i + 1}</span><strong>${H(o.title)}</strong>${o.evidence ? `<q>${H(o.evidence)}</q>` : ''}${o.cause ? `<span class="om-small om-muted">${H(w('cause'))}: ${H(o.cause)}</span>` : ''}</div>
        ${allSolutions(doc).filter(s => s.opp.id === o.id).map(s => solRow(doc, s)).join('')}</div>`).join('')}</div>`;
  }
  function treeHtml(doc){
    const goals = (doc.goals || []).map(g => g.name);
    const groups = Object.create(null);
    for (const o of doc.opportunities || []) {
      const g = goals.includes(o.goal) ? o.goal : (goals.length === 1 ? goals[0] : w('no_goal'));
      (groups[g] = groups[g] || []).push(o);
    }
    const order = goals.concat(Object.keys(groups).filter(k => !goals.includes(k)));
    const sols = allSolutions(doc);
    return `<div class="st-tree" role="tree">${order.filter(g => groups[g]).map(g => {
      const goal = (doc.goals || []).find(x => x.name === g) || {};
      return `<div class="st-tree-goal" role="treeitem" aria-expanded="true"><div class="st-node goal"><span class="st-node-kind">${H(w('n_goal'))}</span><strong>${H(g)}</strong>${goal.kpi ? `<span class="om-small om-muted">${H(goal.kpi)}${goal.baseline || goal.target ? ' · ' + H(goal.baseline || '?') + ' → ' + H(goal.target || '?') : ''}</span>` : ''}</div>
        <div class="st-tree-children" role="group">${groups[g].map(o => `<div class="st-tree-opp">
          <div class="st-node pain"><span class="st-node-kind">${H(w('n_opp'))}</span><strong>${H(o.title)}</strong>${o.evidence ? `<q>${H(o.evidence)}</q>` : ''}${o.cause ? `<span class="om-small om-muted">${H(w('cause'))}: ${H(o.cause)}</span>` : ''}</div>
          <div class="st-tree-sols">${sols.filter(s => s.opp.id === o.id).map(s => `<div class="st-node sol bb-${H(s.building_block)} ${doc.selected === s.id ? 'sel' : ''}">
            <span class="st-node-kind">${H(w('n_sol'))} ${H(s.label)}</span><strong>${H(s.title)}</strong>
            <span class="st-node-meta">${block(s.building_block)}<span>${H(w('impact'))} ${s.impact}</span><span>${H(w('effort'))} ${s.effort}</span></span>
            ${s.test ? `<span class="om-small om-muted">${H(w('test'))}: ${H(s.test)}</span>` : ''}
            <span class="st-node-actions"><button type="button" class="sm-btn ${doc.selected === s.id ? 'primary' : ''}" data-st-select="${H(s.id)}">${H(doc.selected === s.id ? w('chosen') : w('choose'))}</button><button type="button" class="sm-btn" data-st-backlog="${H(s.id)}" ${St.backlogged.has(doc.id + ':' + s.id) ? 'disabled' : ''}>${H(St.backlogged.has(doc.id + ':' + s.id) ? w('in_backlog') : w('to_backlog'))}</button></span></div>`).join('')}</div>
        </div>`).join('')}</div></div>`;
    }).join('')}</div>`;
  }
  function discoverHtml(doc){
    if (!(doc.opportunities || []).length) return guideHtml();
    const picked = allSolutions(doc).find(s => s.id === doc.selected || s.opp.id === doc.selected);
    return `${St.oppView === 'matrix' ? `<h3>${H(w('goals'))}</h3><div class="st-goals">${(doc.goals || []).map(g => `<div class="om-card st-goal"><span class="st-node-kind">${H(w('n_goal'))}</span><strong>${H(g.name)}</strong><span class="om-muted om-small">${H(g.kpi)}</span>${g.baseline || g.target ? `<span class="st-kpi"><b>${H(g.baseline || '?')}</b> → <b>${H(g.target || '?')}</b></span>` : ''}</div>`).join('')}</div>` : ''}
      <div class="om-section-head" style="margin-top:20px" data-tour="studio-opportunities"><h3>${H(w('compare'))}</h3><div class="om-seg" style="margin-left:auto">${['matrix', 'tree'].map(v => `<button type="button" aria-pressed="${St.oppView === v}" data-st-oppview="${v}">${ic(v, 15)}${H(w('view_' + v))}</button>`).join('')}</div></div>
      ${St.oppView === 'tree' ? treeHtml(doc) : matrixHtml(doc)}
      <div class="om-value-actions" style="margin-top:8px"><button type="button" class="sm-btn" data-st-backlog-all>${H(w('all_to_backlog'))}</button><button type="button" class="sm-btn" data-st-hub-go="roadmap">${ic('roadmap')}${H(SPPortfolio.t('roadmap'))}</button>${picked && doc.editable !== false ? `<button type="button" class="sm-btn" data-st-prepare="${H(picked.id)}">${H(SPPortfolio.t('action'))}</button>` : ''}</div>
      <div class="st-next"><span class="st-next-label" title="${H(picked ? picked.title : '')}">${H(picked ? w('chosen') + ': ' + picked.title : w('choose_hint'))}</span><button type="button" class="sm-btn primary" data-st-goto="design" ${doc.selected ? '' : 'disabled'}>${H(w('next_design'))}</button></div>`;
  }
  function laneHtml(steps, toBe){
    return `<div class="st-lane">${(steps || []).map((s, i) => `<div class="st-step ${toBe ? 'bb-' + (s.building_block || 'human') : ''} ${!toBe && s.pain ? 'has-pain' : ''}">
        <span class="st-step-n">${i + 1}${!toBe && s.decision ? ` <span class="om-badge st-decision">${H(w('decision'))}</span>` : ''}</span><strong>${H(s.step)}</strong>
        <span class="om-small om-muted">${H(s.actor)}${s.minutes ? ' · ' + s.minutes + ' min' : ''}</span>
        ${!toBe && (s.tools || []).length ? `<span class="st-tools">${s.tools.map(t => `<span class="st-tool">${H(t)}</span>`).join('')}</span>` : ''}
        ${!toBe && s.pain ? `<span class="om-small st-pain">${H(s.pain)}</span>` : ''}
        ${toBe ? `${block(s.building_block || 'human')}${s.note ? `<span class="om-small">${H(s.note)}</span>` : ''}${(s.replaces || []).length ? `<span class="om-small om-muted">${H(w('replaces'))} ${H(s.replaces.join(', '))}</span>` : ''}${(s.reuse || []).length ? `<span class="om-small st-reuse">${H(w('reuse'))}: ${H(s.reuse.join(', '))}</span>` : ''}` : ''}
      </div>`).join('')}</div>`;
  }
  const num = v => Number(v || 0).toLocaleString(lang() === 'en' ? 'en-GB' : 'nl-NL', {maximumFractionDigits: 1});
  function baselineHtml(p){
    const b = p.baseline || {}, f = p.frequency || {};
    if (!(p.as_is || []).length && !p.data_sensitivity) return '';
    const freq = f.count ? `${f.count} ${w('freq_' + (f.per || 'week'))}` : w('bl_freq_unknown');
    const cell = (key, label, before, after) => `<div class="om-card st-bl"><span class="st-node-kind st-with-ic">${ic(key, 14)}${H(label)}</span><span class="st-kpi"><b>${H(before)}</b>${after !== undefined ? ` → <b>${H(after)}</b>` : ''}</span></div>`;
    return `<h3>${H(w('bl_title'))}</h3><div class="st-bl-row" data-tour="studio-baseline">
      ${cell('repeat', w('bl_freq'), freq)}
      ${cell('timer', w('bl_min'), b.minutes_before != null ? b.minutes_before + ' min' : w('unknown_time'), b.minutes_after != null ? b.minutes_after + ' min' : w('unknown_time'))}
      ${b.hours_week_before != null ? cell('calendar', w('bl_hours'), num(b.hours_week_before) + ' u', b.hours_week_after != null ? num(b.hours_week_after) + ' u' : w('unknown_time')) : ''}
      ${p.data_sensitivity ? `<div class="om-card st-bl st-data-${H(p.data_sensitivity)}"><span class="st-node-kind st-with-ic">${ic('shield', 14)}${H(w('data'))}</span><b>${H(w('d_' + p.data_sensitivity))}</b>${p.data_note ? `<span class="om-small om-muted">${H(p.data_note)}</span>` : ''}</div>` : ''}
    </div>`;
  }
  function designHtml(doc){
    const p = doc.process || {};
    const chosen = allSolutions(doc).find(s => s.id === doc.selected) || allSolutions(doc).find(s => s.opp.id === doc.selected);
    const head = chosen ? `<div class="st-chosen"><span class="st-node-kind">${H(w('n_opp'))}</span> ${H(chosen.opp.title)}<br><span class="st-node-kind">${H(w('n_sol'))}</span> <strong>${H(chosen.title)}</strong> ${block(chosen.building_block)}</div>` : '';
    if (!(p.to_be || []).length) return `${head}<p class="om-muted">${H(w('ph_design'))}</p>`;
    return `${head}${baselineHtml(p)}<h3 style="margin-top:18px">${H(w('as_is'))}</h3>${laneHtml(p.as_is)}<h3 style="margin-top:18px">${H(w('to_be'))}</h3>${laneHtml(p.to_be, true)}
      ${p.exceptions?.length ? `<h3>${H(w('exception_h'))}</h3><ul class="st-exceptions">${p.exceptions.map(e => `<li><strong>${H(e.when)}</strong><span>${H([e.owner,e.action].filter(Boolean).join(' · '))}</span></li>`).join('')}</ul>` : ''}
      ${(p.metrics || []).length ? `<h3 style="margin-top:18px">${H(w('metrics'))}</h3><div class="st-goals">${p.metrics.map(m => `<div class="om-card st-goal"><strong>${H(m.name)}</strong><span class="om-small om-muted">${H(m.baseline)} → ${H(m.target)}</span></div>`).join('')}</div>` : ''}
      ${(p.questions || []).length ? `<div class="om-card st-questions"><strong>${H(w('open_q'))}</strong><ul>${p.questions.map(q => `<li>${H(q)}</li>`).join('')}</ul></div>` : ''}
      <div class="om-value-actions"><button type="button" class="sm-btn primary" data-st-make-playbook ${St.busy ? 'disabled' : ''}>${H(w('next_playbook'))}</button></div>`;
  }
  // The common rhythms in words; anything else keeps showing only the cron field.
  function cronText(value){
    const m = /^(\d{1,2}) (\d{1,2}) (\*|\d{1,2}) \* (\*|1-5|[0-7])$/.exec(String(value || '').trim());
    if (!m || +m[1] > 59 || +m[2] > 23) return '';
    const t = m[2].padStart(2, '0') + ':' + m[1].padStart(2, '0');
    if (m[3] !== '*') return m[4] === '*' && +m[3] >= 1 && +m[3] <= 31 ? w('cron_month', { d: m[3], t }) : '';
    if (m[4] === '*') return w('cron_day', { t });
    if (m[4] === '1-5') return w('cron_work', { t });
    const d = new Date(2024, 0, 7 + (+m[4] % 7)).toLocaleDateString(lang() === 'en' ? 'en-GB' : 'nl-NL', { weekday: 'long' });
    return w('cron_week', { d, t });
  }
  const advisory = c => ['swarm','scout','screen','mcp','cli','tool','custom'].includes(c.type);
  function compHtml(c, i){
    if (advisory(c)) return `<div class="st-comp om-card"><div class="st-comp-head">${block(c.type)}<strong>${H(c.name)}</strong></div>
      <p>${H([c.provider,c.why].filter(Boolean).join(' · '))}</p>
      <p class="om-small">${H(w('advisory'))}</p></div>`;
    const f = (k, label, type, extra) => `<label class="om-field">${H(label)}<input data-st-f="${k}" data-i="${i}" ${type ? 'type="' + type + '"' : ''} value="${H(c[k] ?? '')}" ${extra || ''}></label>`;
    let fields = '';
    if (c.type === 'task') fields = f('name', w('name')) + `<label class="om-field">${H(w('schedule'))}<input data-st-f="schedule" data-i="${i}" value="${H(c.schedule ?? '')}"><span class="st-cron" data-st-cron aria-live="polite">${H(cronText(c.schedule))}</span></label>` + f('before_minutes', w('before'), 'number', 'min="0"') + f('review_minutes', w('now'), 'number', 'min="0"')
      + `<label class="om-field">${H(w('per'))}<select data-st-f="per" data-i="${i}">${['run', 'day', 'week'].map(p => `<option value="${p}" ${c.per === p ? 'selected' : ''}>${H(w('per_' + p))}</option>`).join('')}</select></label>`
      + `<label class="om-field wide">${H(w('prompt'))}<textarea data-st-f="prompt" data-i="${i}" rows="4">${H(c.prompt)}</textarea></label>`;
    else if (c.type === 'bot') fields = f('name', w('name')) + f('description', w('description')) + `<label class="om-field wide">${H(w('instructions'))}<textarea data-st-f="instructions" data-i="${i}" rows="4">${H(c.instructions)}</textarea></label>`;
    else if (c.type === 'skill') fields = f('name', w('name')) + f('description', w('description')) + `<label class="om-field wide">${H(w('content'))}<textarea data-st-f="content" data-i="${i}" rows="5">${H(c.content)}</textarea></label>`;
    else if (c.type === 'human') fields = f('name', w('name')) + f('who', w('who')) + f('what', w('what'));
    else fields = f('name', w('name')) + f('provider', w('provider')) + f('why', w('what'));
    return `<div class="st-comp om-card ${c.include ? '' : 'off'}"><div class="st-comp-head">${block(c.type)}<strong>${H(c.name)}</strong>
        ${c.reuse ? `<span class="om-small st-reuse">${H(w('reuse'))}: ${H(c.reuse)}</span>` : ''}
        <label class="st-include"><input type="checkbox" data-st-include="${i}" ${c.include ? 'checked' : ''}> ${H(w('include'))}</label></div>
      <div class="om-value-form">${fields}</div></div>`;
  }
  function playbookHtml(doc){
    const comps = (doc.playbook || {}).components || [];
    const plan = doc.automation_plan || {};
    const list = (label,items) => items?.length ? `<section><h4>${H(w(label))}</h4><ul>${items.map(item => '<li>'+H(item)+'</li>').join('')}</ul></section>` : '';
    const summary = plan.outcome || plan.stages?.length || plan.pilot_criteria?.length || plan.dependencies?.length ? `<section class="st-pilot">
      ${plan.outcome ? `<h3>${H(plan.outcome)}</h3>` : ''}
      <ol>${(plan.stages || []).map(stage => `<li><strong>${H(stage.name)}</strong><p>${H(stage.action)}</p><small>${H(stage.owner || w('open_owner'))}</small>
      ${stage.ready_when ? `<p><b>${H(w('ready_when'))}</b> · ${H(stage.ready_when)}</p>` : ''}</li>`).join('')}</ol>
      <div>${list('requirements',plan.dependencies)}${list('pilot_h',plan.pilot_criteria)}</div></section>` : '';
    if (!comps.length) return `${summary}<p class="om-muted">${H(w('ph_playbook'))}</p><div class="om-value-actions"><button type="button" class="sm-btn primary" data-st-make-playbook ${St.busy ? 'disabled' : ''}>${H(w('next_playbook'))}</button></div>`;
    return `${summary}<p class="om-small om-muted">v${H((doc.playbook || {}).version)}</p><div class="st-comps" data-tour="studio-plan">${comps.map(compHtml).join('')}</div>
      <div class="om-value-actions"><button type="button" class="sm-btn" data-st-save-playbook>${H(w('save'))}</button><button type="button" class="sm-btn" data-st-make-playbook ${St.busy ? 'disabled' : ''}>${H(w('regenerate'))}</button><button type="button" class="sm-btn primary" data-st-goto="build">${H(w('next_build'))}</button></div>`;
  }
  function buildHtml(doc){
    const comps = ((doc.playbook || {}).components || []).filter(c => c.include && !advisory(c));
    if (!comps.length && (doc.playbook?.components || []).some(advisory))
      return `<h3>${H(w('dry_title'))}</h3><p>${H(w('advisory'))}</p>`;
    const log = {};
    for (const b of doc.build_log || []) log[b.key] = b;
    const done = (doc.build_log || []).length > 0;
    return `<h3>${H(w('dry_title'))}</h3><p class="om-small om-muted">${H(w('dry_note'))}</p>
      <div class="om-card" style="padding:4px 0">${comps.map(c => { const b = log[c.key]; return `<div class="om-row">
        <span class="st-type ${b ? (b.status === 'ok' ? 'ok' : b.status === 'failed' ? 'error' : 'paused') : 'new'}">${ic(c.type)}</span>
        <div class="om-row-main"><div class="om-row-title">${H(c.name)}</div><div class="om-row-sub">${H(c.reuse ? w('a_reuse') + ': ' + c.reuse + ' · ' : '')}${H(w('a_' + c.type))}${c.type === 'task' ? ` · ${c.before_minutes}→${c.review_minutes} min/${w('per_' + c.per)}` : ''}</div></div>
        <div class="om-row-actions">${b ? `<span class="om-badge ${b.status === 'ok' ? 'ok' : b.status === 'failed' ? 'error' : ''}">${H(w(b.status === 'ok' ? 'built' : b.status))}</span>${b.error ? `<span class="om-small om-muted">${H(b.error)}</span>` : ''}` : ''}</div></div>`; }).join('')}</div>
      ${St.building ? `<p class="om-small">${H(w('building'))}</p>` : done
        ? `<div class="om-value-actions"><button type="button" class="sm-btn" data-st-nav="tasks">${H(w('open_task'))}</button><button type="button" class="sm-btn" data-st-nav="skills">${H(w('open_skills'))}</button><button type="button" class="sm-btn" data-st-nav="kanban">${H(w('open_kanban'))}</button>${comps.some(c => c.type === 'connection') ? `<button type="button" class="sm-btn" data-st-nav="integrations">${H(w('open_conn'))}</button>` : ''}<button type="button" class="sm-btn primary" data-st-goto="measure">${H(w('p_measure'))}</button></div>`
        : `<div class="st-confirm" data-tour="studio-build"><span>${H(w('confirm_build'))}</span><button type="button" class="sm-btn primary" data-st-build>${ic('custom')}${H(w('build'))}</button></div>`}`;
  }
  function measureHtml(doc){
    const ok = (doc.build_log || []).filter(b => b.status === 'ok');
    return `<p class="om-intro">${H(w('measure_intro'))}</p><div data-stk-panel="usecase" data-stk-id="${H(doc.id)}"></div>${ok.length ? `<h3>${H(w('built_h'))}</h3><div class="om-card" style="padding:4px 0">${ok.map(b => `<div class="om-row"><span class="st-type ok">${ic(b.type)}</span><div class="om-row-main"><div class="om-row-title">${H(b.ref)}</div><div class="om-row-sub">${H(w('b_' + b.type))}</div></div></div>`).join('')}</div>` : ''}
      <div class="om-value-actions"><button type="button" class="sm-btn primary" data-st-make-pb>${H(w('make_pb'))}</button><button type="button" class="sm-btn" data-st-nav="tasks">${H(w('open_task'))}</button><button type="button" class="sm-btn" data-st-nav="management">${H(w('open_mgmt'))}</button></div>`;
  }
  // Who from the supplier works on this use case. Only assigned partners can be chosen.
  function consultantPick(doc){
    const P = window.SPPartners;
    const workers = St.partners.filter(p => ['consultant', 'developer'].includes(p.role));
    if (!P || !(workers.length || doc.consultant)) return '';
    if (!doc.editable) return consultantBadge(doc.consultant);
    const known = workers.some(p => p.email === doc.consultant);
    return `<label class="om-inline-form om-small om-muted st-team-pick st-consultant-pick">${H(w('consultant'))} <select class="om-select" data-st-consultant><option value="">${H(w('consultant_none'))}</option>${doc.consultant && !known ? `<option value="${H(doc.consultant)}" selected>${H(window.SPScope ? window.SPScope.personName(doc.consultant) : doc.consultant)}</option>` : ''}${workers.map(p => `<option value="${H(p.email)}" ${doc.consultant === p.email ? 'selected' : ''}>${H(P.name(p))} (${H(P.short(p.role))})</option>`).join('')}</select></label>`;
  }
  function renderDoc(){
    const doc = St.doc;
    const body = head(`<button type="button" class="sm-btn" data-st-conv-toggle aria-pressed="${St.convOpen}">${ic('prompts')}${H(St.convOpen ? w('conv_hide') : w('conv_show'))}</button>${(doc.deletable ?? doc.editable) ? `<button type="button" class="sm-btn st-quiet-danger" data-st-delete>${ic('trash')}${H(w('delete'))}</button>` : ''}`,
      w('tab_uc'));
    const r = root(); const t = r && r.querySelector('[data-st-title-h]');
    if (t && !(document.activeElement && document.activeElement.matches && document.activeElement.matches('[data-st-title]'))) t.innerHTML = `<button type="button" class="st-crumb" data-st-back>${H(w('back'))}</button><span class="st-crumb-sep" aria-hidden="true">/</span><input class="st-crumb-input" data-st-title value="${H(doc.title)}" placeholder="${H(w('title_ph'))}" aria-label="${H(w('title_ph'))}" ${doc.editable ? '' : 'readonly'}>`;
    if (!body) return;
    // The result comes first once there is one; an empty step starts with the question and the text box.
    const result = hasResult(doc), conv = St.convOpen || St.live || !result ? convHtml(doc) : '';
    const canvas = { discover: discoverHtml, design: designHtml, playbook: playbookHtml, build: buildHtml, measure: measureHtml }[doc.phase || 'discover'](doc);
    const tasks = doc.phase === 'measure' ? '' : `<div data-stk-panel="usecase" data-stk-id="${H(doc.id)}" data-stk-linked></div>`;
    body.innerHTML = `<div class="st-top">${stepper(doc)}
        <div class="st-picks">${doc.scan_scope ? `<span class="ucp-scope">${H(SPPortfolio.t(doc.scan_scope))}${doc[doc.scan_scope] ? ' · '+H(St.audiences?.[doc.scan_scope]?.[doc[doc.scan_scope]] || doc[doc.scan_scope]) : ''}</span>` : `<label class="om-inline-form om-small om-muted st-team-pick">${H(w('team'))} <select class="om-select" data-st-team ${doc.editable === false ? 'disabled' : ''}><option value="">${H(w('none'))}</option>${St.teams.map(t => `<option value="${H(t.key)}" ${doc.team === t.key ? 'selected' : ''}>${H(t.name)}</option>`).join('')}</select></label>`}
        ${consultantPick(doc)}</div></div>
      ${window.SPStudioDossier?.html() || ""}
      ${interviewHtml(doc)}<div class="st-layout ${conv ? '' : 'conv-closed'} ${result ? '' : 'is-blank'}">${result ? '' : conv}<section class="st-canvas" aria-live="polite">${St.busy ? `<p class="st-generation" role="status">${H(w('generating_'+St.busy))}</p>` : ''}${canvas}${tasks}</section>${result ? conv : ''}</div>`;
    window.SPStudioDossier?.mount(body.querySelector("[data-dossier]"),doc);
    window.SPVisualBoards?.useCase(body.querySelector('.st-canvas'),doc);
    void window.SPStudioTasks?.mount?.(body);
    const notes = body.querySelector('.st-notes');
    const caption = body.querySelector('[data-st-caption]');
    if (caption) caption.textContent = St.live?.caption || '';
    if (St.live) syncInterviewMedia();
    if (notes) notes.scrollTop = notes.scrollHeight;
  }
  function section(){
    const cur = typeof _currentPanel === 'string' ? _currentPanel : 'studio';
    if (cur === 'management') return 'mgmt';
    if (cur === 'organisation') return window.SPOrg && window.SPOrg.view && window.SPOrg.view() === 'manage' ? 'teams' : 'chart';
    return St.tab;
  }
  // One order for the sidebar and the tiles on the home page: from idea to plan, what is reusable, the organisation.
  const SECTIONS = [['', ['home', 'me']], ['nav_discover', ['usecases', 'backlog', 'roadmap', 'jobs']], ['nav_library', ['playbooks', 'prompts']], ['nav_org', ['profile', 'chart', 'teams', 'mgmt']]];
  const ICONS = {
    home: '<path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z"/>',
    me: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    usecases: '<path d="M9 18h6M10 22h4M15.1 14c.2-1 .7-1.7 1.4-2.5A5.9 5.9 0 0 0 18 8 6 6 0 0 0 6 8c0 1 .2 2.2 1.5 3.5.7.8 1.2 1.5 1.4 2.5"/>',
    backlog: '<path d="M11 6h10M11 12h10M11 18h10M3 6l1.5 1.5L7 5M3 12l1.5 1.5L7 11M3 18l1.5 1.5L7 17"/>',
    roadmap: '<path d="M3 5h8M8 12h9M13 19h8"/><path d="M3 2v20" opacity=".45"/>',
    playbooks: '<path d="M12 7v14M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z"/>',
    prompts: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2zM8 8h8M8 12h5"/>',
    profile: '<rect x="5" y="2" width="14" height="20" rx="2"/><path d="M9 7h.01M15 7h.01M9 11h.01M15 11h.01M10 22v-6h4v6"/>',
    chart: '<rect x="9" y="2" width="6" height="6" rx="1"/><rect x="2" y="16" width="6" height="6" rx="1"/><rect x="16" y="16" width="6" height="6" rx="1"/><path d="M5 16v-4h14v4M12 8v4"/>',
    teams: '<circle cx="9" cy="7" r="4"/><path d="M2 21v-2a4 4 0 0 1 4-4h6a4 4 0 0 1 4 4v2M16 3.1a4 4 0 0 1 0 7.8M22 21v-2a4 4 0 0 0-3-3.9"/>',
    mgmt: '<path d="M3 3v18h18M8 17v-5M13 17V7M18 17v-8"/>',
    // building blocks of a solution
    task: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    skill: '<path d="M12 2 2 7l10 5 10-5zM2 17l10 5 10-5M2 12l10 5 10-5"/>',
    bot: '<rect x="4" y="9" width="16" height="11" rx="2"/><path d="M12 9V5M9 14v1.500M15 14v1.500M2 14v2M22 14v2"/><circle cx="12" cy="3.500" r="1.500"/>',
    connection: '<path d="M12 22v-5M9 8V2M15 8V2M18 8v4a6 6 0 0 1-12 0V8z"/>',
    custom: '<path d="M14.700 6.300a1 1 0 0 0 0 1.400l1.600 1.600a1 1 0 0 0 1.400 0l3.800-3.800a6 6 0 0 1-7.900 7.900l-6.900 6.900a2.100 2.100 0 0 1-3-3l6.900-6.900a6 6 0 0 1 7.900-7.900z"/>',
    // actions
    mic: '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10v1a7 7 0 0 0 14 0v-1M12 18v4"/>',
    stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
    type: '<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M6 9h.01M10 9h.01M14 9h.01M18 9h.01M6 12.500h.01M18 12.500h.01M8 15.500h8"/>',
    trash: '<path d="M3 6h18M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2M19 6l-1 14a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1L5 6M10 11v6M14 11v6"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    check: '<path d="m5 12.500 4.500 4.500L19 7.500"/>',
    close: '<path d="M6 6l12 12M18 6 6 18"/>',
    up: '<path d="M12 19V5M6 11l6-6 6 6"/>',
    down: '<path d="M12 5v14M6 13l6 6 6-6"/>',
    edit: '<path d="M4 20h4L19 9a2.800 2.800 0 0 0-4-4L4 16zM13.500 6.500l4 4"/>',
    play: '<path d="M7 4.500v15l12-7.500z"/>',
    send: '<path d="M21 3 10 14M21 3l-7 18-4-7-7-4z"/>',
    spark: '<path d="m12 3 1.900 5.100L19 10l-5.100 1.900L12 17l-1.900-5.100L5 10l5.100-1.900zM19 16v4M17 18h4"/>',
    image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.500" cy="9.500" r="1.500"/><path d="m21 16-5-5L6 20"/>',
    video: '<rect x="2" y="6" width="13" height="12" rx="2"/><path d="m15 11 7-4v10l-7-4"/>',
    // figures and views
    recent_chats: '<path d="M14 3H5a2 2 0 0 0-2 2v12l4-4h7a2 2 0 0 0 2-2V5a2 2 0 0 0-2-2ZM20 8a2 2 0 0 1 1 2v11l-4-4h-7"/>',
    recent_runs: '<path d="M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v5l3 2"/>',
    repeat: '<path d="m17 2 4 4-4 4M3 11V9a3 3 0 0 1 3-3h15M7 22l-4-4 4-4M21 13v2a3 3 0 0 1-3 3H3"/>',
    timer: '<circle cx="12" cy="14" r="8"/><path d="M12 14l3-3M10 2h4"/>',
    calendar: '<rect x="3" y="4" width="18" height="17" rx="2"/><path d="M3 10h18M8 2v4M16 2v4"/>',
    shield: '<path d="M12 2.500 20 6v6c0 5-3.500 8-8 9.500C7.500 20 4 17 4 12V6z"/>',
    matrix: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
    tree: '<rect x="2" y="9" width="6" height="6" rx="1"/><rect x="16" y="3" width="6" height="6" rx="1"/><rect x="16" y="15" width="6" height="6" rx="1"/><path d="M8 12h4M16 6h-2a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
    folder: '<path d="M3 6a1 1 0 0 1 1-1h5l2 2h9a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
    // scheduled tasks
    link: '<path d="M10 13.5a4.5 4.5 0 0 0 6.8.5l2.8-2.8a4.5 4.5 0 0 0-6.4-6.4L11.7 6.3M14 10.5a4.5 4.5 0 0 0-6.8-.5l-2.8 2.8a4.5 4.5 0 0 0 6.4 6.4l1.5-1.5"/>',
    unlink: '<path d="m12.5 5.5.7-.7a4.5 4.5 0 0 1 6.4 6.4l-.7.7M11.5 18.5l-.7.7a4.5 4.5 0 0 1-6.4-6.4l.7-.7M9 15l1.5-1.5M13.5 10.5 15 9M4 4l16 16"/>',
    alert: '<path d="M12 8v5M12 16.5h.01M10.3 3.9 2.5 17.5A2 2 0 0 0 4.2 20.5h15.6a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/>',
    pause: '<path d="M9 6v12M15 6v12"/>'
  };
  ICONS.human = ICONS.me; ICONS.usecase = ICONS.usecases; ICONS.playbook = ICONS.playbooks; ICONS.prompt = ICONS.prompts; ICONS.agent = ICONS.spark; ICONS.jobs = ICONS.task;
  // Every Studio icon is decorative: the text next to it carries the meaning.
  const icon = (key, size = 18, cls = 'st-side-icon') => `<svg class="${cls}" viewBox="0 0 24 24" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[key] || ''}</svg>`;
  const ic = (key, size = 16) => icon(key, size, 'st-ic');
  const block = key => `<span class="om-badge st-block">${ic(key, 13)}${H(w('b_' + key))}</span>`;
  const sectionName = key => key === 'roadmap' ? SPPortfolio.t('roadmap') : w({ usecases: 'tab_uc', backlog: 'tab_backlog', playbooks: 'tab_pb' }[key] || 'nav_' + key);
  const canOpen = (key, me) => key === 'chart' ? !!me.can_view : key === 'teams' || key === 'mgmt' ? !!me.can_manage
    : key === 'jobs' ? !!St.jobsOpen && (!window.SynthPulseWorkspace || !!window.SynthPulseWorkspace.permitted('tasks')) : true;
  const count = k => (k === 'usecases' ? (St.list || []).length : St.counts[k]) || null;
  function launchHtml(){
    const me = St.me || {};
    return `<section class="st-launch" aria-label="${H(w('launch_h'))}">${SECTIONS.slice(1).map(([label, keys]) => `<div class="st-launch-group"><div class="st-launch-label" role="heading" aria-level="3">${H(w(label))}</div>${keys.filter(k => canOpen(k, me)).map(k => `<button type="button" class="st-launch-item" data-wp-studio="${k}">${icon(k)}<span class="st-launch-text"><strong>${H(sectionName(k))}</strong><span>${H(w('l_' + k))}</span></span>${count(k) ? `<span class="om-side-count">${H(count(k))}</span>` : ''}</button>`).join('')}</div>`).join('')}</section>`;
  }
  function renderSide(){
    const launch = root()?.querySelector('[data-st-launch]');
    if (launch) { const html = launchHtml(); if (launch.dataset.sig !== html) { launch.dataset.sig = html; launch.innerHTML = html; } }
    const panel = $id('panelStudio');
    if (!panel) return;
    let box = panel.querySelector('.om-side');
    if (!box) {
      box = document.createElement('nav'); box.className = 'om-side st-hub-nav'; box.id = 'studioHubNav'; panel.append(box);
      box.addEventListener('click', async ev => {
        const b = ev.target.closest('button');
        if (!b) return;
        const go = b.dataset.stHub;
        if ((go || b.dataset.stSideOpen || b.hasAttribute('data-st-side-new')) && typeof _isDesktopWidth === 'function' && !_isDesktopWidth() && typeof closeMobileSidebar === 'function') closeMobileSidebar();
        if (go === 'jobs' || go === 'home' || go === 'roadmap' || go === 'usecases' || go === 'backlog' || go === 'playbooks' || go === 'prompts' || go === 'profile' || go === 'me' || go === 'progress' || go === 'plan') {
          if (St.live || St.voiceStarting) await stopLive(false);
          St.tab = go; St.doc = null;
          if (go === 'progress') { St.progress = null; void loadProgress(); }
          if (window.SPLibrary && window.SPLibrary.reset) window.SPLibrary.reset();
          if (_currentPanel !== 'studio' && typeof switchPanel === 'function') await switchPanel('studio'); else { await loadList(); render(); }
          return;
        }
        if (go === 'chart' || go === 'teams') { if (window.SPOrg && window.SPOrg.show) await window.SPOrg.show(go === 'teams' ? 'manage' : 'chart'); renderSide(); return; }
        if (go === 'mgmt') { if (typeof switchPanel === 'function') await switchPanel('management'); renderSide(); return; }
        if (b.dataset.stSideOpen) { St.tab = 'usecases'; if (_currentPanel !== 'studio' && typeof switchPanel === 'function') await switchPanel('studio'); await open(b.dataset.stSideOpen); return; }
        if (b.hasAttribute('data-st-side-new')) {
          St.tab = 'usecases';
          if (_currentPanel !== 'studio' && typeof switchPanel === 'function') await switchPanel('studio');
          if (St.live || St.voiceStarting) await stopLive(false);
          St.doc = null; await loadList();
          render();
        }
      });
    }
    const sec = section();
    const me = St.me || {};
    // A partner with the role qa only reads: the screens offer no new use case that the server would refuse.
    document.documentElement.classList.toggle('sp-studio-reads-only', !!(me.partner && me.partner.role === 'qa' && me.scope === 'none'));
    const item = (key, label, count, flag) => `<button type="button" data-st-hub="${key}" aria-current="${sec === key && !(key === 'usecases' && St.doc && rows.some(r => r.id === St.doc.id))}">${icon(key)}<span class="st-side-text">${H(label)}</span>${flag ? `<span class="om-side-flag" role="img" aria-label="${H(w('nav_todo'))}" title="${H(w('nav_todo'))}"></span>` : ''}${count != null ? `<span class="om-side-count">${H(count)}</span>` : ''}</button>`;
    const rows = (St.list || []).slice(0, 5);
    box.setAttribute('aria-label', w('studio'));
    box.innerHTML = `<button type="button" class="st-side-new" data-st-side-new><span aria-hidden="true">＋</span> ${H(w('new_uc'))}</button>
      ${SECTIONS.map(([label, keys]) => { const list = keys.filter(k => canOpen(k, me)); return list.length ? `${label ? `<div class="om-side-label">${H(w(label))}</div>` : '<div class="st-side-gap"></div>'}${list.map(k => item(k, sectionName(k), count(k), (k === 'me' && St.personEmpty) || (k === 'profile' && St.profileEmpty && me.can_manage))).join('')}` : ''; }).join('')}
      ${window.SPPlan ? item('plan', w('nav_plan')) : ''}${me.can_manage || me.partner ? item('progress', w('nav_progress')) : ''}
      ${window.SPPartners ? window.SPPartners.teamHtml(true) : ''}
      ${rows.length ? `<div class="om-side-label">${H(w('nav_recent'))}</div>` + rows.map(r => `<button type="button" class="st-side-recent" data-st-side-open="${H(r.id)}" aria-current="${!!(St.doc && St.doc.id === r.id && sec === 'usecases')}"><span class="st-side-recent-title ${r.title ? '' : 'st-side-untitled'}">${H(r.title || w('untitled'))}</span><span class="om-side-count">${H(w('p_' + (r.phase || 'discover')))}</span></button>`).join('') : ''}
      <button type="button" class="st-side-help" data-help-guide="${sec === 'mgmt' ? 'management' : (sec === 'chart' || sec === 'teams') ? 'organisation' : 'studio'}">${H(w('nav_help'))}</button>`;
  }
  function render(){ if (St.doc) renderDoc(); else renderList(); renderSide(); }

  // ── Building ───────────────────────────────────────────────────────────────
  async function runBuild(){
    const doc = St.doc;
    const order = { bot: 0, skill: 1, task: 2, human: 3, connection: 4 };
    const comps = ((doc.playbook || {}).components || []).filter(c => c.include && !advisory(c)).sort((a, b) => (order[a.type] ?? 9) - (order[b.type] ?? 9));
    St.building = true; render();
    const log = [];
    const botSlugs = {};
    const slug = s => String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
    let catalog = null, connections = null;
    const teamName = (St.teams.find(t => t.key === doc.team) || {}).name || '';
    for (const c of comps) {
      const row = { key: c.key, type: c.type, status: 'ok', ref: c.name, at: Date.now() / 1000 };
      try {
        if (c.type === 'bot') {
          // A short suffix keeps the profile id unique: a deleted profile leaves a
          // tombstone that blocks reusing the same id.
          const name = ('studio-' + slug(c.name)).slice(0, 54) + '-' + Math.random().toString(36).slice(2, 6);
          await post('/api/bots/builder', { name, title: c.name, description: c.description || '', skills: [], mcp_servers: [], cli_tools: [], allowed_users: [], allowed_groups: [], default_model: '', model_provider: '',
            system_prompt: `${c.instructions || c.description || c.name}\n\nJe bent gemaakt in Studio voor de use case "${doc.title}". Je verstuurt nooit zelf iets naar anderen; je maakt concepten en vraagt eerst.` });
          botSlugs[slug(c.name)] = name;
          if (doc.team) {
            // The builder may finish creating the profile home a moment later.
            let placed = false;
            for (let attempt = 0; attempt < 8 && !placed; attempt++) {
              try {
                const list = await call('/api/profiles?fast=1');
                const prof = ((list && list.profiles) || []).find(p => p.name === name) || {};
                await post('/api/profile/appearance', { name, revision: prof.bot_revision || 0, bot: { serves: [doc.team], kind: 'bot' } });
                placed = true;
              } catch (_e) { await new Promise(r => setTimeout(r, 1000)); }
            }
            if (!placed) row.error = 'Team niet gezet; kies het in de bot-editor';
          }
          row.ref = 'bot ' + name;
        } else if (c.type === 'task') {
          const value = c.before_minutes > 0
            ? { before_minutes: c.before_minutes, review_minutes: Math.min(c.review_minutes || 0, c.before_minutes), per: c.per || 'run', task: c.name, source: 'playbook', confidence: 'estimated' }
            : { unknown: true, unknown_reason: 'Nog in te vullen na de testrun', task: c.name, source: 'playbook' };
          if (doc.team) value.team = doc.team;
          value.use_case = doc.id;      // measured savings add up per use case
          const prompt = `${c.prompt}\n\nCATEGORY: ${teamName || 'Studio'}`;
          // Once: api() repeats a POST after a network error, and that would make a second task.
          const once = (path, body) => call(path, { method: 'POST', retries: 0, body: JSON.stringify(body) });
          const res = await once('/api/crons/create', { name: c.name, prompt, schedule: c.schedule, deliver: 'local', enabled: false, value, category: teamName || 'Studio' })
            .catch(e => { throw e?.status ? e : Error(w('task_unsure')); });
          row.ref = (res.job && res.job.name) || c.name;
          if (res.job) {
            // A new task is stored with the active bot; the other bot is only named on it.
            const store = window.SPStudioTasks?.activeStore?.() || (typeof _cronActiveBotName === 'function' && _cronActiveBotName()) || 'default';
            const bot = c.bot && botSlugs[slug(c.bot)], notes = [];
            Object.assign(row, { job_id: res.job.id, store });
            if (window.SPStudioTasks && !await window.SPStudioTasks.linkCreated(res.job, store, 'usecase', doc.id)) notes.push(w('task_not_linked'));
            if (bot) {
              try { await once('/api/crons/assign', { job_id: res.job.id, owner_profile: store, bot }); row.ref += ' → ' + bot; }
              catch (_e) { notes.push(w('task_no_bot', { bot: c.bot })); }
            }
            if (notes.length) row.error = notes.join(' ');
          }
        } else if (c.type === 'skill') {
          const slug = String(c.name || c.key).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 48) || c.key;
          const content = `---\nname: ${slug}\ndescription: ${String(c.description || c.name).replace(/\n/g, ' ')}\nmetadata:\n  studio_use_case: ${doc.id}\n  studio_component: ${c.key}\n---\n\n${c.content || ''}\n`;
          const res = await post('/api/skills/save', { name: slug, category: 'studio', content });
          row.ref = 'skill ' + (res.name || slug);
        } else if (c.type === 'human') {
          await post('/api/kanban/tasks', { title: c.name, body: `${c.what || ''}\n\nWie: ${c.who || ''}\nUit Studio: ${doc.title}`, created_by: 'studio', idempotency_key: doc.id + ':' + c.key });
        } else {
          if (catalog === null) { try { catalog = (await call('/api/integrations/catalog')).providers || []; } catch (_e) { catalog = []; } }
          if (connections === null) { try { connections = (await call('/api/integrations/connections')).connections || []; } catch (_e) { connections = []; } }
          const want = slug(c.provider || c.name);
          const match = catalog.find(p => [p.key, p.unique_key, p.display_name].some(v => slug(v) === want));
          const connected = match && connections.some(x => [match.key, match.unique_key].includes(x.provider_config_key));
          if (connected) { row.ref = (match.display_name || c.name) + ': ' + w('conn_ok'); }
          else if (match) { await post('/api/integrations/request', { provider_config_key: match.unique_key || match.key }); row.ref = (match.display_name || c.name) + ': ' + w('conn_req'); }
          else { row.status = 'skipped'; row.error = w('conn_none'); }
        }
      } catch (e) { row.status = 'failed'; row.error = errMsg(e).slice(0, 280); }
      log.push(row);
      St.doc.build_log = log.slice(); render();
    }
    St.building = false;
    await save({ build_log: log, phase: 'build' }, true);
    render();
  }

  // ── Events ─────────────────────────────────────────────────────────────────
  function collectComponents(){
    const comps = JSON.parse(JSON.stringify((St.doc.playbook || {}).components || []));
    root().querySelectorAll('[data-st-f]').forEach(el => {
      const c = comps[Number(el.dataset.i)];
      if (!c) return;
      const k = el.dataset.stF;
      c[k] = el.type === 'number' ? Number(el.value || 0) : el.value;
    });
    root().querySelectorAll('[data-st-include]').forEach(el => { const c = comps[Number(el.dataset.stInclude)]; if (c) c.include = el.checked; });
    return comps;
  }
  // Each interview uses a dedicated chat. The sideband saves confirmed findings to its case.
  function syncInterviewMedia(){
    const live = St.live, voice = window.synPulseVoice, panel = root();
    if (!live || !voice || !panel) return;
    const mic = panel.querySelector('[data-st-voice-mic]');
    if (mic) {
      mic.disabled = voice.state === 'connecting' || voice.state === 'off';
      mic.textContent = w(voice.muted ? 'unmute_mic' : 'mute_mic');
    }
    if (!live.video) return;
    const ready = voice.liveReady && voice.video?.currentDirection === 'sendonly';
    for (const button of panel.querySelectorAll('[data-st-share]')) {
      const kind = button.dataset.stShare;
      const selected = voice.visual?.kind === kind;
      button.hidden = !ready || (kind === 'screen' && !navigator.mediaDevices?.getDisplayMedia);
      button.setAttribute('aria-pressed',String(selected));
      button.textContent = t('voice_workspace_' + (selected ? 'stop_' : '') + kind);
    }
    const host = panel.querySelector('[data-st-preview]');
    if (host && live.preview.parentNode !== host) host.append(live.preview);
    const status = panel.querySelector('[data-st-share-status]');
    if (status) {
      const message = !voice.liveReady ? w('connecting') : !ready ? w('audio_only')
        : voice.visual?.stream ? t('voice_workspace_visual_hint') : w('share_hint');
      if (status.textContent !== message) status.textContent = message;
    }
  }

  let interviewEpoch = 0;
  async function toggleLive(){
    const voice = window.synPulseVoice, id = St.doc?.id;
    if (window.SPLive?.active) { window.SPLive.focus(); return; }
    if (!voice || !id || St.voiceStarting) return;
    if (St.live) { await stopLive(); return; }
    const epoch = ++interviewEpoch;
    const current = () => epoch === interviewEpoch && St.doc?.id === id && _currentPanel === 'studio';
    St.voiceStarting = true; St.voiceError = false; render();
    const previous = S.session?.session_id;
    try {
      if (voice.state !== 'off' || !window.isSecureContext || !navigator.mediaDevices?.getUserMedia) throw Error();
      const cap = await call('/api/voice/realtime/capability');
      if (!current()) return;
      if (!cap.available || (!cap.studio_live && cap.classic === false)) throw Error();
      let sid = St.doc.voice_session;
      if (!sid) {
        const data = await post('/api/session/new', {});
        sid = data.session?.session_id;
        if (!current()) return;
        if (!sid) throw Error();
        const linked = await post('/api/studio/usecase', {id, voice_session:sid});
        if (!current()) return;
        if (linked.voice_session !== sid) throw Error();
        St.doc = linked;
        try { await post('/api/session/rename',{session_id:sid,title:'Studio · '+(linked.title || w('quickscan'))}); } catch (_) {}
      }
      if (!current()) return;
      if (previous !== sid) await loadSession(sid);
      if (!current()) return;
      if (S.session?.session_id !== sid) throw Error();
      const original = {status:voice.d.status, tasks:voice.d.tasks, transcript:voice.d.transcript,
        preview:voice.d.preview, clearPreview:voice.d.clearPreview};
      const live = {sid, previous, original, seen:St.doc.updated_at, tasks:[], caption:''};
      live.video = !!cap.studio_live;
      if (live.video) {
        const preview = live.preview = document.createElement('video');
        preview.muted = true; preview.playsInline = true; preview.autoplay = true; preview.hidden = true;
        voice.d.preview = stream => {
          preview.srcObject = stream; preview.hidden = false;
          syncInterviewMedia();
          return preview.play().catch(error => {
            if (error.name !== 'AbortError' || preview.srcObject !== stream) throw error;
          });
        };
        voice.d.clearPreview = () => { preview.pause(); preview.srcObject = null; preview.hidden = true; };
      }
      St.live = live;
      voice.d.status = (state,muted) => {
        original.status(state,muted);
        if (St.live !== live) return;
        syncInterviewMedia();
        if (state === 'off') queueMicrotask(() => {
          if (St.live === live && voice.state === 'off') { St.voiceError = true; void stopLive(); }
        });
      };
      voice.d.transcript = entries => {
        original.transcript?.(entries);
        if (St.live !== live) return;
        live.caption = (entries || []).slice(-2).map(e => e.text).join('\n');
        const el = root()?.querySelector('[data-st-caption]');
        if (el) el.textContent = live.caption;
      };
      voice.d.tasks = (tasks,controller) => {
        original.tasks?.(tasks,controller);
        const next = (tasks || []).slice(-6);
        if (St.live === live && JSON.stringify(live.tasks) !== JSON.stringify(next)) { live.tasks = next; render(); }
      };
      let polling = false;
      live.poll = setInterval(async () => {
        if (!current() || St.live !== live) { clearInterval(live.poll); return; }
        if (polling) return;
        polling = true;
        try {
          const fresh = await call('/api/studio/usecase?id='+encodeURIComponent(id));
          if (!current() || St.live !== live || fresh.updated_at <= live.seen) return;
          live.seen = fresh.updated_at; St.doc = fresh; St.oppView = fresh.ui_view || 'tree';
          render(); root()?.querySelector('.st-canvas')?.classList.add('st-flash');
        } catch (_) {} finally { polling = false; }
      },2500);
      render();
      await voice.start(sid,{interview:true,live:live.video,studioId:id});
      if (current() && voice.state === 'off') throw Error();
    } catch (_) {
      if (current()) { St.voiceError = true; if (St.live) await stopLive(); }
    } finally {
      if (epoch === interviewEpoch) { St.voiceStarting = false; render(); }
    }
  }
  async function stopLive(restore = true){
    ++interviewEpoch;
    St.voiceStarting = false;
    const voice = window.synPulseVoice, live = St.live;
    St.live = null;
    if (!live) return;
    clearInterval(live.poll);
    if (live.video) voice.d.clearPreview();
    Object.assign(voice.d,live.original);
    if (voice.sid === live.sid) voice.stop();
    if (restore && live.previous && live.previous !== live.sid && S.session?.session_id === live.sid) {
      try { await loadSession(live.previous); } catch (_) {}
    }
    if (_currentPanel === 'studio') render();
  }

  function dictate(){
    const R = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!R) return;
    if (St.listening && St.rec) { St.rec.stop(); return; }
    const rec = new R();
    rec.lang = lang() === 'en' ? 'en-GB' : 'nl-NL'; rec.interimResults = true; rec.continuous = true;
    const base = (root().querySelector('[data-st-send] textarea') || {}).value || '';
    rec.onresult = ev => { let text = ''; for (const r of ev.results) text += r[0].transcript; St.draft = (base ? base + ' ' : '') + text; const ta = root().querySelector('[data-st-send] textarea'); if (ta) ta.value = St.draft; };
    rec.onend = () => { St.listening = false; St.rec = null; render(); };
    rec.onerror = () => { St.listening = false; St.rec = null; render(); };
    St.rec = rec; St.listening = true; rec.start(); render();
  }
  // Starting twice should not leave a trail of empty quickscans: reopen the untouched one for the same audience.
  async function untouched(scan){
    const me = String(window.__GOV_ME__?.email || '').toLowerCase();
    const row = me && (St.list || []).find(r => String(r.owner || '').toLowerCase() === me && !r.title && !r.voice_session && !r.components
      && (r.phase || 'discover') === 'discover' && r.scan_scope === scan.scan_scope && (r.team || '') === (scan.team || '') && (r.department || '') === (scan.department || ''));
    if (!row) return null;
    try {
      const doc = await call('/api/studio/usecase?id=' + encodeURIComponent(row.id));
      return doc.editable && !doc.title && !(doc.notes || []).length && !(doc.opportunities || []).length && !(doc.goals || []).length ? doc : null;
    } catch (_e) { return null; }
  }
  function bind(){
    const r = root();
    if (!r || r.dataset.stBound) return;
    r.dataset.stBound = '1';
    r.addEventListener('input', ev => {
      if (ev.target.dataset.stF === 'schedule') { const hint = ev.target.parentElement.querySelector('[data-st-cron]'); if (hint) hint.textContent = cronText(ev.target.value); }
      if (ev.target.matches('[data-st-send] textarea')) St.draft = ev.target.value; });
    r.addEventListener('change', async ev => {
      const el = ev.target;
      if (el.hasAttribute('data-st-audience')) { St.newAudience = el.value; SPPortfolio.updateHint(el); }
      if (el.hasAttribute('data-st-team')) await save({ team: el.value });
      if (el.hasAttribute('data-st-title')) await save({ title: el.value });
      if (el.hasAttribute('data-st-consultant')) { await save({ consultant: el.value }); await loadList(); render(); }
    });
    r.addEventListener('submit', async ev => {
      if (!ev.target.hasAttribute('data-st-send')) return;
      ev.preventDefault();
      const text = String(new FormData(ev.target).get('input') || '').trim();
      const phase = St.doc.phase || 'discover';
      if (!text && phase !== 'playbook') { toast(w('need_input')); return; }
      await step(phase === 'design' ? 'design' : phase === 'playbook' ? 'playbook' : 'discover', text);
    });
    r.addEventListener('click', async ev => {
      const b = ev.target.closest('button');
      if (!b) return;
      if (b.dataset.stHubGo) { if (St.live || St.voiceStarting) await stopLive(false); St.tab = b.dataset.stHubGo; St.doc = null; render(); return; }
      if (b.hasAttribute('data-st-conv-toggle')) { St.convOpen = !St.convOpen; try { localStorage.setItem('sp-studio-conv', St.convOpen ? '1' : '0'); } catch (_e) {} render(); return; }
      if (b.dataset.stTab) { if (St.live || St.voiceStarting) await stopLive(false); St.tab = b.dataset.stTab; St.doc = null; if (St.tab === 'usecases') await loadList(); render(); return; }
      if (b.dataset.stOppview) { St.oppView = b.dataset.stOppview; render(); if (St.doc?.editable !== false) await save({ ui_view: St.oppView }, true); return; }
      if (b.dataset.stBacklog || b.hasAttribute('data-st-backlog-all')) {
        const sols = allSolutions(St.doc).filter(s => b.dataset.stBacklog ? s.id === b.dataset.stBacklog : !St.backlogged.has(St.doc.id + ':' + s.id));
        for (const s of sols) {
          try { await post('/api/studio/backlog', { title: s.title, pain: s.opp.title, why: s.how, goal: s.opp.goal, impact: s.impact, effort: s.effort, building_block: s.building_block, team: St.doc.team || '', source_use_case: St.doc.id }); St.backlogged.add(St.doc.id + ':' + s.id); }
          catch (e) { toast(errMsg(e)); }
        }
        toast(w('in_backlog')); render(); return;
      }
      if (b.hasAttribute('data-st-make-pb')) {
        b.disabled = true;
        try { const pb = await post('/api/studio/playbook/draft', { use_case: St.doc.id }); St.doc = null; if (window.SPLibrary) await window.SPLibrary.openPlaybook(pb.id); }
        catch (e) { toast(errMsg(e)); }
        return;
      }
      if (b.hasAttribute('data-st-new')) {
        if (St.live || St.voiceStarting) await stopLive(false);
        St.voiceError = false; St.oppView = 'tree'; St.draft = '';
        if (St.tab === 'home' || St.tab === 'progress') { St.backTab = St.tab; St.tab = 'usecases'; await loadList(); render(); return; }
        try { const scan = SPPortfolio.scanPayload(r.querySelector('[data-st-audience]')?.value || St.newAudience); const blank = await untouched(scan); if (blank) toast(w('resumed')); St.doc = blank || await post('/api/studio/usecase', scan); St.tab = 'usecases'; St.presetTeam = ''; St.newAudience = 'individual'; } catch (e) { toast(errMsg(e)); }
        render(); return;
      }
      if (b.dataset.stOpen) { await open(b.dataset.stOpen); return; }
      if (b.hasAttribute('data-st-back')) { if (St.live || St.voiceStarting) await stopLive(); St.doc = null; if (St.backTab) { St.tab = St.backTab; St.backTab = ''; } if (window.SPWorkplace) window.SPWorkplace.invalidate(); await loadList(); render(); return; }
      if (b.hasAttribute('data-st-delete')) { if (confirm(w('confirm_delete'))) { if (St.live || St.voiceStarting) await stopLive(); try { await post('/api/studio/delete', { id: St.doc.id }); } catch (e) { toast(errMsg(e)); return; } St.doc = null; await loadList(); render(); } return; }
      if (b.dataset.stPhase) { if (St.doc.editable === false) St.doc.phase = b.dataset.stPhase; else await save({phase:b.dataset.stPhase},true); render(); return; }
      if (b.dataset.stGoto) {
        if (b.dataset.stGoto === 'build' && St.doc.phase === 'playbook') await save({ components: collectComponents() }, true);
        await save({ phase: b.dataset.stGoto }, true); render(); return;
      }
      if (b.dataset.stTopic) { const ta = r.querySelector('[data-st-send] textarea'); if (ta) { ta.value = (ta.value ? ta.value + '\n' : '') + b.dataset.stTopic + ': '; ta.focus(); St.draft = ta.value; } return; }
      if (b.dataset.stPrepare) { await prepare(St.doc.id,b.dataset.stPrepare); return; }
      if (b.dataset.stSelect) { await save({ selected: b.dataset.stSelect }, true); render(); return; }
      if (b.hasAttribute('data-st-make-playbook')) { await step('playbook', St.draft); return; }
      if (b.hasAttribute('data-st-save-playbook')) { await save({ components: collectComponents() }); render(); return; }
      if (b.hasAttribute('data-st-build')) { if (!St.building) await runBuild(); return; }
      if (b.hasAttribute('data-st-answer')) { St.convOpen = true; render(); r.querySelector('[data-st-send] textarea')?.focus(); return; }
      if (b.dataset.stShare && St.live?.video) {
        const voice = window.synPulseVoice;
        if (voice.sid === St.live.sid) await voice.share(b.dataset.stShare);
        return;
      }
      if (b.hasAttribute('data-st-voice-mic')) { const v=window.synPulseVoice; v.mic(v.muted); b.textContent=w(v.muted ? 'unmute_mic' : 'mute_mic'); return; }
      if (b.hasAttribute('data-st-mic')) { dictate(); return; }
      if (b.hasAttribute('data-st-live')) { await toggleLive(); return; }
      if (b.dataset.stOpenSession) { if (typeof switchPanel === 'function') await switchPanel('chat'); if (typeof loadSession === 'function') await loadSession(b.dataset.stOpenSession); return; }
      if (b.hasAttribute('data-st-chat')) {
        const summary = (St.doc.notes || []).filter(n => n.role === 'user').map(n => n.text).join(' ').slice(0, 600);
        if (typeof switchPanel === 'function') await switchPanel('chat');
        if (typeof newSession === 'function') await newSession(false);
        const box = $id('msg'); if (box) { box.value = w('chat_prompt', { t: St.doc.title || '', s: summary }); box.focus(); if (typeof autoResize === 'function') autoResize(); }
        return;
      }
      if (b.dataset.stNav) { if (typeof switchPanel === 'function') await switchPanel(b.dataset.stNav); return; }
    });
    r.addEventListener('change', ev => { if (ev.target.hasAttribute('data-st-include')) ev.target.closest('.st-comp').classList.toggle('off', !ev.target.checked); });
  }

  document.addEventListener('sp-lens-change', ev => {
    if (ev.detail && ev.detail.surface === 'usecases' && !St.doc && St.tab === 'usecases' && typeof _currentPanel === 'string' && _currentPanel === 'studio') renderList();
  });

  window.SPStudio = {
    launchHtml,
    icon: ic,
    prepare,
    openUseCase: async (id) => { St.backTab = ['home','roadmap','jobs'].includes(St.tab) && _currentPanel === 'studio' ? St.tab : ''; St.tab = 'usecases'; if (typeof switchPanel === 'function') await switchPanel('studio'); await open(id); },
    leave: () => { if (St.live || St.voiceStarting) void stopLive(false); },
    setTab: (tab) => { if (St.live || St.voiceStarting) void stopLive(false); St.tab = tab; St.doc = null; if (tab === 'progress') { St.progress = null; void loadProgress(); } render(); },
    load: async () => {
      bind(); loadScope();
      const home = St.tab === 'home' && !St.doc && window.SPWorkplace;
      if (home) renderList();
      await Promise.all([loadList(), loadCounts()]);
      if (_currentPanel !== 'studio') return;
      if (home && St.tab === 'home' && !St.doc) {
        window.SPWorkplace.updateSetup(setupHtml()); renderSide();
      } else render();
    },
    renderSide: async () => { if (St.list === null) await Promise.all([loadList(), loadCounts()]); renderSide(); },
    refreshCounts: async () => { await loadCounts(); renderSide(); },
    newForTeam: async (team) => { if (St.live || St.voiceStarting) await stopLive(false); St.voiceError = false; St.oppView = 'tree'; St.draft = ''; St.presetTeam = team || ''; St.doc = null; St.tab = 'usecases'; St.backTab = ''; if (typeof switchPanel === 'function') await switchPanel('studio'); bind(); try { St.doc = await post('/api/studio/usecase', St.presetTeam ? {scan_scope:'team',team:St.presetTeam} : {scan_scope:'individual'}); St.presetTeam = ''; St.newAudience = 'individual'; } catch (e) { toast(errMsg(e)); } render(); }
  };
})();
