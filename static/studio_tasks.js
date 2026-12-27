/* Studio and the scheduled tasks (26 Dec 2026).

   Shows which tasks carry out a playbook or use case and what they gave back,
   plans a playbook as a new task, and proposes which existing task belongs
   where. One module for four screens: the playbook page, the measure step of a
   use case, the Studio section "Geplande taken" and the task screen.

   A new task is always prepared switched off, and a task is linked, unlinked or
   switched on only by a click. What is not known is said, never shown as zero.
   Data: /api/studio/tasks (api/studio_tasks.py). Someone without access to
   tasks sees none of this. */
(function(){
  'use strict';
  const NL = {
    title_pb: 'Taken bij dit playbook', title_uc: 'Wat dit oplevert', title_linked: 'Taken bij deze use case', loading: 'Taken laden…', close: 'Sluiten', cancel: 'Annuleren',
    open: 'Openen', turn_on: 'Zet aan', unlink: 'Loskoppelen', undo: 'Ongedaan maken', plan: 'Plan dit in', link_existing: 'Bestaande taak koppelen', link_more: 'Taak koppelen',
    empty_pb: 'Er hoort nog geen taak bij dit playbook. Plan het in, dan gebeurt het vanzelf op vaste momenten.',
    empty_uc: 'Er is nog geen taak gekoppeld. Koppel een taak, dan zie je hier hoe vaak hij werkt en hoeveel tijd dat bespaart.',
    empty_read: 'Er is nog geen taak gekoppeld.',
    hidden_one: 'Er hoort nog 1 taak bij die jij niet mag zien.', hidden_many: 'Er horen nog {n} taken bij die jij niet mag zien.',
    missing: 'Niet gevonden: {ref}.', missing_drop: 'Weghalen',
    unlinked: '{name} is losgekoppeld.', turned_on: 'De taak staat aan.', turned_on_next: 'De taak staat aan. Volgende keer: {when}.', bot_now: '{bot} is nu de actieve bot.', no_switch: 'De taak staat nog uit. Hij hoort bij {bot} en overschakelen naar die bot is niet gelukt.',
    s_failing: 'Mislukt steeds', s_error: 'Laatste keer mislukt', s_delivery: 'Niet bezorgd', s_paused: 'Gepauzeerd', s_ready: 'Klaar, staat nog uit', s_done: 'Afgerond', s_unknown: 'Resultaat onbekend', s_new: '', s_ok: '',
    never: 'Nog niet gedraaid', last: 'Laatste keer {when}', last_ok: 'Laatste keer {when}, gelukt', last_bad: 'Laatste keer {when}, mislukt', last_streak: 'Laatste keer {when} · {n} keer achter elkaar mislukt', last_delivery: 'Laatste keer {when}, klaar maar niet bezorgd',
    next: 'Volgende keer {when}', next_now: 'Is nu aan de beurt', no_schedule: 'Geen vast moment', own_schedule: 'Eigen schema {cron}',
    period: 'Laatste {days} dagen: {what}.', not_run: 'nog niet gedraaid', none_run: 'nog geen taak gedraaid', worked_one: '1 keer gewerkt', worked_many: '{n} keer gewerkt', ran_one: '1 keer gedraaid', ran_many: '{n} keer gedraaid',
    only_quiet_one: '1 keer gekeken, er was niets te doen', only_quiet_many: '{n} keer gekeken, er was niets te doen', only_failed_one: '1 keer mislukt', only_failed_many: '{n} keer mislukt',
    saved_ok: '{time} bespaard', saved_guess: 'ongeveer {time} bespaard (schatting)', saved_mix: 'ongeveer {time} bespaard (deels een schatting)', saved_unknown: 'tijdwinst nog niet bekend', saved_nothing: 'geen tijd bespaard',
    note_quiet_one: '1 keer was er niets te doen.', note_quiet_many: '{n} keer was er niets te doen.', note_failed_one: '1 keer mislukt.', note_failed_many: '{n} keer mislukt.',
    note_unchecked_one: 'Van 1 keer weten we niet of er werk was. Die telt niet mee.', note_unchecked_many: 'Van {n} keer weten we niet of er werk was. Die tellen niet mee.',
    note_no_value_one: 'Van 1 taak is de tijdwinst niet bekend.', note_no_value_many: 'Van {n} taken is de tijdwinst niet bekend.',
    note_high_one: 'Bij 1 taak lijkt de tijdwaarde te hoog. Die telt niet mee.', note_high_many: 'Bij {n} taken lijkt de tijdwaarde te hoog. Die tellen niet mee.',
    minute: 'minuut', minutes: 'minuten', hour: 'uur', hours: 'uur',
    tile_runs: 'Keer gewerkt', tile_saved: 'Tijd bespaard', tile_failed: 'Mislukt', tag_days: 'laatste {days} dagen', tag_quiet_one: '1 keer niets te doen', tag_quiet_many: '{n} keer niets te doen', tag_guess: 'schatting', tag_mix: 'deels een schatting', tag_sure: 'bevestigd', tag_unknown: 'nog niet bekend',
    guess: 'Geschat: {time} winst per {per}. Klopt dat?', per_run: 'keer', per_day: 'dag', per_week: 'week', yes: 'Klopt', less: 'Minder', more: 'Meer', guess_saved: 'Bedankt, de tijdwinst is aangepast.',
    badge_one: 'Taak mislukt', badge_many: '{n} taken mislukken', count_one: '1 geplande taak', count_many: '{n} geplande taken',
    belongs: 'Hoort bij', belongs_none: 'Nog geen playbook', link_to: 'Koppel aan playbook', k_playbook: 'Playbook', k_usecase: 'Use case',
    pick_task: 'Welke taak hoort hierbij?', pick_task_hint: 'Koppelen verandert niets aan de taak zelf.', pick_task_q: 'Zoek op naam of bot', pick_target: 'Waar hoort deze taak bij?', pick_target_q: 'Zoek een playbook of use case',
    pick_none: 'Niets gevonden.', pick_no_tasks: 'Er is geen taak die je hier kunt koppelen.', pick_no_targets: 'Er is geen playbook of use case die je kunt koppelen.', pick_more: 'Nog {n}. Zoek om ze te vinden.', also: 'hoort ook bij {title}',
    linked: '{task} hoort nu bij {title}.', wait: 'Even wachten…', failed: 'Dat lukte niet. Probeer het later opnieuw.', no_answer: 'Er kwam geen antwoord. Probeer het opnieuw.',
    denied: 'Je mag dit niet doen. Vraag je beheerder om toegang.', unlink_denied: 'Alleen wie dit playbook mag bewerken, kan deze taak loskoppelen.', repair_denied: 'Je kunt deze taak niet in een chat herstellen. Dat kan alleen de eigenaar van de taak die de bot mag gebruiken.', workout_denied: 'Alleen de eigenaar van de taak kan hem uitwerken in Studio.',
    gone: 'Dit bestaat niet meer, of je mag het niet zien.', task_gone: 'Deze taak bestaat niet meer, of je mag hem niet zien.',
    plan_intro: 'De taak wordt klaargezet en staat nog uit. Je zet hem daarna zelf aan.', f_name: 'Naam', f_bot: 'Bot', f_often: 'Hoe vaak', f_time: 'Tijd', f_weekday: 'Dag', f_day: 'Dag van de maand', f_cron: 'Eigen schema', f_cron_hint: 'Vijf velden: minuut, uur, dag, maand, weekdag. Bijvoorbeeld 0 8 * * 1-5.', f_prompt: 'Opdracht',
    f_bot_hint: 'Verantwoordelijk voor deze taak. De taak komt bij deze bot te staan, op de Bots-pagina en in het takenfilter. Hij draait vanuit {active}.',
    f_prompt_hint: 'Gemaakt uit de stappen van het playbook. Pas aan wat niet klopt.',
    o_weekdays: 'Elke werkdag', o_daily: 'Elke dag', o_weekly: 'Elke week', o_monthly: 'Elke maand', o_own: 'Eigen schema',
    prepare: 'Zet klaar', preparing: 'De taak wordt klaargezet…', need_time: 'Vul een tijd in.', need_cron: 'Vul een schema in.', bad_cron: 'Dit schema klopt niet. Gebruik vijf velden, bijvoorbeeld 0 8 * * 1-5.',
    not_made: 'De taak is niet klaargezet. {why}', not_sure: 'Er kwam geen antwoord, dus we weten niet zeker of de taak is klaargezet. Probeer het opnieuw: we kijken eerst of hij er al staat.',
    value_unknown: 'Het playbook heeft nog geen tijdwaarde',
    made_h: 'De taak staat klaar', on_h: 'De taak staat aan', made: '{name} is klaargezet en staat nog uit.', made_when: '{when}, met {bot}.', made_check: 'Lees de opdracht nog eens na. Klopt alles? Zet de taak dan aan.', made_first: 'De taak stond er al, zoals je hem de eerste keer had ingevuld. Wat je daarna hebt veranderd, staat er niet in. Open de taak om dat aan te passen.', made_link: 'Gekoppeld aan dit playbook.',
    left_bot: '{bot} kiezen is niet gelukt. De taak staat nu bij {active}. {why}', left_link: 'Koppelen aan dit playbook is niet gelukt. {why}', left_retry: 'Probeer dit opnieuw', done: 'Klaar',
    i_run: 'Voer het playbook "{title}" uit.', i_steps: 'Stappen:', i_step: 'Stap {n}', i_person: 'Dit doet {who}. Bereid het voor en laat het klaarstaan voor deze persoon. Doe het niet zelf.', i_rest: 'De rest van deze stap doet {who}, niet jij. Laat het voor deze persoon klaarstaan.', i_who: 'een medewerker', i_what: 'Wat er moet gebeuren: {text}', i_ask: 'Opdracht bij deze stap: {text}', i_skills: 'Gebruik hierbij deze skills: {names}.',
    i_end: 'Meld aan het eind kort wat je hebt gedaan, wat er klaarstaat en voor wie. Is er niets te doen, zeg dat dan ook.',
    page_intro: 'Zie welke taken bij een playbook of use case horen, wat ze opleveren en waar het misgaat.', p_linked: 'Gekoppeld', p_unlinked: 'Niet gekoppeld', p_failing: 'Mislukt steeds', p_saved: 'Bespaard door gekoppelde taken', p_error: 'De taken laden niet. Probeer het opnieuw.', p_retry: 'Opnieuw proberen', p_denied: 'Je hebt geen toegang tot geplande taken. Vraag je beheerder om toegang.',
    p_none_h: 'Nog geen geplande taken', p_none: 'Open een playbook en kies Plan dit in. De taak verschijnt daarna hier.', p_none_read: 'Er zijn geen geplande taken die jij mag zien.', p_books: 'Naar playbooks',
    sug_h: 'Hoort deze taak bij dit playbook?', sug_p: 'Jij beslist. Koppelen verandert niets aan de taak zelf.', sug_link: 'Koppelen', sug_no: 'Nee', sug_choose: 'Kies een playbook', sug_words: 'Zelfde woorden: {words}', sug_bot: 'zelfde bot', sug_ai: 'gekozen door AI', sug_said_no: '{task} hoort niet bij {title}.', sug_none_h: 'Voorstellen om te koppelen', sug_none: 'Er zijn nu geen voorstellen.', show_all: 'Toon alle {n}', show_less: 'Toon minder',
    ai_find: 'Zoek verder met AI', ai_again: 'Zoek opnieuw met AI', ai_running: 'AI vergelijkt je taken met de playbooks. Je kunt gewoon doorwerken.', ai_failed: 'Zoeken met AI is niet gelukt.', ai_done: 'AI heeft je taken bekeken.', ai_same: 'Er is niets nieuws om te vergelijken.',
    fail_h: 'Taken die steeds mislukken', linked_h: 'Gekoppelde taken', repair: 'Herstellen', workout: 'Uitwerken in Studio', link_short: 'Koppel', rest_h: 'Niet gekoppeld', rest_q: 'Zoek een taak', rest_more: 'Nog {n}. Zoek om ze te vinden.'
  };
  const EN = {
    title_pb: 'Tasks for this playbook', title_uc: 'What this gives back', title_linked: 'Tasks for this use case', loading: 'Loading tasks…', close: 'Close', cancel: 'Cancel',
    open: 'Open', turn_on: 'Switch on', unlink: 'Unlink', undo: 'Undo', plan: 'Schedule this', link_existing: 'Link an existing task', link_more: 'Link a task',
    empty_pb: 'No task belongs to this playbook yet. Schedule it and it happens by itself at set times.',
    empty_uc: 'No task is linked yet. Link one to see how often it works and how much time that saves.',
    empty_read: 'No task is linked yet.',
    hidden_one: '1 more task belongs here that you may not see.', hidden_many: '{n} more tasks belong here that you may not see.',
    missing: 'Not found: {ref}.', missing_drop: 'Remove',
    unlinked: '{name} is unlinked.', turned_on: 'The task is on.', turned_on_next: 'The task is on. Next time: {when}.', bot_now: '{bot} is now the active bot.', no_switch: 'The task is still off. It belongs to {bot} and switching to that bot did not work.',
    s_failing: 'Keeps failing', s_error: 'Last run failed', s_delivery: 'Not delivered', s_paused: 'Paused', s_ready: 'Ready, still off', s_done: 'Finished', s_unknown: 'Result unknown', s_new: '', s_ok: '',
    never: 'Has not run yet', last: 'Last run {when}', last_ok: 'Last run {when}, worked', last_bad: 'Last run {when}, failed', last_streak: 'Last run {when} · failed {n} times in a row', last_delivery: 'Last run {when}, finished but not delivered',
    next: 'Next run {when}', next_now: 'Due now', no_schedule: 'No set time', own_schedule: 'Own schedule {cron}',
    period: 'Last {days} days: {what}.', not_run: 'has not run yet', none_run: 'no task has run yet', worked_one: 'worked once', worked_many: 'worked {n} times', ran_one: 'ran once', ran_many: 'ran {n} times',
    only_quiet_one: 'checked once, there was nothing to do', only_quiet_many: 'checked {n} times, there was nothing to do', only_failed_one: 'failed once', only_failed_many: 'failed {n} times',
    saved_ok: 'saved {time}', saved_guess: 'saved about {time} (estimate)', saved_mix: 'saved about {time} (partly an estimate)', saved_unknown: 'time saved not known yet', saved_nothing: 'no time saved',
    note_quiet_one: 'Once there was nothing to do.', note_quiet_many: 'Nothing to do {n} times.', note_failed_one: 'Failed once.', note_failed_many: 'Failed {n} times.',
    note_unchecked_one: 'For 1 run we do not know if there was work. It is not counted.', note_unchecked_many: 'For {n} runs we do not know if there was work. They are not counted.',
    note_no_value_one: 'The time saved is not known for 1 task.', note_no_value_many: 'The time saved is not known for {n} tasks.',
    note_high_one: 'The time value of 1 task looks too high. It is not counted.', note_high_many: 'The time value of {n} tasks looks too high. They are not counted.',
    minute: 'minute', minutes: 'minutes', hour: 'hour', hours: 'hours',
    tile_runs: 'Times worked', tile_saved: 'Time saved', tile_failed: 'Failed', tag_days: 'last {days} days', tag_quiet_one: 'nothing to do once', tag_quiet_many: 'nothing to do {n} times', tag_guess: 'estimate', tag_mix: 'partly an estimate', tag_sure: 'confirmed', tag_unknown: 'not known yet',
    guess: 'Estimate: saves {time} per {per}. Is that right?', per_run: 'run', per_day: 'day', per_week: 'week', yes: 'Correct', less: 'Less', more: 'More', guess_saved: 'Thank you, the time saved is updated.',
    badge_one: 'Task failed', badge_many: '{n} tasks failing', count_one: '1 scheduled task', count_many: '{n} scheduled tasks',
    belongs: 'Belongs to', belongs_none: 'No playbook yet', link_to: 'Link to a playbook', k_playbook: 'Playbook', k_usecase: 'Use case',
    pick_task: 'Which task belongs here?', pick_task_hint: 'Linking changes nothing about the task itself.', pick_task_q: 'Search by name or bot', pick_target: 'Where does this task belong?', pick_target_q: 'Search for a playbook or use case',
    pick_none: 'Nothing found.', pick_no_tasks: 'There is no task you can link here.', pick_no_targets: 'There is no playbook or use case you can link.', pick_more: '{n} more. Search to find them.', also: 'also belongs to {title}',
    linked: '{task} now belongs to {title}.', wait: 'One moment…', failed: 'That did not work. Try again later.', no_answer: 'There was no answer. Try again.',
    denied: 'You may not do this. Ask your admin for access.', unlink_denied: 'Only someone who may edit this playbook can unlink this task.', repair_denied: 'You cannot repair this task in a chat. Only the owner of the task who may use the bot can.', workout_denied: 'Only the owner of the task can work it out in Studio.',
    gone: 'This no longer exists, or you may not see it.', task_gone: 'This task no longer exists, or you may not see it.',
    plan_intro: 'The task is prepared and stays off. You switch it on yourself afterwards.', f_name: 'Name', f_bot: 'Bot', f_often: 'How often', f_time: 'Time', f_weekday: 'Day', f_day: 'Day of the month', f_cron: 'Own schedule', f_cron_hint: 'Five fields: minute, hour, day, month, weekday. For example 0 8 * * 1-5.', f_prompt: 'Instruction',
    f_bot_hint: 'Responsible for this task. The task shows up with this bot, on the Bots page and in the task filter. It runs from {active}.',
    f_prompt_hint: 'Made from the steps of the playbook. Change what is not right.',
    o_weekdays: 'Every workday', o_daily: 'Every day', o_weekly: 'Every week', o_monthly: 'Every month', o_own: 'Own schedule',
    prepare: 'Prepare', preparing: 'Preparing the task…', need_time: 'Fill in a time.', need_cron: 'Fill in a schedule.', bad_cron: 'This schedule is not right. Use five fields, for example 0 8 * * 1-5.',
    not_made: 'The task is not prepared. {why}', not_sure: 'There was no answer, so we are not sure if the task was prepared. Try again: we first check if it is already there.',
    value_unknown: 'The playbook has no time value yet',
    made_h: 'The task is ready', on_h: 'The task is on', made: '{name} is prepared and still off.', made_when: '{when}, with {bot}.', made_check: 'Read the instruction once more. All correct? Then switch the task on.', made_first: 'The task was already there, the way you filled it in the first time. What you changed after that is not in it. Open the task to change it.', made_link: 'Linked to this playbook.',
    left_bot: 'Choosing {bot} did not work. The task is now with {active}. {why}', left_link: 'Linking to this playbook did not work. {why}', left_retry: 'Try this again', done: 'Done',
    i_run: 'Carry out the playbook "{title}".', i_steps: 'Steps:', i_step: 'Step {n}', i_person: 'This is done by {who}. Prepare it and leave it ready for that person. Do not do it yourself.', i_rest: 'The rest of this step is done by {who}, not by you. Leave it ready for that person.', i_who: 'a colleague', i_what: 'What has to happen: {text}', i_ask: 'Instruction for this step: {text}', i_skills: 'Use these skills for it: {names}.',
    i_end: 'At the end, say briefly what you did, what is ready and for whom. If there was nothing to do, say so too.',
    page_intro: 'See which tasks belong to a playbook or use case, what they give back and where things go wrong.', p_linked: 'Linked', p_unlinked: 'Not linked', p_failing: 'Keeps failing', p_saved: 'Saved by linked tasks', p_error: 'The tasks do not load. Try again.', p_retry: 'Try again', p_denied: 'You have no access to scheduled tasks. Ask your admin for access.',
    p_none_h: 'No scheduled tasks yet', p_none: 'Open a playbook and choose Schedule this. The task then shows up here.', p_none_read: 'There are no scheduled tasks that you may see.', p_books: 'Go to playbooks',
    sug_h: 'Does this task belong to this playbook?', sug_p: 'You decide. Linking changes nothing about the task itself.', sug_link: 'Link', sug_no: 'No', sug_choose: 'Choose a playbook', sug_words: 'Same words: {words}', sug_bot: 'same bot', sug_ai: 'chosen by AI', sug_said_no: '{task} does not belong to {title}.', sug_none_h: 'Suggestions to link', sug_none: 'There are no suggestions now.', show_all: 'Show all {n}', show_less: 'Show less',
    ai_find: 'Search further with AI', ai_again: 'Search again with AI', ai_running: 'AI is comparing your tasks with the playbooks. You can keep working.', ai_failed: 'Searching with AI did not work.', ai_done: 'AI looked at your tasks.', ai_same: 'There is nothing new to compare.',
    fail_h: 'Tasks that keep failing', linked_h: 'Linked tasks', repair: 'Repair', workout: 'Work out in Studio', link_short: 'Link', rest_h: 'Not linked', rest_q: 'Search for a task', rest_more: '{n} more. Search to find them.'
  };

  const lang = () => ((document.documentElement.lang || 'nl').toLowerCase().startsWith('en') ? 'en' : 'nl');
  const w = (key, vars) => {
    let s = (lang() === 'en' ? EN : NL)[key] ?? key;
    for (const [k, v] of Object.entries(vars || {})) s = s.replace('{' + k + '}', () => String(v));
    return s;
  };
  // "1 taak" and "3 taken" are separate sentences.
  const count = (key, n) => w(key + (n === 1 ? '_one' : '_many'), { n: number(n) });
  const capital = text => text.charAt(0).toUpperCase() + text.slice(1);
  const H = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const ic = (key, size) => window.SPStudio?.icon?.(key, size) || '';
  const toast = (text, type) => { if (typeof showToast === 'function') showToast(text, undefined, type); };
  const number = n => Number(n).toLocaleString(lang() === 'en' ? 'en-GB' : 'nl-NL', { maximumFractionDigits: 1 });

  // ── Reading and writing ───────────────────────────────────────────────────
  const TASKS = '/api/studio/tasks';
  const DAYS = 28, FRESH_MS = 60000, PANEL_MS = 10000, UNDO_MS = 15000, POLL_MS = 3000, LIST_MAX = 40;
  const REFUSED = [401, 403, 404];
  // index: the promise that is being used, data: its last answer, views: the last answer per playbook or use case.
  const C = { index: null, at: 0, scope: '', data: null, denied: false, views: new Map(), tasks: new Map() };
  const undos = new Map();

  const scope = () => String((typeof S !== 'undefined' && S && S.activeProfile) || '');
  const keep = task => { C.tasks.set(task.id, task); return task; };
  // The server keeps every refusal as a request for access, so nothing is asked for someone without the task screen.
  // The rights load next to the page: what is drawn before that shows, what is asked waits for them.
  const closed = () => C.denied || !!(window.SynthPulseWorkspace && window.__GOV_ME__ !== undefined && !window.SynthPulseWorkspace.permitted('tasks'));
  async function rightsLoaded(){
    const until = Date.now() + 15000;
    while (window.SynthPulseWorkspace && window.__GOV_ME__ === undefined && Date.now() < until) await new Promise(done => setTimeout(done, 150));
  }
  const read = async (view, params) => {
    await rightsLoaded();
    if (closed() || window.SynthPulseWorkspace && !window.SynthPulseWorkspace.permitted('tasks')) throw Object.assign(new Error('no task screen'), { status: 403 });
    const got = await api(TASKS + '?' + new URLSearchParams({ view, ...params }), { timeoutToast: false, redirect401: false, fresh: true });
    if (got === undefined) throw Object.assign(new Error('signed out'), { status: 401 });   // api() answers a 401 with undefined
    return got;
  };
  const send = (path, body) => api(path, { method: 'POST', retries: 0, timeoutToast: false, body: JSON.stringify(body) });
  const op = (name, body) => send(TASKS, { op: name, ...body });

  function invalidate(){
    C.index = null;
    C.views.forEach(view => { view.at = 0; });
    if (typeof _botJobsCache !== 'undefined') _botJobsCache = null;
  }
  function loadIndex(){
    if (C.scope !== scope()) { C.scope = scope(); C.data = null; invalidate(); }
    if (closed()) return Promise.resolve(null);
    if (!C.index || Date.now() - C.at > FRESH_MS) {
      C.at = Date.now();
      const asked = C.index = read('index').then(data => {
        Object.values(data.tasks || {}).forEach(keep);
        if (C.index === asked) C.data = data;
        return data;
      }, e => {
        // Someone the server refuses is refused once, not on every screen.
        if (REFUSED.includes(e?.status) && !closed()) { C.denied = true; C.data = null; }
        if (C.index === asked) C.index = null;
        return null;
      });
    }
    return C.index;
  }
  const activeStore = () => (C.scope === scope() && C.data?.active_store) || (typeof _cronActiveBotName === 'function' && _cronActiveBotName()) || 'default';
  const canWrite = () => !!C.data?.can_create;
  const linksOf = jobId => Object.values(C.data?.targets || {}).filter(target => target.jobs.includes(jobId));

  function why(e, denied){
    if (e?.status === 403) return w(denied || 'denied');
    if (e?.status === 404) return w('gone');
    if (!e?.status) return w('no_answer');
    return e.status >= 500 || !e.message ? w('failed') : e.message;
  }

  // ── Words ─────────────────────────────────────────────────────────────────
  function when(iso){
    const rel = typeof _botJobRel === 'function' ? _botJobRel(iso) : '';
    const at = new Date(iso);
    return rel || (isNaN(at) ? '' : at.toLocaleString(lang(), { dateStyle: 'medium', timeStyle: 'short' }));
  }
  const FIVE_FIELDS = /^(\S+\s+){4}\S+$/;
  function schedule_(raw){
    if (!raw) return w('no_schedule');
    const words = typeof _cronScheduleInWords === 'function' ? _cronScheduleInWords(raw) : raw;
    return words === raw && FIVE_FIELDS.test(raw) ? w('own_schedule', { cron: raw }) : capital(words);
  }
  const botTitle = name => (typeof _cronBotTitle === 'function' && _cronBotTitle(name)) || name;
  function lastRun(task){
    if (!task.last_run_at) return w('never');
    const vars = { when: when(task.last_run_at), n: task.streak };
    if (task.state === 'ok') return w('last_ok', vars);
    if (task.state === 'delivery') return w('last_delivery', vars);
    if (task.state === 'failing' || task.state === 'error') return w(task.streak > 1 ? 'last_streak' : 'last_bad', vars);
    return w('last', vars);
  }
  function nextRun(task){
    if (!task.next_run_at) return '';
    return Date.parse(task.next_run_at) <= Date.now() ? w('next_now') : w('next', { when: when(task.next_run_at) });
  }
  // [number, unit]: whole minutes, then hours with one decimal, then whole hours.
  function duration(minutes){
    if (minutes < 60) return [number(Math.round(minutes)), w(Math.round(minutes) === 1 ? 'minute' : 'minutes')];
    const hours = minutes < 600 ? Math.round(minutes / 6) / 10 : Math.round(minutes / 60);
    return [number(hours), w(hours === 1 ? 'hour' : 'hours')];
  }
  // One task gives {minutes, label, high}, a group gives the sums: both become {sure, guess, known, open, high}.
  function saved(ret){
    if ('minutes_confirmed' in ret) return { sure: ret.minutes_confirmed, guess: ret.minutes_estimated, open: ret.no_value, high: ret.high };
    const known = ret.minutes != null && !ret.high, sure = ret.label === 'confirmed';
    return { sure: known && sure ? ret.minutes : 0, guess: known && !sure ? ret.minutes : 0, open: ret.minutes == null ? 1 : 0, high: ret.high ? 1 : 0 };
  }
  // Without minutes there is a difference between nothing saved and not known.
  const unknown = (s, ret) => s.open || s.high || ret.unchecked;
  function savedWords(ret){
    const s = saved(ret), total = s.sure + s.guess;
    if (!total) return w(unknown(s, ret) ? 'saved_unknown' : 'saved_nothing');
    return w(!s.guess ? 'saved_ok' : s.sure ? 'saved_mix' : 'saved_guess', { time: duration(total).join(' ') });
  }
  const didRun = ret => !!(ret && (ret.runs || ret.quiet || ret.failed));
  // A run that nobody can check any more is a run, but not one that did work.
  const done = ret => ret.runs - ret.unchecked;
  function worked(ret, none){
    if (ret.runs) return `${done(ret) ? count('worked', done(ret)) : count('ran', ret.runs)}, ${savedWords(ret)}`;
    if (ret.quiet) return count('only_quiet', ret.quiet);
    return ret.failed ? count('only_failed', ret.failed) : w(none);
  }
  // What the sentence leaves out, so that nobody reads more into the figure than there is.
  function notes(ret){
    const s = saved(ret), out = [];
    if (ret.runs && ret.quiet) out.push(count('note_quiet', ret.quiet));
    if (ret.failed && (ret.runs || ret.quiet)) out.push(count('note_failed', ret.failed));
    if (ret.unchecked) out.push(count('note_unchecked', ret.unchecked));
    if (s.open && s.sure + s.guess) out.push(count('note_no_value', s.open));
    if (s.high) out.push(count('note_high', s.high));
    return out.join(' ');
  }

  // ── Rows ──────────────────────────────────────────────────────────────────
  const LOOK = { ok: ['ok', 'check'], done: ['ok', 'check'], failing: ['error', 'alert'], error: ['error', 'alert'], delivery: ['warn', 'alert'], paused: ['paused', 'pause'], ready: ['paused', 'pause'] };
  const TONE = { failing: 'error', error: 'error', delivery: 'warn' };
  function stateIcon(task){
    const [tone, icon] = LOOK[task.state] || ['paused', 'task'];
    return `<span class="st-type ${tone}">${ic(icon)}</span>`;
  }
  const stateBadge = task => w('s_' + task.state) ? `<span class="om-badge ${TONE[task.state] || ''}">${H(w('s_' + task.state))}</span>` : '';
  const act = (name, label, o = {}) => `<button type="button" class="${o.cls ?? 'sm-btn'}" data-stk-act="${name}"${Object.entries(o.data || {}).map(([k, v]) => ` data-stk-${k}="${H(v)}"`).join('')}${o.about ? ` aria-label="${H(label + ': ' + o.about)}"` : ''}${o.icon && !o.text ? ` title="${H(label)}"` : ''}>${o.icon ? ic(o.icon, 15) || (o.text ? '' : '×') : ''}${o.icon && !o.text ? '' : H(label)}</button>`;
  const canPlan = () => !closed() && typeof _cronCanCreate === 'function' && _cronCanCreate();
  const planButton = id => canPlan() ? act('schedule', w('plan'), { icon: 'calendar', text: true, data: { id } }) : '';
  const canTurnOn = task => task.mine && (task.state === 'ready' || task.state === 'paused') && canWrite();
  // failing: the row stands under a heading that already says so.
  function taskRow(task, o){
    const data = { job: task.id };
    const facts = [lastRun(task), o.failing ? '' : nextRun(task)].filter(Boolean).join(' · ');
    return `<li class="om-row stk-row">${stateIcon(task)}<div class="om-row-main">
      <div class="stk-name"><span class="om-row-title">${H(task.name)}</span>${o.failing ? '' : stateBadge(task)}</div>
      <div class="om-row-sub">${H(schedule_(task.schedule))} · ${H(task.bot_label || botTitle(task.bot))}</div>
      <div class="om-row-sub">${H(facts)}</div>${o.extra || ''}</div>
      <div class="om-row-actions">${o.actions || ''}${canTurnOn(task) ? act('on', w('turn_on'), { data, about: task.name }) : ''}${act('open', w('open'), { data, about: task.name })}${o.unlink || ''}</div></li>`;
  }
  const errorLine = task => task.error ? `<div class="stk-error">${H(task.error)}</div>` : '';
  // A figure that looks too high needs another value; one click would only confirm it.
  function guessLine(task){
    if (task.return?.high || !task.mine || !canWrite() || !['estimated', 'ai_estimate'].includes(task.value?.label) || !task.value.minutes) return '';
    const button = key => act('guess', w(key), { cls: 'om-link', data: { job: task.id, answer: key }, about: task.name });
    return `<div class="stk-guess"><span>${H(w('guess', { time: duration(task.value.minutes).join(' '), per: w('per_' + (task.value.per || 'run')) }))}</span>${button('yes')}${button('less')}${button('more')}</div>`;
  }
  const chipOpen = target => act('target', target.title || w('k_' + target.kind), { cls: 'stk-chip-open', icon: target.kind, text: true, data: { kind: target.kind, id: target.id } });
  const chips = targets => targets.length ? `<div class="stk-chips">${targets.map(target => `<span class="stk-chip">${chipOpen(target)}</span>`).join('')}</div>` : '';
  const unlinkButton = (task, target, key) => act('unlink', w('unlink'), { cls: 'sm-btn stk-quiet', icon: 'unlink', data: { job: task.id, kind: target.kind, id: target.id, key }, about: `${task.name}, ${target.title}` });

  // Undo stays in the place where the change was made, for a short while.
  function undoLine(key, tag = 'div'){
    const undo = undos.get(key);
    return undo ? `<${tag} class="stk-undo"><span role="status">${H(undo.text)}</span>${act('undo', w('undo'), { cls: 'om-link', data: { key } })}</${tag}>` : '';
  }
  function offerUndo(key, text, button, run){
    clearTimeout(undos.get(key)?.timer);
    const undo = { text, run, back: selectorOf(button) };
    undo.timer = setTimeout(function expire(){
      // Someone who reached the button with the keyboard keeps it until they leave it.
      if (document.activeElement?.dataset?.stkAct === 'undo' && document.activeElement.dataset.stkKey === key) { undo.timer = setTimeout(expire, UNDO_MS); return; }
      undos.delete(key); repaint();
    }, UNDO_MS);
    undos.set(key, undo);
  }

  // ── Painting without losing the place ─────────────────────────────────────
  // The same button after a repaint, found by its data attributes.
  function selectorOf(el){
    const attrs = Object.entries(el?.dataset || {}).filter(([key]) => key.startsWith('stk'));
    return attrs.map(([key, value]) => `[data-${key.replace(/[A-Z]/g, c => '-' + c.toLowerCase())}="${CSS.escape(value)}"]`).join('');
  }
  function focusOn(selector, root = document){
    const el = root.querySelector(selector);
    el?.focus({ preventScroll: true });
    return !!el && document.activeElement === el;
  }
  // "Zet aan" and "Klopt" are gone after the click: the open button of the same task is the nearest place.
  const openOf = button => `[data-stk-act="open"][data-stk-job="${CSS.escape(button.dataset.stkJob || '')}"]`;
  const painted = new WeakMap();
  function paint(el, html){
    if (painted.get(el) === html && (html === '' || el.firstChild)) return;
    const active = document.activeElement, back = el.contains(active) ? selectorOf(active) : '';
    painted.set(el, html); el.innerHTML = html;
    if (back) focusOn(back, el) || focusOn(openOf(active), el);
  }
  const undoSelector = key => `[data-stk-act="undo"][data-stk-key="${CSS.escape(key)}"]`;

  // ── Panel on a playbook and a use case ────────────────────────────────────
  const keyOf = el => el.dataset.stkPanel + ':' + el.dataset.stkId;
  function tile(label, value, unit, tag, tone){
    return `<div class="pbx-tile ${tone || ''}"><span class="pbx-tile-label">${H(label)}</span><span class="pbx-tile-value">${H(value)}${unit ? `<small> ${H(unit)}</small>` : ''}</span>${tag ? `<span class="pbx-tile-tag">${H(tag)}</span>` : ''}</div>`;
  }
  function savedTile(label, total, period){
    const s = saved(total), minutes = s.sure + s.guess;
    const tag = !minutes ? (!didRun(total) ? 'not_run' : unknown(s, total) ? 'tag_unknown' : 'saved_nothing') : !s.guess ? 'tag_sure' : s.sure ? 'tag_mix' : 'tag_guess';
    return tile(label, ...(minutes ? duration(minutes) : ['·', '']), [period, w(tag)].filter(Boolean).join(' · '), minutes ? 'good' : '');
  }
  function footnotes(view, key){
    const lines = [];
    if (view.hidden) lines.push(H(count('hidden', view.hidden)));
    for (const ref of view.missing || []) lines.push(`${H(w('missing', { ref }))} ${canWrite() ? act('missing', w('missing_drop'), { cls: 'om-link', data: { ref, kind: view.target.kind, id: view.target.id, key }, about: ref }) : ''}`);
    return lines.length ? `<p class="om-small om-muted stk-foot">${lines.join(' ')}</p>` : '';
  }
  // linked: a use case outside its measure step. Only the tasks, and nothing when there are none.
  function panelHtml(key, view, linked){
    const { target, tasks, total, days } = view, book = target.kind === 'playbook', brief = book || linked;
    const at = { kind: target.kind, id: target.id }, many = tasks.length > 1;
    const title = w(book ? 'title_pb' : linked ? 'title_linked' : 'title_uc');
    const pick = label => act('pick-task', w(label), { icon: 'link', text: true, data: at });
    const undo = undoLine(key), foot = footnotes(view, key);
    if (!tasks.length && linked) return undo + foot;
    if (!tasks.length) {
      const text = view.hidden ? '' : `<p class="om-muted">${H(w(!canWrite() ? 'empty_read' : book ? 'empty_pb' : 'empty_uc'))}</p>`;
      return `<section class="stk-panel" aria-label="${H(title)}"><h3>${H(title)}</h3>${text}${undo}${foot}${canWrite() ? `<div class="stk-actions">${book ? planButton(target.id) : ''}${pick('link_existing')}</div>` : ''}</section>`;
    }
    const rows = tasks.map(task => taskRow(task, {
      extra: errorLine(task) + (many && didRun(task.return) ? `<div class="om-row-sub">${H(capital(worked(task.return, 'not_run')))}</div>` : '') + (brief ? '' : guessLine(task)),
      unlink: task.removable && canWrite() ? unlinkButton(task, target, key) : '' })).join('');
    const note = notes(brief ? total : { ...total, quiet: 0, failed: 0 });   // the tiles already show those two
    const figures = brief
      ? `<p class="stk-return">${H(w('period', { days, what: worked(total, many ? 'none_run' : 'not_run') }))}${note ? ` <span class="om-muted">${H(note)}</span>` : ''}</p>`
      : `<div class="pbx-tiles stk-tiles">${tile(w('tile_runs'), done(total) || !total.runs ? number(done(total)) : '·', '', total.quiet ? count('tag_quiet', total.quiet) : w('tag_days', { days }))}${savedTile(w('tile_saved'), total)}${tile(w('tile_failed'), number(total.failed), '', w('tag_days', { days }), total.failed ? 'stk-bad' : '')}</div>${note ? `<p class="om-small om-muted stk-foot">${H(note)}</p>` : ''}`;
    const list = `<ul class="stk-list${brief ? '' : ' om-card'}">${rows}</ul>`;
    return `<section class="stk-panel ${brief ? 'boxed' : ''}" aria-label="${H(title)}"><header class="stk-head"><h3>${H(title)}</h3>${canWrite() ? pick('link_more') : ''}</header>${brief ? list + undo + figures : figures + list + undo}${foot}</section>`;
  }
  const onlyLinked = el => el.dataset.stkLinked !== undefined;
  function paintPanel(el){
    const view = C.views.get(keyOf(el));
    if (view?.data) paint(el, panelHtml(keyOf(el), view.data, onlyLinked(el)));
  }
  async function fillPanel(el){
    const key = keyOf(el), known = C.views.get(key);
    if (closed()) { hidePanel(el); return; }
    if (known?.data && C.data) paintPanel(el); else if (!el.firstChild && !onlyLinked(el)) paint(el, `<p class="om-small om-muted" role="status">${H(w('loading'))}</p>`);
    if (known?.data && Date.now() - known.at < PANEL_MS) return;   // a page is painted several times in a row
    const turn = el.stkTurn = (el.stkTurn || 0) + 1, stamp = Date.now();
    let refused = false;
    const [index, data] = await Promise.all([loadIndex(), read('target', { kind: el.dataset.stkPanel, id: el.dataset.stkId, days: DAYS }).catch(e => { refused = REFUSED.includes(e?.status); return null; })]);
    if (index && data) { data.tasks.forEach(keep); C.views.set(key, { data, at: stamp }); }
    // The page may show another playbook by now, or a newer answer.
    if (!el.isConnected || keyOf(el) !== key || el.stkTurn !== turn) return;
    if (index && data) paintPanel(el);
    else if (refused || closed()) hidePanel(el);
    else if ((!known?.data || !C.data) && !onlyLinked(el)) paint(el, `<p class="om-small om-muted" role="status">${H(w('p_error'))}</p>`);
  }
  function hidePanel(el){
    paint(el, '');
    if (closed()) document.querySelectorAll('[data-stk-act="schedule"]').forEach(button => { button.hidden = true; });
  }

  // ── Badges on cards ───────────────────────────────────────────────────────
  function paintBadge(el){
    const target = C.data?.targets?.[el.dataset.stkBadge || el.dataset.stkCount];
    const tasks = (target?.jobs || []).map(id => C.data.tasks[id]).filter(Boolean);
    if (el.dataset.stkCount) {
      const n = tasks.length + (target?.hidden || 0);
      paint(el, n ? `<span title="${H(count('count', n))}">${ic('task', 14)} ${n}</span>` : '');
      return;
    }
    const bad = tasks.filter(task => task.state === 'failing' || task.state === 'error');
    paint(el, bad.length ? `<span class="om-badge error">${ic('alert', 13)}${H(count('badge', bad.length))}</span>` : '');
  }

  // ── Row on the task screen ────────────────────────────────────────────────
  function jobRowInner(job){
    const links = linksOf(job.id), key = 'job:' + job.id;
    if (!links.length && !canWrite()) return '';
    const belongs = links.map(target => `<span class="stk-chip">${chipOpen(target)}${canWrite() && (target.can_link || job.mine) ? act('unlink', w('unlink'), { cls: 'stk-chip-x', icon: 'close', data: { job: job.id, kind: target.kind, id: target.id, key }, about: target.title }) : ''}</span>`).join('');
    return `<div class="detail-row-label">${H(w('belongs'))}</div><div class="detail-row-value stk-belongs">${belongs || `<span class="om-muted">${H(w('belongs_none'))}</span>`}${canWrite() ? act('pick-target', w('link_to'), { cls: 'cron-link-btn', data: { job: job.id } }) : ''}${undoLine(key)}</div>`;
  }
  function paintJobRow(el){
    const job = C.tasks.get(el.dataset.stkJobrow), html = job && C.data ? jobRowInner(job) : '';
    paint(el, html); el.hidden = !html;
  }
  function jobRowHtml(job){
    if (closed() || !job?.id) return '';
    const id = String(job.id), known = C.tasks.get(id);
    const store = (typeof _cronOwnerProfileName === 'function' && _cronOwnerProfileName(job)) || 'default';
    const mine = typeof _cronCanChangeBot === 'function' ? !!_cronCanChangeBot(job) : true;
    C.tasks.set(id, { ...known, id, store, mine, name: String(job.name || id) });
    Promise.resolve().then(() => mount(document.getElementById('mainTasks') || document.body));   // the caller puts this on the page first
    return `<div class="detail-row" data-stk-jobrow="${H(id)}" hidden></div>`;
  }

  // ── All placeholders ──────────────────────────────────────────────────────
  const each = (root, selector, run) => root.querySelectorAll(selector).forEach(run);
  function repaint(){
    each(document, '[data-stk-panel]', paintPanel);
    each(document, '[data-stk-badge],[data-stk-count]', paintBadge);
    each(document, '[data-stk-jobrow]', paintJobRow);
    if (pageOpen() && P.jobs) paintPage();
  }
  async function mount(root){
    if (!root) return;
    const small = '[data-stk-badge],[data-stk-count]', any = small + ',[data-stk-jobrow]';
    if (!root.querySelector(any + ',[data-stk-panel]')) return;
    const index = loadIndex();
    if (C.data) { each(root, small, paintBadge); each(root, '[data-stk-jobrow]', paintJobRow); }
    const panels = [...root.querySelectorAll('[data-stk-panel]')].map(fillPanel);
    if (root.querySelector(any)) {
      await index;
      each(root, small, paintBadge); each(root, '[data-stk-jobrow]', paintJobRow);
    }
    await Promise.all(panels);
  }
  // After a change: everything on screen that shows tasks is asked again, and stays readable meanwhile.
  async function refresh(){
    invalidate();
    await Promise.all([mount(document), pageOpen() && P.jobs ? loadPage() : null]);
  }

  // ── Dialogs ───────────────────────────────────────────────────────────────
  function openDialog(title, body, trigger){
    const el = document.createElement('dialog'), back = selectorOf(trigger);
    el.className = 'ucp-dialog stk-dialog';
    el.setAttribute('aria-label', title);
    el.innerHTML = `<header><h2>${H(title)}</h2>${act('close', w('close'), { cls: 'sm-btn stk-quiet', icon: 'close', about: title })}</header>${body}`;
    el.addEventListener('cancel', ev => { if (el.dataset.stkBusy) ev.preventDefault(); });
    el.addEventListener('close', () => {
      el.remove();
      if (trigger.isConnected) trigger.focus({ preventScroll: true });
      // A task that is linked now has left the list "Niet gekoppeld", with its button.
      else focusOn(back) || focusOn('[data-stk-find-rest]') || focusOn(openOf(trigger));
    }, { once: true });
    document.body.append(el);
    el.showModal();
    return el;
  }
  function busy(el, on){
    if (on) el.dataset.stkBusy = '1'; else delete el.dataset.stkBusy;
    el.querySelectorAll('footer .sm-btn,.stk-option').forEach(button => { button.disabled = on; });
  }
  const say = (el, text, bad) => { const line = el.querySelector('[data-stk-say]'); if (line) { line.textContent = text; line.classList.toggle('stk-error', !!bad); } };

  // One searchable list for both directions: a task for this playbook, a playbook for this task.
  let picker = null;
  async function openPicker(o){
    const el = openDialog(o.title, `<div class="ucp-detail-body"><p class="om-muted">${H(w('pick_task_hint'))}</p>
      <input type="search" class="stk-search" data-stk-find placeholder="${H(o.search)}" aria-label="${H(o.search)}" autocomplete="off">
      <p class="om-small om-muted" role="status" data-stk-say>${H(w('loading'))}</p><ul class="stk-options" data-stk-options></ul></div>`, o.trigger);
    el.classList.add('stk-picker');
    const mine = picker = { ...o, el, rows: [] };
    el.addEventListener('close', () => { clearTimeout(mine.timer); if (picker === mine) picker = null; }, { once: true });
    await findOptions(mine, '');
  }
  async function findOptions(p, q){
    const turn = p.turn = (p.turn || 0) + 1;
    try {
      const got = await p.load(q);
      if (p.turn !== turn || !p.el.isConnected) return;
      p.rows = got.rows; p.partial = got.partial;
      paintOptions(p);
    } catch (e) { if (p.turn === turn) say(p.el, why(e), true); }
  }
  const matches = (text, q) => q.toLowerCase().split(/\s+/).every(part => text.toLowerCase().includes(part));
  function paintOptions(p){
    const q = p.el.querySelector('[data-stk-find]').value.trim();
    const rows = p.rows.filter(row => matches(row.name + ' ' + row.sub, q)), shown = rows.slice(0, LIST_MAX);
    paint(p.el.querySelector('[data-stk-options]'), shown.map(row => `<li><button type="button" class="stk-option" data-stk-act="pick" data-stk-value="${H(row.value)}">${row.icon}<span><strong>${H(row.name)}</strong><small>${H(row.sub)}</small></span></button></li>`).join(''));
    say(p.el, !p.rows.length && !q ? w(p.none) : !rows.length ? w('pick_none') : rows.length > shown.length ? w('pick_more', { n: rows.length - shown.length }) : '');
  }
  function onFind(input){
    const p = picker;
    if (!p) return;
    paintOptions(p);
    if (!p.partial) return;
    // The server sends at most 200 titles: with more than that it has to do the searching.
    clearTimeout(p.timer);
    p.timer = setTimeout(() => findOptions(p, input.value.trim()), 250);
  }
  async function pick(button){
    const p = picker;
    busy(p.el, true); say(p.el, w('wait'));
    try {
      await p.choose(button.dataset.stkValue);
      await refresh();
      busy(p.el, false); p.el.close();
    } catch (e) { busy(p.el, false); say(p.el, why(e), true); button.focus(); }
  }
  async function link(job, target){
    await op('link', { job_id: job.id, store: job.store, kind: target.kind, id: target.id });
    toast(w('linked', { task: job.name, title: target.title }), 'success');
  }
  function pickTask(button){
    const { stkKind: kind, stkId: id } = button.dataset;
    let target = { kind, id, title: '' };
    void openPicker({ title: w('pick_task'), search: w('pick_task_q'), none: 'pick_no_tasks', trigger: button,
      load: async () => {
        const [index, view, { tasks }] = await Promise.all([loadIndex(), read('target', { kind, id, days: DAYS }), read('jobs')]);
        target = view.target;
        const taken = index?.targets?.[kind + ':' + id]?.jobs || [];
        const rows = tasks.map(keep).filter(task => (target.can_link || task.mine) && !taken.includes(task.id));
        return { rows: rows.map(task => ({ value: task.id, name: task.name, icon: stateIcon(task),
          sub: [schedule_(task.schedule), task.bot_label, task.linked.length ? w('also', { title: task.linked[0].title }) : ''].filter(Boolean).join(' · ') })) };
      },
      choose: value => link(C.tasks.get(value), target) });
  }
  function pickTarget(button){
    const job = C.tasks.get(button.dataset.stkJob), found = new Map();
    void openPicker({ title: w('pick_target'), search: w('pick_target_q'), none: 'pick_no_targets', trigger: button,
      load: async q => {
        const [, { targets }] = await Promise.all([loadIndex(), read('target_options', { q })]);
        const taken = linksOf(job.id).map(target => target.kind + ':' + target.id);
        const open = targets.filter(target => (target.can_link || job.mine) && !taken.includes(target.kind + ':' + target.id));
        open.forEach(target => found.set(target.kind + ':' + target.id, target));
        return { partial: q !== '' || targets.length >= 200, rows: open.map(target => ({ value: target.kind + ':' + target.id, name: target.title, icon: `<span class="st-type">${ic(target.kind)}</span>`, sub: w('k_' + target.kind) })) };
      },
      choose: value => link(job, found.get(value)) });
  }

  // ── "Plan dit in" ─────────────────────────────────────────────────────────
  // plan: the open dialog. made: the task once it exists; from then on nothing creates again.
  let plan = null;
  const OFTEN = ['weekdays', 'daily', 'weekly', 'monthly', 'own'];
  const plain = text => ' ' + String(text || '').toLowerCase().split(/[^\p{L}\p{N}]+/u).filter(Boolean).join(' ') + ' ';
  // A step is for the bot only when "Wie" names nobody else: "Teamleider, met AI" stays with the team leader.
  function isForBot(actor, bots){
    let left = plain(actor);
    if (!left.trim()) return false;
    // One name, such as "Debiteuren Bot". With anything else in it a person can be meant, and then the step stays with them.
    if (/ bot $/.test(left) && !/[^\p{L}\p{N}' -]| - /u.test(actor) && !/ (en|and|met|with|of|or|van|for|voor|by|door|zonder|without) /.test(left)) return true;
    for (const name of [...bots, ...bots.map(botTitle), 'super agent', 'super agents', 'geplande taak', 'scheduled task']) left = left.split(plain(name)).join(' ');
    return left.split(' ').every(word => /^(|ai|(super)?agents?|assistente?|assistant|automatisch|automatic(ally)?|.*bots?|de|het|een|en|met|the|an?|and|with)$/.test(word));
  }
  function instruction(pb){
    // "jij" is the colleague who reads the playbook, but the bot reads this text.
    const nobody = /^(jij|ik|you)\b|^(je|me|mens|medewerker|gebruiker|person|human|user)?$/i;
    const text = v => String(v || '').trim();
    const steps = (pb.steps || []).filter(step => step && (text(step.title) || text(step.text) || text(step.prompt))).map((step, i) => {
      const who = text(step.actor).replace(nobody, w('i_who'));
      const what = text(step.text), ask = text(step.prompt) && w('i_ask', { text: text(step.prompt) });
      const lines = isForBot(step.actor, pb.links?.bots || []) ? [what, ask]
        : [ask, w(ask ? 'i_rest' : 'i_person', { who }), what && w('i_what', { text: what })];   // a prompt is for the bot, also in a step of a person
      return `${i + 1}. ${[text(step.title) || w('i_step', { n: i + 1 }), ...lines].filter(Boolean).join('\n').replace(/\n/g, '\n   ')}`;
    });
    const skills = pb.links?.skills || [];
    return [w('i_run', { title: text(pb.title) }) + (text(pb.summary) ? ' ' + text(pb.summary) : ''), skills.length ? w('i_skills', { names: skills.join(', ') }) : '', steps.length ? w('i_steps') + '\n' + steps.join('\n') : '', w('i_end')].filter(Boolean).join('\n\n');
  }
  function valueOf(pb, task){
    const value = pb.value || {}, before = Number(value.minutes_before) || 0;
    return { task: task.slice(0, 120), source: 'playbook', ...(pb.team ? { team: pb.team } : {}),
      ...(before > 0 ? { before_minutes: before, review_minutes: Math.min(Number(value.minutes_now) || 0, before), per: 'run', confidence: 'estimated' }
        : { unknown: true, unknown_reason: w('value_unknown') }) };
  }
  function cronOf(form){
    const f = form.elements, often = f.often.value;
    if (often === 'own') return f.cron.value.trim();
    const [hour, minute] = f.time.value.split(':').map(Number);
    if (!f.time.value || Number.isNaN(hour)) return '';
    return `${minute} ${hour} ${often === 'monthly' ? f.day.value : '*'} * ${often === 'weekdays' ? '1-5' : often === 'weekly' ? f.weekday.value : '*'}`;
  }
  function showMoment(form){
    const often = form.elements.often.value;
    form.querySelectorAll('[data-stk-for]').forEach(label => {
      const on = label.dataset.stkFor.split(' ').includes(often);
      label.hidden = !on;
      label.querySelector('input,select').disabled = !on;
    });
    const cron = cronOf(form);
    form.querySelector('[data-stk-words]').textContent = FIVE_FIELDS.test(cron) ? schedule_(cron) : '';
  }
  function planForm(pb, bots, bot, active){
    const option = (value, label, on) => `<option value="${H(value)}"${on ? ' selected' : ''}>${H(label)}</option>`;
    // 4 January 2027 is a Monday; 0 is Sunday in a schedule.
    const weekday = n => new Intl.DateTimeFormat(lang(), { weekday: 'long', timeZone: 'UTC' }).format(new Date(Date.UTC(2027, 0, 3 + n)));
    return `<form data-stk-form><div class="ucp-detail-body"><p class="om-muted">${H(w('plan_intro'))}</p><div class="stk-fields">
      <label class="wide">${H(w('f_name'))}<input name="title" required maxlength="120" value="${H(String(pb.title || '').slice(0, 120))}"></label>
      <label class="wide">${H(w('f_bot'))}<select name="bot">${bots.map(name => option(name, botTitle(name), name === bot)).join('')}</select><small>${H(w('f_bot_hint', { active: botTitle(active) }))}</small></label>
      <label>${H(w('f_often'))}<select name="often">${OFTEN.map(key => option(key, w('o_' + key))).join('')}</select></label>
      <label data-stk-for="weekly">${H(w('f_weekday'))}<select name="weekday">${[1, 2, 3, 4, 5, 6, 0].map(n => option(n, weekday(n || 7))).join('')}</select></label>
      <label data-stk-for="monthly">${H(w('f_day'))}<select name="day">${Array.from({ length: 28 }, (_, i) => option(i + 1, i + 1)).join('')}</select></label>
      <label data-stk-for="weekdays daily weekly monthly">${H(w('f_time'))}<input type="time" name="time" value="08:00" required></label>
      <label data-stk-for="own">${H(w('f_cron'))}<input name="cron" required autocomplete="off" spellcheck="false" placeholder="0 8 * * 1-5"><small>${H(w('f_cron_hint'))}</small></label>
      <p class="wide om-small om-muted"><span data-stk-words aria-live="polite"></span></p>
      <label class="wide">${H(w('f_prompt'))}<textarea name="prompt" required rows="9">${H(instruction(pb))}</textarea><small>${H(w('f_prompt_hint'))}</small></label></div></div>
      <footer><p role="status" data-stk-say></p>${act('close', w('cancel'))}<button type="submit" class="sm-btn primary">${ic('calendar', 15)}${H(w('prepare'))}</button></footer></form>`;
  }
  async function schedule(pb, trigger){
    if (plan?.el.isConnected) return;
    const [profiles, index] = await Promise.all([typeof loadCronProfiles === 'function' ? loadCronProfiles() : [], loadIndex()]);
    // Loading takes a moment: someone who left this playbook by now gets no dialog over the next screen.
    if (plan?.el.isConnected || ![...document.querySelectorAll(selectorOf(trigger))].some(button => button.getClientRects().length)) return;
    if (!index) { toast(w(closed() ? 'denied' : 'failed'), 'error'); return; }
    const active = activeStore(), bots = [...new Set([active, ...(profiles || []).map(p => p?.name).filter(Boolean)])];
    const same = (a, b) => String(a).trim().toLowerCase() === String(b).trim().toLowerCase();
    const bot = (pb.links?.bots || []).map(name => bots.find(known => same(known, name) || same(botTitle(known), name))).find(Boolean) || active;
    const el = openDialog(w('plan'), planForm(pb, bots, bot, active), trigger);
    // Which tasks were there before: only a new one can be the one this dialog made.
    plan = { pb, el, active, made: null, unsure: false, trouble: {}, before: read('jobs').then(got => new Set(got.tasks.map(task => task.id)), () => null) };
    const mine = plan;
    el.addEventListener('close', () => { if (plan === mine) plan = null; }, { once: true });
    showMoment(el.querySelector('form'));
  }
  // After an answer that says nothing for certain: is the task there? Fails when that cannot be seen.
  async function findMade(p){
    const [before, got] = await Promise.all([p.before, read('jobs')]);
    if (!before) throw new Error('no list to compare with');
    return got.tasks.find(task => task.mine && task.state === 'ready' && task.store === p.active && task.name === p.form.name && !before.has(task.id)) || null;
  }
  async function makeTask(p){
    const { bot: _bot, ...body } = p.form;
    try {
      await p.before;
      const { team, ...value } = valueOf(p.pb, p.form.name), create = more => send('/api/crons/create', { ...body, deliver: 'local', enabled: false, value: { ...value, ...more }, category: p.pb.category || 'Studio' });
      // The server refuses a team that was removed; then the task goes without one.
      const got = team ? await create({ team }).catch(e => { if (e?.status === 400 && /team/i.test(e.message)) return create(); throw e; }) : await create();
      if (!got?.job?.id) throw new Error('no task in the answer');
      p.unsure = false;
      return { id: String(got.job.id), name: String(got.job.name || p.form.name) };
    } catch (e) {
      if (e?.status === 403) throw e;
      const found = await findMade(p).catch(() => null);
      if (found) return found;
      p.unsure = !e?.status || e.status >= 500;
      throw e;
    }
  }
  async function submitPlan(form){
    const p = plan, f = form.elements, cron = cronOf(form);
    if (!p || p.el.dataset.stkBusy) return;
    const own = f.often.value === 'own';
    if (!cron) { say(p.el, w(own ? 'need_cron' : 'need_time'), true); return; }
    if (own && !FIVE_FIELDS.test(cron)) { say(p.el, w('bad_cron'), true); f.cron.focus(); return; }
    const filled = { name: f.title.value.trim().replace(/\s+/g, ' '), prompt: f.prompt.value.trim(), schedule: cron, bot: f.bot.value };
    busy(p.el, true); say(p.el, w('preparing'));
    try {
      // The task of the first try can be there after all, with what was filled in then.
      const found = p.unsure ? await findMade(p) : null;
      p.first = !!found && ['name', 'prompt', 'schedule'].some(key => filled[key] !== p.form[key]);
      p.form = found ? { ...filled, name: found.name, schedule: found.schedule } : filled;
      const task = found || await makeTask(p);
      p.made = { store: p.active, bot: p.active, ...task };
      p.left = [...(p.form.bot !== p.active ? ['bot'] : []), 'link'];
    } catch (e) {
      busy(p.el, false);
      say(p.el, p.unsure ? w('not_sure') : own && e?.status === 400 ? w('bad_cron') : w('not_made', { why: why(e) }), true);
      form.querySelector('[type=submit]').focus();
      return;
    }
    await finishPlan(p);
  }
  // The steps after the task exists. Each stands alone, so a retry repeats only what did not work.
  async function finishPlan(p){
    busy(p.el, true);
    const job = p.made, steps = {
      bot: async () => { await send('/api/crons/assign', { job_id: job.id, owner_profile: job.store, bot: p.form.bot }); job.bot = p.form.bot; },
      link: () => op('link', { job_id: job.id, store: job.store, kind: 'playbook', id: p.pb.id }) };
    for (const key of [...p.left]) {
      try { await steps[key](); p.left = p.left.filter(left => left !== key); }
      catch (e) { p.trouble[key] = why(e); }
    }
    busy(p.el, false);
    paintPlan(p);
    await refresh();
  }
  function paintPlan(p){
    const job = p.made, bot = botTitle(p.form.bot), active = botTitle(p.active);
    const line = (ok, text) => `<li>${`<span class="st-type ${ok ? 'ok' : 'error'}">${ic(ok ? 'check' : 'alert')}</span>`}<span>${H(text)}</span></li>`;
    const left = key => p.left.includes(key);
    const lines = [line(true, p.on || w('made', { name: job.name }) + ' ' + w('made_when', { when: schedule_(p.form.schedule), bot: left('bot') ? active : bot }))];
    if (left('bot')) lines.push(line(false, w('left_bot', { bot, active, why: p.trouble.bot })));
    lines.push(left('link') ? line(false, w('left_link', { why: p.trouble.link })) : line(true, w('made_link')));
    // The last button is the next thing to do.
    const buttons = p.on ? [['made-open', 'open'], ['close', 'done']] : [['close', 'done'], ['made-open', 'open'], ['made-on', 'turn_on']];
    if (p.left.length) buttons.push(['made-retry', 'left_retry']);
    const footer = buttons.map(([name, label], i) => act(name, w(label), { cls: i === buttons.length - 1 ? 'sm-btn primary' : 'sm-btn' })).join('');
    const title = w(p.on ? 'on_h' : 'made_h');
    p.el.setAttribute('aria-label', title);
    p.el.querySelector('h2').textContent = title;
    p.el.querySelector('[data-stk-form],[data-stk-made]').outerHTML = `<div data-stk-made><div class="ucp-detail-body"><ul class="stk-steps">${lines.join('')}</ul></div>
      <footer><p role="status" data-stk-say>${H(p.first ? w('made_first') : p.left.length || p.on ? '' : w('made_check'))}</p>${footer}</footer></div>`;
    p.el.querySelector('footer .primary').focus();
  }

  // ── What a button does ────────────────────────────────────────────────────
  // The server switches a task on only from the bot that holds it, so that bot becomes the active one first.
  async function switchOn(task){
    let other = '';
    if (task.store !== activeStore()) {
      if (typeof loadCronProfiles === 'function') await loadCronProfiles();   // it knows what the bots are called
      other = botTitle(task.store);
      if (!await switchToProfile(task.store)) throw Object.assign(new Error(w('no_switch', { bot: other })), { status: 409 });
      if (typeof closeMobileSidebar === 'function') closeMobileSidebar();   // on a phone the switch opens the list of chats
    }
    const got = await send('/api/crons/resume', { job_id: task.id });
    const next = got?.job?.next_run_at;
    return (next ? w('turned_on_next', { when: when(next) }) : w('turned_on')) + (other ? ' ' + w('bot_now', { bot: other }) : '');
  }
  async function openTask(task){
    try {
      await openCronFromBot(task.id, task.store === 'default' ? '' : task.store, task.bot);
      const there = typeof _currentPanel !== 'undefined' && _currentPanel === 'tasks' && typeof _currentCronDetail !== 'undefined';
      if (there && String(_currentCronDetail?.id) !== String(task.id)) { toast(w('task_gone'), 'error'); return false; }
      return true;
    } catch (e) { toast(why(e), 'error'); return false; }
  }
  // The question waits in the message box: the person reads it and sends it.
  async function repair(task){
    try {
      const got = await op('repair', { job_id: task.id, store: task.store, lang: lang() });
      await openCronJobChat(got.session_id, got.profile);
      const open = typeof S !== 'undefined' && S?.session?.session_id;
      if (open && open !== got.session_id) return false;
      const box = document.getElementById('msg');
      if (!box) return false;
      if (!box.value.includes(got.text)) box.value = [box.value.trim(), got.text].filter(Boolean).join('\n\n');
      box.dispatchEvent(new Event('input', { bubbles: true }));
      box.focus();
      return true;
    } catch (e) { toast(why(e, 'repair_denied'), 'error'); return false; }
  }
  async function workout(task){
    try {
      const got = await op('workout', { job_id: task.id, store: task.store, lang: lang() });
      invalidate();
      await window.SPStudio?.openUseCase?.(got.usecase?.id || got.usecase);
      return true;
    } catch (e) { toast(why(e, 'workout_denied'), 'error'); return false; }
  }
  async function openTarget(kind, id){
    if (typeof _currentPanel !== 'undefined' && _currentPanel !== 'studio' && typeof switchPanel === 'function') await switchPanel('studio');
    if (kind === 'playbook') await window.SPLibrary?.openPlaybook?.(id); else await window.SPStudio?.openUseCase?.(id);
  }
  // For the build step: links the task it just made. False when that did not work; the task itself is fine.
  async function linkCreated(job, store, kind, id){
    try { await op('link', { job_id: job.id, store, kind, id }); invalidate(); return true; }
    catch (_e) { return false; }
  }
  async function unlink(button){
    const { stkJob: id, stkKind: kind, stkId: targetId, stkKey: key } = button.dataset, job = C.tasks.get(id);
    try { await op('unlink', { job_id: id, kind, id: targetId }); }
    catch (e) { toast(why(e, kind === 'playbook' ? 'unlink_denied' : 'denied'), 'error'); return; }
    offerUndo(key, w('unlinked', { name: job.name }), button, () => op('link', { job_id: id, store: job.store, kind, id: targetId }));
    await refresh();
    focusOn(undoSelector(key));
  }
  async function dropMissing(button){
    const { stkRef: ref, stkKind: kind, stkId: id } = button.dataset;
    await op('unlink', { ref, kind, id });
    await refresh();
  }
  async function undo(button){
    const key = button.dataset.stkKey, entry = undos.get(key);
    if (!entry) return;
    await entry.run();
    clearTimeout(entry.timer); undos.delete(key);
    await refresh();
    focusOn(entry.back);
  }

  // ── Studio section "Geplande taken" ───────────────────────────────────────
  const P = { body: null, jobs: null, overview: null, found: null, asked: false, moved: 0, all: {}, open: false, q: '', timer: 0 };
  const part = name => P.body.querySelector(`[data-stk-part="${name}"]`);
  // Every Studio section is painted in the same box, so the box alone does not say that this page is open.
  const pageOpen = () => !!P.body?.isConnected && !!part('tiles');
  function render(body){
    P.body = body; P.jobs = P.overview = P.found = null; P.asked = P.open = false; P.all = {}; P.q = '';
    body.innerHTML = `<p class="om-intro">${H(w('page_intro'))}</p><div data-stk-part="tiles"></div><div data-stk-part="failing"></div><div data-stk-part="suggest"></div><div data-stk-part="linked"></div><div data-stk-part="rest"></div>`;
    paint(part('tiles'), `<p class="om-muted" role="status">${H(w('loading'))}</p>`);
    invalidate();
    return loadPage();
  }
  async function loadPage(){
    void loadFound();
    read('overview', { days: DAYS }).then(got => { if (pageOpen()) { P.overview = got; if (P.jobs?.length) paintTiles(); } }, () => {});
    try {
      const [index, got] = await Promise.all([loadIndex(), read('jobs')]);
      if (!pageOpen()) return;
      if (!index) throw Object.assign(new Error('no index'), { status: closed() ? 403 : 500 });
      P.jobs = got.tasks.map(keep);
      paintPage(); askOnce();
    } catch (e) {
      if (!pageOpen()) return;
      P.jobs = null;
      const refused = REFUSED.includes(e?.status);
      ['failing', 'suggest', 'linked', 'rest'].forEach(name => paint(part(name), ''));
      paint(part('tiles'), `<div class="om-empty"><p role="status">${H(w(refused ? 'p_denied' : 'p_error'))}</p>${refused ? '' : `<div class="om-actions">${act('retry', w('p_retry'))}</div>`}</div>`);
    }
  }
  // Which task and playbook stand where in the list of suggestions.
  const order = () => String(P.found?.items.map(item => [item.job.id, item.matches[0].id]));
  async function loadFound(polled){
    clearTimeout(P.timer);
    let got = null;
    try { got = await read('suggestions'); } catch (_e) { /* no suggestions is not worth a message */ }
    if (!pageOpen()) return;
    const before = order();
    if (got) { got.items.forEach(item => keep(item.job)); P.found = got; }
    if (polled && order() !== before) P.moved = Date.now();
    if (P.jobs) { paintFound(); askOnce(); }
    pollFound();
  }
  function pollFound(){
    clearTimeout(P.timer);
    if (P.found?.ai?.state !== 'running') return;
    P.timer = setTimeout(() => {
      if (!pageOpen()) return;
      if (document.hidden || !P.body.getClientRects().length) pollFound(); else void loadFound(true);
    }, POLL_MS);
  }
  function paintPage(){
    if (!P.jobs.length) {
      ['failing', 'suggest', 'linked', 'rest'].forEach(name => paint(part(name), ''));
      paint(part('tiles'), `<div class="om-empty">${ic('task', 26)}<h3>${H(w('p_none_h'))}</h3><p>${H(w(canWrite() ? 'p_none' : 'p_none_read'))}</p>${canWrite() ? `<div class="om-actions">${act('books', w('p_books'))}</div>` : ''}</div>`);
      return;
    }
    paintTiles(); paintFailing(); paintFound(); paintLinked(); paintRest();
  }
  function paintTiles(){
    const linked = P.jobs.filter(task => task.linked.length).length, failing = P.jobs.filter(task => task.state === 'failing').length, total = P.overview?.total;
    paint(part('tiles'), `<div class="pbx-tiles stk-page-tiles">${tile(w('p_linked'), number(linked))}${tile(w('p_unlinked'), number(P.jobs.length - linked))}${tile(w('p_failing'), number(failing), '', '', failing ? 'stk-bad' : '')}${total ? savedTile(w('p_saved'), total, w('tag_days', { days: DAYS })) : tile(w('p_saved'), '·')}</div>`);
  }
  function paintFailing(){
    const rows = P.jobs.filter(task => task.state === 'failing').map(task => {
      const data = { job: task.id };
      const button = name => act(name, w(name), { data, about: task.name });
      return taskRow(task, { failing: true, extra: errorLine(task) + chips(task.linked), actions: canWrite() ? (task.can_repair ? button('repair') : '') + (task.mine ? button('workout') : '') : '' });
    });
    paint(part('failing'), rows.length ? `<section class="stk-block"><h3>${H(w('fail_h'))}</h3><ul class="stk-list om-card">${rows.join('')}</ul></section>` : '');
  }
  const FEW = 5, MANY = 12;
  // [rows to show, button for the others]
  function firstRows(list, rows, max){
    return [P.all[list] ? rows : rows.slice(0, max), rows.length > max ? act('all', w(P.all[list] ? 'show_less' : 'show_all', { n: rows.length }), { cls: 'om-link', data: { list } }) : ''];
  }
  function reasons(match){
    const words = match.why?.length ? w('sug_words', { words: match.why.join(', ') }) : '';
    return capital([words, match.same_bot ? w('sug_bot') : '', match.by === 'ai' ? w('sug_ai') : ''].filter(Boolean).join(' · '));
  }
  function foundRow({ job, matches: found }){
    const match = found.find(row => row.id === P.chosen?.[job.id]) || found[0], data = { job: job.id, id: match.id };
    const name = found.length > 1
      ? `<select class="om-select" data-stk-choose="${H(job.id)}" aria-label="${H(w('sug_choose') + ': ' + job.name)}">${found.map(row => `<option value="${H(row.id)}"${row === match ? ' selected' : ''}>${H(row.title)}</option>`).join('')}</select>`
      : act('target', match.title, { cls: 'stk-match-open', data: { kind: 'playbook', id: match.id } });
    return `<li class="om-row stk-row stk-found">${stateIcon(job)}<div class="om-row-main"><div class="stk-name"><span class="om-row-title">${H(job.name)}</span></div><div class="om-row-sub">${H(schedule_(job.schedule))} · ${H(job.bot_label)}</div></div>
      <div class="stk-match"><span class="stk-match-name">${ic('playbook', 15)}${name}</span><span class="om-row-sub">${H(reasons(match))}</span></div>
      <div class="om-row-actions">${act('accept', w('sug_link'), { data, about: `${job.name}, ${match.title}` })}${act('reject', w('sug_no'), { cls: 'sm-btn stk-quiet', data, about: `${job.name}, ${match.title}` })}</div></li>`;
  }
  function aiLine(ai){
    if (ai.state === 'running') return `<p class="stk-ai" role="status"><span class="om-dot new st-pulse" aria-hidden="true"></span>${H(w('ai_running'))}</p>`;
    const text = ai.state === 'failed' ? w('ai_failed') : ai.state === 'done' ? w(P.found.same ? 'ai_same' : 'ai_done') : '';
    return `<div class="stk-ai"><span role="status">${H(text)}</span>${act('suggest', w(text ? 'ai_again' : 'ai_find'), { icon: 'spark', text: true })}</div>`;
  }
  function paintFound(){
    const el = part('suggest'), open = P.jobs.some(task => !task.linked.length), undo = undoLine('suggest', 'li');
    if (!P.found || !canWrite() || (!open && !undo)) { paint(el, ''); return; }
    // A row leaves as soon as the task is linked, also when the list of suggestions is asked again later.
    const items = P.found.items.filter(item => !P.jobs.find(task => task.id === item.job.id)?.linked.length), ai = P.found.ai || {};
    const [shown, more] = firstRows('suggest', items, FEW), rows = shown.map(foundRow).join('');
    const head = rows ? `<h3>${H(w('sug_h'))}</h3><p class="om-muted">${H(w('sug_p'))}</p>`
      : `<h3>${H(w('sug_none_h'))}</h3>${undo || ai.state === 'running' ? '' : `<p class="om-muted">${H(w('sug_none'))}</p>`}`;
    paint(el, `<section class="stk-block">${head}${undo || rows ? `<ul class="stk-list om-card">${undo}${rows}</ul>` : ''}${more}${aiLine(ai)}</section>`);
  }
  // Each task once, also when it belongs to more than one playbook. A failing task is in the block above.
  function paintLinked(){
    const [shown, more] = firstRows('linked', P.jobs.filter(task => task.linked.length && task.state !== 'failing'), MANY);
    paint(part('linked'), shown.length ? `<section class="stk-block"><h3>${H(w('linked_h'))}</h3><ul class="stk-list om-card">${shown.map(task => taskRow(task, { extra: chips(task.linked) })).join('')}</ul>${more}</section>` : '');
  }
  function paintRest(){
    const el = part('rest'), rest = P.jobs.filter(task => !task.linked.length);
    if (!rest.length) { paint(el, ''); return; }
    // The box and its search field stay; only the count and the rows change.
    if (!el.querySelector('details')) paint(el, `<details class="stk-rest" data-stk-rest${P.open ? ' open' : ''}><summary><span class="om-chev" aria-hidden="true"></span><strong>${H(w('rest_h'))}</strong><span class="om-side-count" data-stk-total></span></summary>
      <input type="search" class="stk-search" data-stk-find-rest value="${H(P.q)}" placeholder="${H(w('rest_q'))}" aria-label="${H(w('rest_q'))}" autocomplete="off"><ul class="stk-list om-card"></ul><p class="om-small om-muted" role="status"></p></details>`);
    const found = rest.filter(task => matches(`${task.name} ${task.bot_label}`, P.q)), shown = found.slice(0, LIST_MAX);
    el.querySelector('[data-stk-total]').textContent = rest.length;
    const list = el.querySelector('ul');
    list.hidden = !shown.length;
    paint(list, shown.map(task => taskRow(task, { actions: canWrite() ? act('pick-target', w('link_short'), { icon: 'link', text: true, data: { job: task.id }, about: task.name }) : '' })).join(''));
    el.querySelector('p').textContent = !found.length ? w('pick_none') : found.length > shown.length ? w('rest_more', { n: found.length - shown.length }) : '';
  }
  async function decide(button, accept){
    // The AI just put other rows here: this click was meant for what stood here a moment ago.
    if (Date.now() - P.moved < 700) return;
    const { stkJob: id, stkId: target } = button.dataset, item = P.found.items.find(row => row.job.id === id);
    const match = item.matches.find(row => row.id === target), pair = { job_id: id, store: item.job.store, kind: 'playbook', id: target };
    await op(accept ? 'link' : 'reject', pair);
    const names = { task: item.job.name, title: match.title };
    offerUndo('suggest', accept ? w('linked', names) : w('sug_said_no', names), button, () => op(accept ? 'unlink' : 'restore_match', pair));
    // The answer of the server follows; the row does not wait for it.
    item.matches = accept ? [] : item.matches.filter(row => row !== match);
    P.found.items = P.found.items.filter(row => row.matches.length);
    paintFound();
    focusOn(undoSelector('suggest'));
    await refresh();
  }
  async function askAi(){
    const got = await op('suggest');
    P.found = { ...P.found, ai: got.ai || { state: 'running' }, same: got.ai?.state === 'done' };
    paintFound(); pollFound();
  }
  // Words alone find little, so the first time the AI starts by itself. After that only the button does it.
  function askOnce(){
    if (P.asked || !P.jobs || P.found?.ai?.state !== 'idle' || !canWrite() || P.jobs.every(task => task.linked.length)) return;
    P.asked = true;
    askAi().catch(() => {});   // the button is still there
  }

  // ── Events ────────────────────────────────────────────────────────────────
  const taskOf = button => C.tasks.get(button.dataset.stkJob);
  const ACTS = {
    open: b => openTask(taskOf(b)), repair: b => repair(taskOf(b)), workout: b => workout(taskOf(b)), unlink, undo, missing: dropMissing,
    target: b => openTarget(b.dataset.stkKind, b.dataset.stkId), 'pick-task': pickTask, 'pick-target': pickTarget, pick,
    on: async b => { toast(await switchOn(taskOf(b)), 'success'); await refresh(); },
    guess: async b => { await send('/api/value/job', { action: 'confirm', job_id: b.dataset.stkJob, store: taskOf(b).store, answer: b.dataset.stkAnswer }); toast(w('guess_saved'), 'success'); await refresh(); },
    schedule: async b => schedule(await api('/api/studio/playbook?id=' + encodeURIComponent(b.dataset.stkId), { timeoutToast: false }), b),
    close: b => { const el = b.closest('dialog'); if (!el.dataset.stkBusy) el.close(); },
    'made-retry': () => { say(plan.el, w('wait')); return finishPlan(plan); },
    'made-open': async b => { const task = plan.made; b.closest('dialog').close(); await openTask(task); },
    'made-on': async () => { const p = plan; p.on = await switchOn(p.made); paintPlan(p); await refresh(); },
    retry: () => render(P.body), books: () => window.SPStudio?.setTab?.('playbooks'), suggest: askAi,
    all: b => { const list = b.dataset.stkList; P.all[list] = !P.all[list]; paintPage(); }, accept: b => decide(b, true), reject: b => decide(b, false)
  };
  document.addEventListener('click', ev => {
    const b = ev.target.closest?.('[data-stk-act]'), run = b && ACTS[b.dataset.stkAct];
    // A row that is handled makes room for the next one: the second click of a double click would hit that.
    // aria-busy instead of disabled: a disabled button loses the focus.
    if (!run || ev.detail > 1 || b.getAttribute('aria-busy') === 'true') return;
    b.setAttribute('aria-busy', 'true');
    Promise.resolve().then(() => run(b)).catch(e => {
      const el = b.closest('dialog');
      if (el) say(el, why(e), true); else toast(why(e), 'error');
    }).finally(() => b.removeAttribute('aria-busy'));
  });
  document.addEventListener('submit', ev => {
    if (!ev.target.matches?.('[data-stk-form]')) return;
    ev.preventDefault();
    void submitPlan(ev.target);
  });
  document.addEventListener('input', ev => {
    const el = ev.target;
    if (el.matches?.('[data-stk-find]')) onFind(el);
    else if (el.matches?.('[data-stk-find-rest]')) { P.q = el.value.trim(); paintRest(); }
    else if (el.closest?.('[data-stk-form]')) showMoment(el.closest('form'));
  });
  document.addEventListener('change', ev => {
    const job = ev.target.dataset?.stkChoose;
    if (!job) return;
    P.chosen = { ...P.chosen, [job]: ev.target.value };
    paintFound();
  });
  document.addEventListener('toggle', ev => { if (ev.target.matches?.('[data-stk-rest]')) P.open = ev.target.open; }, true);

  window.SPStudioTasks = { mount, render, jobRowHtml, planButton, schedule, linkCreated, openTask, repair, workout, invalidate, activeStore,
    allowed: () => loadIndex().then(index => !!index) };
})();
