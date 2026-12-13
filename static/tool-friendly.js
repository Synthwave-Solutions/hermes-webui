/* Plain-language tool rows for the chat worklog.
 *
 * Turns a raw tool call ({name,args,done,is_error,duration,...}) into an emoji,
 * a short human title and a short human target ("💻 Opdracht uitgevoerd · Tests
 * gedraaid"). Raw commands, arguments and output stay behind the row's Details
 * toggle; nothing here ever returns a full command line or file path.
 *
 * Pure functions, no DOM work, so it is cheap to call per row and testable in
 * Node (tests/test_tool_friendly_ui.cjs).
 */
(function(root){
  'use strict';

  // ── Language: same order as the SynthPulse feature guide (help-guide.js) ──
  let forced=null;
  function lang(){
    if(forced) return forced;
    // The app language (static/i18n.js `_localeCode`, a script-global) wins.
    try{ if(typeof _localeCode==='string'&&_localeCode) return _localeCode.toLowerCase().startsWith('nl')?'nl':'en'; }catch(_){}
    try{ const s=root.localStorage&&root.localStorage.getItem('sp-feature-guide-language'); if(s==='nl'||s==='en') return s; }catch(_){}
    try{ const n=root.navigator&&(root.navigator.language||''); return String(n).toLowerCase().startsWith('nl')?'nl':'en'; }catch(_){}
    return 'en';
  }

  const COPY={
    nl:{
      steps:'Werkstappen', running:'Bezig', done:'Klaar', failed:'Mislukt', stopped:'Gestopt', details:'Details',
      last_seen:'Laatst gezien: bezig', queued:'In de wachtrij', subagent:'Collega', subagents:'Teamwerk',
      tools_one:'1 stap', tools_many:'{n} stappen', subagents_title:'Teamwerk', subagents_empty:'Nog geen activiteit',
      subagents_more:'Toon alle stappen', step_more:'{n} eerdere stappen niet bewaard',
      processed:'Verwerkt', processed_in:'Verwerkt in {d}', working:'Bezig', now:'nu', open_thread:'Bekijk het volledige gesprek',
      error_title:'Er ging iets mis', error_hint:'Probeer het opnieuw. Blijft dit gebeuren, geef het dan door aan support.',
      handoff_running:'{from} geeft dit door aan {to}…', handoff_asked:'{from} heeft {to} gevraagd',
      handoff_takeover:'{to} neemt het hierna over in dit gesprek', handoff_list_running:'{from} kijkt wie kan helpen…',
      handoff_list:'{from} keek wie kan helpen', handoff_join:'{from} stelt voor om {to} aan dit gesprek toe te voegen',
      handoff_not_available:'Niet doorgegeven: {to} is niet beschikbaar voor jou', handoff_limit:'Maximaal vier keer doorgeven bereikt',
      handoff_failed:'Niet doorgegeven aan {to}', handoff_view_task:'Bekijk de opdracht', another_bot:'een andere bot', and:'en',
      team_result_ready:'Resultaat binnen', team_coordinator:'Gecoördineerd door {name}', team_status_queued:'Wacht op zijn beurt', team_status_queued_handoff:'Neemt het over na {from}', team_status_running:'Aan het werk',
      team_status_done:'Klaar', team_status_failed:'Niet afgerond', team_status_stopped:'Gestopt', team_status_last_seen:'Laatst gezien: aan het werk',
      team_count_running:'{n} aan het werk', team_count_queued:'{n} wacht', team_count_done:'{n} klaar', team_count_failed:'{n} niet afgerond', open_work:'Bekijk het werk van {name}',
    },
    en:{
      team_result_ready:'Result received', team_coordinator:'Coordinated by {name}',
      steps:'Work steps', running:'Running', done:'Done', failed:'Failed', stopped:'Stopped', details:'Details',
      last_seen:'Last seen: running', queued:'Queued', subagent:'Helper', subagents:'Teamwork',
      tools_one:'1 step', tools_many:'{n} steps', subagents_title:'Teamwork', subagents_empty:'No activity yet',
      subagents_more:'Show all steps', step_more:'{n} earlier steps not kept',
      processed:'Processed', processed_in:'Processed in {d}', working:'Working', now:'now', open_thread:'Open the full conversation',
      error_title:'Something went wrong', error_hint:'Please try again. If it keeps happening, let support know.',
      handoff_running:'{from} is handing this to {to}…', handoff_asked:'{from} asked {to}',
      handoff_takeover:'{to} takes over next in this chat', handoff_list_running:'{from} is checking who can help…',
      handoff_list:'{from} checked who can help', handoff_join:'{from} suggests adding {to} to this chat',
      handoff_not_available:'Not handed over: {to} is not available to you', handoff_limit:'Maximum of four handoffs reached',
      handoff_failed:'Not handed over to {to}', handoff_view_task:'View the task', another_bot:'another bot', and:'and',
      team_status_queued:'Waiting for its turn', team_status_queued_handoff:'Takes over after {from}', team_status_running:'Working on it',
      team_status_done:'Done', team_status_failed:'Did not finish', team_status_stopped:'Stopped', team_status_last_seen:'Last seen: working',
      team_count_running:'{n} working', team_count_queued:'{n} waiting', team_count_done:'{n} done', team_count_failed:'{n} did not finish', open_work:'See the work of {name}',
    },
  };
  function text(key, vars){
    const table=COPY[lang()]||COPY.en;
    let out=table[key]!=null?table[key]:(COPY.en[key]||key);
    // One pass, so a bot name that happens to contain "{to}" is never re-expanded.
    if(vars) out=out.replace(/\{(\w+)\}/g,(m,k)=>Object.prototype.hasOwnProperty.call(vars,k)?String(vars[k]):m);
    return out;
  }

  // ── Families: emoji plus title per state, in Dutch and English ──
  // [emoji, nl running, nl done, nl failed, en running, en done, en failed]
  const F={
    shell:     ['💻','Opdracht wordt uitgevoerd','Opdracht uitgevoerd','Opdracht mislukt','Running a command','Ran a command','Command failed'],
    read:      ['📄','Bestand lezen','Bestand gelezen','Bestand lezen mislukt','Reading a file','Read a file','Could not read a file'],
    write:     ['✏️','Bestand aanpassen','Bestand aangepast','Aanpassen mislukt','Editing a file','Edited a file','Edit failed'],
    search:    ['🔍','Zoeken in bestanden','Gezocht in bestanden','Zoeken mislukt','Searching files','Searched files','Search failed'],
    list:      ['🗂️','Map bekijken','Map bekeken','Map bekijken mislukt','Listing files','Listed files','Listing failed'],
    web:       ['🌐','Op het web zoeken','Op het web gezocht','Webzoektocht mislukt','Searching the web','Searched the web','Web search failed'],
    browser:   ['🧭','Browser bezig','Browser gebruikt','Browserstap mislukt','Using the browser','Used the browser','Browser step failed'],
    delegate:  ['🤝','Hulp inschakelen','Hulp ingeschakeld','Hulp inschakelen mislukt','Bringing in help','Brought in help','Could not bring in help'],
    subagent:  ['👥','Collega werkt','Collega klaar','Collega mislukt','Helper working','Helper finished','Helper failed'],
    handoff:   ['↪','Doorgeven','Doorgegeven','Niet doorgegeven','Handing over','Handed over','Not handed over'],
    opencode:  ['🧑‍💻','Programmeerklus loopt','Programmeerklus klaar','Programmeerklus mislukt','Coding job running','Coding job done','Coding job failed'],
    mail:      ['✉️','Mail bezig','Mail afgehandeld','Mailactie mislukt','Working on mail','Mail handled','Mail action failed'],
    calendar:  ['📅','Agenda bekijken','Agenda bekeken','Agenda-actie mislukt','Checking the calendar','Checked the calendar','Calendar action failed'],
    drive:     ['📁','Documenten openen','Documenten bekeken','Documentactie mislukt','Opening documents','Checked documents','Document action failed'],
    notion:    ['📝','Notion bekijken','Notion gebruikt','Notion-actie mislukt','Working in Notion','Used Notion','Notion action failed'],
    crm:       ['📇','Klantgegevens bekijken','Klantgegevens bekeken','Klantgegevens niet gelukt','Checking customer data','Checked customer data','Customer data failed'],
    memory:    ['🧠','Geheugen bijwerken','Geheugen bijgewerkt','Geheugen bijwerken mislukt','Updating memory','Updated memory','Memory update failed'],
    skill:     ['🧩','Werkwijze ophalen','Werkwijze gebruikt','Werkwijze ophalen mislukt','Loading a playbook','Used a playbook','Playbook failed'],
    process:   ['⏱️','Taak op de achtergrond','Achtergrondtaak bekeken','Achtergrondtaak mislukt','Background task','Checked a background task','Background task failed'],
    code:      ['🐍','Code uitvoeren','Code uitgevoerd','Code mislukt','Running code','Ran code','Code failed'],
    todo:      ['✅','Takenlijst bijwerken','Takenlijst bijgewerkt','Takenlijst mislukt','Updating the to-do list','Updated the to-do list','To-do update failed'],
    image:     ['🖼️','Afbeelding verwerken','Afbeelding verwerkt','Afbeelding mislukt','Working on an image','Image done','Image failed'],
    vision:    ['👁️','Afbeelding bekijken','Afbeelding bekeken','Afbeelding bekijken mislukt','Looking at an image','Looked at an image','Image check failed'],
    schedule:  ['⏰','Planning bijwerken','Planning bijgewerkt','Planning mislukt','Updating a schedule','Updated a schedule','Schedule failed'],
    message:   ['💬','Bericht versturen','Bericht verstuurd','Bericht mislukt','Sending a message','Sent a message','Message failed'],
    clarify:   ['❓','Vraag aan jou','Vraag gesteld','Vraag mislukt','Asking you','Asked you','Question failed'],
    voice:     ['🔊','Spraak maken','Spraak gemaakt','Spraak mislukt','Making speech','Made speech','Speech failed'],
    tools:     ['🧰','Mogelijkheden bekijken','Mogelijkheden bekeken','Mogelijkheden bekijken mislukt','Looking up options','Looked up options','Lookup failed'],
    unknown:   ['🔧','Bezig met een stap','Stap uitgevoerd','Stap mislukt','Working on a step','Step done','Step failed'],
  };

  function norm(name){ return String(name||'').toLowerCase(); }
  function mcpParts(name){
    const raw=String(name||'');
    if(raw.startsWith('mcp__')){ const p=raw.split('__').filter(Boolean); return {server:p[1]||'',tool:p.slice(2).join('_')}; }
    if(raw.startsWith('mcp.')){ const p=raw.split('.').filter(Boolean); return {server:p[1]||'',tool:p.slice(2).join('_')}; }
    return null;
  }

  function family(tc){
    const raw=norm(tc&&tc.name);
    const mcp=mcpParts(tc&&tc.name);
    const n=mcp?norm(mcp.server+'_'+mcp.tool):raw;
    if(raw==='subagent_progress') return 'subagent';
    if(raw==='delegate_to_bot') return 'handoff';
    if(raw==='delegate_task') return 'delegate';
    if(raw.includes('opencode')) return 'opencode';
    if(/gmail|(^|_)mail|email|outlook|inbox/.test(n)) return 'mail';
    if(/calendar|agenda|meet(ing)?s?\b/.test(n)) return 'calendar';
    if(/drive|docs|sheets|slides|onedrive|sharepoint|dropbox/.test(n)) return 'drive';
    if(/notion|obsidian/.test(n)) return 'notion';
    if(/attio|hubspot|crm|lemlist|productive|apollo/.test(n)) return 'crm';
    if(raw.startsWith('browser')||/(^|_)browser|playwright|chrome/.test(n)) return 'browser';
    if(raw==='execute_code'||/python|execute_code|run_code/.test(raw)) return 'code';
    if(raw==='process'||raw.startsWith('process_')) return 'process';
    if(raw==='todo'||raw.startsWith('todo')) return 'todo';
    if(raw.includes('memory')||/mnemo|memory/.test(n)) return 'memory';
    if(raw.includes('skill')) return 'skill';
    if(raw==='vision_analyze'||raw.includes('vision')||/(?:^|_)(view|inspect|analyze|read|open)_images?$/.test(raw)) return 'vision';
    if(/image|photo|picture|gpt_image|krea/.test(n)) return 'image';
    if(raw==='cronjob'||raw.includes('cron')||raw.includes('schedule')) return 'schedule';
    if(raw==='send_message'||/whatsapp|chat_send|send_message|slack/.test(n)) return 'message';
    if(raw==='clarify') return 'clarify';
    if(raw==='text_to_speech'||raw.includes('tts')) return 'voice';
    if(raw==='tool_describe'||raw==='tool_call'||raw==='tool_search') return 'tools';
    if(/^(exec_command|run_command|command|commands|exec|cmd|run_terminal_cmd)$/.test(raw)||raw==='terminal'||raw.includes('shell')||raw.includes('terminal')||raw==='bash') return 'shell';
    if(raw==='read_file'||raw==='view_file'||raw==='file_read') return 'read';
    if(raw==='write_file'||raw==='patch'||raw==='edit_file'||raw.includes('write')||raw.includes('patch')||raw.includes('edit')) return 'write';
    if(raw==='search_files'||raw.includes('grep')||raw==='find_files') return 'search';
    if(raw==='list_files'||raw==='list_directory'||raw==='ls') return 'list';
    if(/web_search|web_extract|fetch|search_web|websearch|scrape|crawl|firecrawl/.test(n)||raw.startsWith('web')) return 'web';
    if(raw.includes('search')) return 'search';
    if(raw.includes('read')||raw.includes('view')) return 'read';
    return 'unknown';
  }

  // ── Targets: short, human, never a full command or path ──
  function clip(value, max){
    const s=String(value||'').replace(/\s+/g,' ').trim();
    const m=max||64;
    return s.length>m?s.slice(0,m-1).trimEnd()+'…':s;
  }
  function basename(value){
    const s=String(value||'').trim().replace(/[\\/]+$/,'');
    if(!s) return '';
    return s.split(/[\\/]+/).pop()||s;
  }
  function host(value){
    const s=String(value||'').trim();
    try{ return new URL(s).hostname.replace(/^www\./,''); }catch(_){}
    const m=s.match(/^(?:[a-z]+:\/\/)?([^\/\s?#]+)/i);
    return m?m[1].replace(/^www\./,''):'';
  }
  function words(value){
    return String(value||'').replace(/^(mcp__|mcp\.)/,'').replace(/[_.\-]+/g,' ').replace(/\s+/g,' ').trim();
  }
  function args(tc){ return (tc&&tc.args&&typeof tc.args==='object')?tc.args:{}; }
  function firstString(a, keys){
    for(const k of keys){ const v=a[k]; if(typeof v==='string'&&v.trim()) return v; }
    return '';
  }

  // Plain-language summary of a shell command. Recognises the commands people
  // run every day; anything else is described by the program name only.
  const SHELL_RULES=[
    [/(^|\s)(pytest|python3? -m pytest|npm (run )?test|pnpm test|yarn test|go test|cargo test|jest|vitest)\b/i,{nl:'Tests gedraaid',en:'Ran tests'}],
    [/(^|\s)(eslint|ruff|flake8|npm run lint|pnpm lint|prettier)\b/i,{nl:'Code gecontroleerd',en:'Checked code style'}],
    [/(^|\s)git\s+(status|diff)\b/i,{nl:'Wijzigingen in Git bekeken',en:'Checked Git changes'}],
    [/(^|\s)git\s+log\b/i,{nl:'Git-geschiedenis bekeken',en:'Checked Git history'}],
    [/(^|\s)git\s+commit\b/i,{nl:'Wijzigingen vastgelegd in Git',en:'Committed changes'}],
    [/(^|\s)git\s+(push|pull|fetch|clone)\b/i,{nl:'Git gesynchroniseerd',en:'Synced with Git'}],
    [/(^|\s)git\b/i,{nl:'Git gebruikt',en:'Used Git'}],
    [/(^|\s)(npm|pnpm|yarn)\s+(install|ci|add)\b|(^|\s)pip3? install\b|(^|\s)uv (pip|add|sync)\b/i,{nl:'Pakketten geïnstalleerd',en:'Installed packages'}],
    [/(^|\s)(npm|pnpm|yarn)\s+run\s+build\b|(^|\s)make\b/i,{nl:'Project gebouwd',en:'Built the project'}],
    [/(^|\s)(curl|wget|http)\b/i,{nl:'Webadres opgevraagd',en:'Called a web address'}],
    [/(^|\s)(systemctl|service|journalctl)\b/i,{nl:'Service bekeken',en:'Checked a service'}],
    [/(^|\s)docker\b/i,{nl:'Docker gebruikt',en:'Used Docker'}],
    [/(^|\s)(ssh|scp|rsync)\b/i,{nl:'Op een andere machine gewerkt',en:'Worked on another machine'}],
    [/(^|\s)(ps|pgrep|top|htop|lsof|kill|pkill)\b/i,{nl:'Processen bekeken',en:'Checked processes'}],
    [/(^|\s)(ls|tree|find|du|df|stat)\b/i,{nl:'Mappen bekeken',en:'Looked at folders'}],
    [/(^|\s)(cat|head|tail|less|sed -n|wc)\b/i,{nl:'Bestand bekeken',en:'Looked at a file'}],
    [/(^|\s)(grep|rg|ag)\b/i,{nl:'Gezocht in bestanden',en:'Searched files'}],
    [/(^|\s)(mkdir|cp|mv|rm|touch|chmod|ln)\b/i,{nl:'Bestanden geordend',en:'Organised files'}],
    [/(^|\s)(python3?|node|deno|bun|ruby|php)\b/i,{nl:'Script gedraaid',en:'Ran a script'}],
    [/(^|\s)(sleep|wait)\b/i,{nl:'Even gewacht',en:'Waited a moment'}],
  ];
  function shellSummary(tc){
    const a=args(tc);
    const cmd=firstString(a,['command','cmd','script'])||String(tc&&tc.command||'');
    if(!cmd) return '';
    const worker=typeof root._delegatedWorkerName==='function'?root._delegatedWorkerName(tc):'';
    const l=lang();
    if(worker) return (l==='nl'?'Werk uitbesteed aan ':'Handed work to ')+worker;
    for(const [re,label] of SHELL_RULES){ if(re.test(cmd)) return label[l]||label.en; }
    const prog=basename(String(cmd).trim().replace(/^(sudo|env|time|nohup)\s+/,'').split(/\s+/)[0]||'');
    // Program names mean nothing to most users: no target then.
    return '';
  }

  // API verbs ("list_events", "search_threads") as one plain word, or nothing.
  const VERBS=[[/search|find|query|lookup/,'Gezocht','Searched'],[/list|get_all|browse/,'Overzicht bekeken','Listed'],
    [/get|read|fetch|retrieve|download|view|show/,'Bekeken','Looked up'],[/create|add|insert|new|upload/,'Aangemaakt','Created'],
    [/update|patch|edit|modify|move|rename|label/,'Bijgewerkt','Updated'],[/delete|remove|trash|archive/,'Verwijderd','Removed'],
    [/send|reply|forward|post/,'Verstuurd','Sent'],[/draft/,'Concept gemaakt','Drafted'],[/schedule|book/,'Ingepland','Scheduled']];
  function plainVerb(word){
    const w=String(word||'').toLowerCase();
    const hit=VERBS.find(([re])=>re.test(w));
    return hit?hit[lang()==='nl'?1:2]:'';
  }

  function target(tc, fam){
    const a=args(tc);
    const l=lang();
    switch(fam){
      case 'shell': return shellSummary(tc);
      case 'read': case 'write': {
        const p=firstString(a,['path','file_path','file','target','filename']);
        return p?clip(basename(p),48):'';
      }
      case 'search': {
        const q=firstString(a,['pattern','query','regex','name']);
        return q?'"'+clip(q,40)+'"':'';
      }
      case 'list': { const p=firstString(a,['path','dir','directory']); return p?clip(basename(p),40):''; }
      case 'web': {
        const u=firstString(a,['url','uri']);
        if(u) return host(u);
        if(Array.isArray(a.urls)&&a.urls.length) return host(a.urls[0])+(a.urls.length>1?' +'+(a.urls.length-1):'');
        const q=firstString(a,['query','q','search']);
        return q?'"'+clip(q,48)+'"':'';
      }
      case 'browser': {
        const u=firstString(a,['url']);
        if(u) return host(u);
        const action=String(tc&&tc.name||'').replace(/^browser_?/i,'');
        const map={navigate:['Pagina geopend','Opened a page'],click:['Geklikt','Clicked'],type:['Tekst getypt','Typed text'],snapshot:['Pagina bekeken','Looked at the page'],screenshot:['Schermafbeelding gemaakt','Took a screenshot'],scroll:['Gescrold','Scrolled'],back:['Terug gegaan','Went back'],press:['Toets ingedrukt','Pressed a key']};
        const hit=Object.keys(map).find(k=>action.toLowerCase().includes(k));
        return hit?map[hit][l==='nl'?0:1]:'';
      }
      case 'delegate': {
        let n=0;
        if(Array.isArray(a.tasks)) n=a.tasks.length;
        else if(typeof a.tasks==='string'){ const m=a.tasks.match(/['"]goal['"]\s*:/g); n=m?m.length:0; }
        if(!n&&(a.goal||a.task)) n=1;
        if(a.action==='steer') return l==='nl'?'Bijsturing gestuurd':'Sent guidance';
        if(a.action==='stop') return l==='nl'?'Collega gestopt':'Stopped a helper';
        if(a.action==='list') return l==='nl'?'Collega\'s bekeken':'Checked helpers';
        return n?(n===1?(l==='nl'?'1 collega':'1 helper'):(l==='nl'?n+' collega\'s':n+' helpers')):'';
      }
      case 'subagent': {
        const idx=Number(a.task_index)||0, cnt=Number(a.task_count)||0;
        const who=cnt>1?`${idx+1}/${cnt}`:'';
        const task=clip(a.task||tc.preview||'',72);
        return [who,task].filter(Boolean).join(': ');
      }
      case 'handoff': { const h=handoffInfo(tc); return h.kind==='queued'?clip(h.task,72):''; }
      case 'opencode': return clip(firstString(a,['title','task','goal','prompt']),56);
      case 'skill': return '';
      case 'memory': {
        const act=String(a.action||'').toLowerCase();
        if(act==='add'||act==='replace') return l==='nl'?'Opgeslagen':'Saved';
        if(act==='remove') return l==='nl'?'Verwijderd':'Removed';
        return '';
      }
      case 'process': return plainVerb(a.action||'');
      case 'schedule': return clip(firstString(a,['name','schedule']),40);
      case 'mail': case 'calendar': case 'drive': case 'notion': case 'crm': case 'tools': case 'unknown': {
        const mcp=mcpParts(tc&&tc.name);
        return plainVerb(mcp?(mcp.tool||''):(tc&&tc.name||''));
      }
      default: return '';
    }
  }

  function state(tc){
    if(tc&&tc.is_error) return 'failed';
    if(tc&&tc.name==='subagent_progress'){
      const s=String(args(tc).status||'');
      if(s==='failed') return 'failed';
      if(s==='cancelled') return 'stopped';
      if(s==='completed') return 'done';
      if(tc.done===true) return 'last_seen';
      return s==='queued'?'queued':'running';
    }
    return tc&&tc.done===false?'running':'done';
  }

  function describe(tc){
    const fam=family(tc);
    const row=F[fam]||F.unknown;
    const st=state(tc);
    const nl=lang()==='nl';
    const titleIdx=st==='failed'?3:(st==='running'||st==='queued'||st==='last_seen'?1:2);
    let title=row[titleIdx+(nl?0:3)];
    if(fam==='subagent'&&st==='stopped') title=nl?'Collega gestopt':'Helper stopped';
    const mcp=mcpParts(tc&&tc.name);
    const out={
      family:fam, emoji:row[0], title, target:target(tc,fam), state:st,
      duration:duration(tc), source:mcp?words(mcp.server):'',
    };
    // Only the tool identifier describes the operation. Never use a matching
    // word from an email, a path or a query as evidence of a search.
    const app=root.SynthPulseConnectorIcons?.forTool(tc);
    if(app){
      const action=norm(tc.name==='tool_call'?args(tc).name:tc.name);
      if(/(?:^|[_.-])(?:search|find|query)(?:[_.-]|$)/.test(action) && app.key!=='google-search-console'){
        const titles=nl
          ? ['Zoeken in '+app.name, app.name+' doorzocht', 'Zoeken in '+app.name+' mislukt']
          : ['Searching '+app.name, 'Searched '+app.name, 'Search in '+app.name+' failed'];
        out.title=titles[titleIdx-1];
        out.target='';
      }else if(['calendar','mail','drive','tools','shell'].includes(fam)){
        out.target=app.name;
      }
    }
    if(fam==='handoff'){
      const h=handoffInfo(tc);
      out.title=h.sentence;
      out.state=h.kind==='error'?'failed':st;
      out.handoff=h;
      out.task=h.task;
      out.detailsLabel=text('handoff_view_task');
      out.iconHtml=avatarPairHtml(h.from,h.fromName,h.to,h.toName,h.kind);
    }
    return out;
  }

  function duration(tc){
    if(!tc) return null;
    const d=Number(tc.duration);
    if(Number.isFinite(d)&&d>=0&&tc.duration!==null&&tc.duration!=='') return d;
    if(tc.name==='subagent_progress'){
      const x=Number(args(tc).duration_seconds);
      if(Number.isFinite(x)&&x>=0) return x;
    }
    return null;
  }

  function formatDuration(sec){
    const s=Number(sec);
    if(!Number.isFinite(s)||s<0) return '';
    if(s<1) return '<1s';
    if(s<60) return Math.round(s)+'s';
    const m=Math.floor(s/60), r=Math.round(s%60);
    if(m<60) return r?`${m}m ${r}s`:`${m}m`;
    const h=Math.floor(m/60);
    return `${h}${lang()==='nl'?'u':'h'} ${m%60}m`;
  }

  const STATE_ICON={running:'',queued:'⏳',done:'✅',failed:'⚠️',stopped:'⏹️',last_seen:'🕓'};
  function esc(s){ return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
  // Small status chip: spinner while running, ✅ / ⚠️ when settled, plus duration.
  function statusChipHtml(info){
    const st=info&&info.state||'done';
    const label=text(st==='last_seen'?'last_seen':st);
    const dur=info&&info.duration!=null?formatDuration(info.duration):'';
    const mark=st==='running'?'<span class="sp-spin" aria-hidden="true"></span>':`<span aria-hidden="true">${STATE_ICON[st]||''}</span>`;
    return `<span class="sp-tool-status sp-tool-status-${esc(st)}" title="${esc(label)}">${mark}${dur?`<span class="sp-tool-dur">${esc(dur)}</span>`:''}<span class="sr-only">${esc(label)}</span></span>`;
  }

  // Outer worklog line: "⚙️ Verwerkt in 4s · 11 stappen" / "⚙️ Bezig · 12s · 3 stappen".
  function processedLine(opts){
    const o=opts||{};
    const n=Math.max(0,Number(o.steps)||0);
    const steps=n?(n===1?text('tools_one'):text('tools_many',{n})):'';
    const d=String(o.duration||'').trim();
    const head=o.live?text('working')+(d?' · '+d:''):(d?text('processed_in',{d}):text('processed'));
    return head+(steps?' · '+steps:'');
  }

  // One-line group summary: "🛠️ Werkstappen (12)" plus "💻 5 · 📄 3 · ⚠️ 1".
  const ORDER=['handoff','subagent','delegate','opencode','shell','read','write','search','list','web','browser','mail','calendar','drive','notion','crm','code','process','todo','memory','skill','image','vision','schedule','message','clarify','voice','tools','unknown'];
  function groupSummary(items){
    const list=Array.from(items||[]).filter(Boolean);
    const counts=Object.create(null);
    let failed=0, running=0, current=null;
    for(const it of list){
      const fam=it.family||family(it);
      const st=it.state||state(it);
      counts[fam]=(counts[fam]||0)+1;
      if(st==='failed') failed++;
      if(st==='running'||st==='queued'){ running++; current=it; }
    }
    const parts=ORDER.filter(f=>counts[f]).map(f=>`${(F[f]||F.unknown)[0]} ${counts[f]}`);
    if(failed) parts.push(`⚠️ ${failed}`);
    const head=`🛠️ ${text('steps')} (${list.length})`;
    const now=current&&current.title?`${text('now')}: ${(F[current.family]||F.unknown)[0]} ${current.title}${current.target?' '+current.target:''}`:'';
    return {
      title:`${text('steps')} (${list.length})`,
      parts, failed, running, count:list.length, current:now,
      text:now?`${head} · ${now}`:`${head}${parts.length?' · '+parts.join(' · '):''}`,
    };
  }

  // Plain-language card for assistant error replies ("**Label:** message").
  // Only known error labels qualify, so normal answers are never restyled.
  const ERRORS={
    'error':['⚠️','alert',['Er ging iets mis','Something went wrong'],['Probeer het opnieuw. Blijft dit gebeuren, geef het dan door aan support.','Please try again. If it keeps happening, let support know.']],
    'gateway request failed':['🔌','alert',['SynthPulse kon de AI niet bereiken','SynthPulse could not reach the AI'],['Probeer het zo opnieuw. Blijft dit gebeuren, geef het dan door aan support.','Try again in a moment. If it keeps happening, let support know.']],
    'gateway authentication failed':['🔑','alert',['De verbinding met de AI is niet goed ingesteld','The connection to the AI is not set up correctly'],['Dit moet een beheerder oplossen. Geef het door aan support.','An administrator needs to fix this. Please let support know.']],
    'service unavailable':['🌩️','alert',['De AI-dienst is even niet bereikbaar','The AI service is not available right now'],['Probeer het over een paar minuten opnieuw.','Please try again in a few minutes.']],
    'service busy':['🌩️','alert',['De AI-dienst is het even te druk','The AI service is busy right now'],['Probeer het over een minuut opnieuw.','Please try again in a minute.']],
    'no response from provider':['🌩️','alert',['De AI gaf geen antwoord','The AI did not answer'],['Probeer het opnieuw.','Please try again.']],
    'provider safety block':['🛡️','alert',['De AI-aanbieder heeft dit antwoord gestopt','The AI provider stopped this reply'],['De aanbieder heeft een veiligheidsregel toegepast. Je gesprek is bewaard.','The provider applied a safety rule. Your conversation has been saved.']],
    'rate limit reached':['⏳','alert',['Even te veel verzoeken tegelijk','Too many requests at once'],['Wacht een minuut en probeer het opnieuw.','Wait a minute and try again.']],
    'out of credits':['💳','alert',['Het AI-tegoed is op','The AI credit has run out'],['Geef het door aan een beheerder.','Please let an administrator know.']],
    'model not found':['🧭','alert',['Dit AI-model is niet beschikbaar','This AI model is not available'],['Kies een ander model onder het tekstvak.','Pick another model below the message box.']],
    'provider mismatch':['🧭','alert',['Dit AI-model past niet bij de gekozen dienst','This AI model does not match the chosen service'],['Kies een ander model onder het tekstvak.','Pick another model below the message box.']],
    'context compression exhausted':['📚','alert',['Dit gesprek is te lang geworden','This conversation has become too long'],['Begin een nieuw gesprek en verwijs naar dit gesprek.','Start a new chat and refer back to this one.']],
    'tool iteration limit reached':['🛑','info',['Maximaal aantal werkstappen bereikt','Maximum number of work steps reached'],['Vraag de bot om verder te gaan.','Ask the bot to continue.']],
    'response interrupted':['⏸️','info',['Antwoord onderbroken','Reply interrupted'],['Stuur je bericht opnieuw om verder te gaan.','Send your message again to continue.']],
    'task cancelled':['⏹️','info',['Gestopt','Stopped'],['Je hebt deze taak gestopt.','You stopped this task.']],
  };
  function errorCard(label){
    const hit=ERRORS[String(label||'').trim().toLowerCase()];
    if(!hit) return null;
    const i=lang()==='nl'?0:1;
    return {emoji:hit[0],tone:hit[1],title:hit[2][i],hint:hit[3][i]};
  }


  // ── Bot teamwork (delegate_to_bot, specialists, handoffs) ──
  // Display only. Names come from the signed-in person's bot catalog
  // (static/chat-bots.js), then from the bot name the server stamped on a
  // message, and only then from a readable form of the profile name. Profile
  // names never appear as visible text when a title is known.
  const BOT_ID=/^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/;
  function session(){ try{ return (typeof S!=='undefined')?S:root.S; }catch(_){ return root.S; } }
  let titleCache={src:null,len:-1,map:null};
  function titlesFromMessages(){
    const st=session();
    const list=st&&Array.isArray(st.messages)?st.messages:null;
    if(!list) return null;
    if(titleCache.src!==list||titleCache.len!==list.length){
      const map=Object.create(null);
      for(const m of list){
        if(m&&m.role==='assistant'&&typeof m.bot_profile==='string'&&typeof m.bot_name==='string'){
          const name=m.bot_name.trim();
          if(name&&name!==m.bot_profile) map[m.bot_profile]=name;
        }
      }
      titleCache={src:list,len:list.length,map};
    }
    return titleCache.map;
  }
  function catalogInfo(id){
    try{
      const gr=root.groupRouting;
      if(gr&&typeof gr.botInfo==='function') return gr.botInfo(id)||null;
    }catch(_){}
    return null;
  }
  function humanize(id){
    const raw=String(id||'').trim();
    if(!raw) return text('another_bot');
    if(raw==='default'&&typeof root.spProfileLabel==='function'){ try{ return String(root.spProfileLabel(raw)); }catch(_){} }
    // Never show a technical profile id: an unknown bot is just "another bot".
    return text('another_bot');
  }
  // Set when a name was guessed before the catalog arrived, so the chat can
  // repaint once with the real names (static/subagent-threads.js).
  let pendingNames=false;
  function catalogLoaded(){
    try{ const gr=root.groupRouting; return !!(gr&&typeof gr.catalogReady==='function'&&gr.catalogReady()); }catch(_){ return false; }
  }
  function botName(id, hint){
    const key=String(id||'').trim();
    const info=key?catalogInfo(key):null;
    if(info&&info.title) return String(info.title);
    if(key&&!info&&!catalogLoaded()) pendingNames=true;
    const h=String(hint||'').trim();
    if(h&&h!==key) return h;
    const map=key?titlesFromMessages():null;
    if(map&&map[key]) return map[key];
    return humanize(key);
  }
  function botAvatarUrl(id){
    const key=String(id||'').trim();
    if(!BOT_ID.test(key)) return '';
    const info=catalogInfo(key);
    // A known profile without a photo keeps its initial; no request needed.
    if(info&&info.known) return String(info.avatar_url||'').startsWith('/api/profile/avatar?')?info.avatar_url:'';
    return '/api/profile/avatar?profile='+encodeURIComponent(key);
  }
  function avatarHtml(id, name, extra){
    const label=String(name||botName(id));
    const initial=(label.trim().charAt(0)||'?').toUpperCase();
    const url=botAvatarUrl(id);
    const cls='sp-bot-avatar'+(extra?' '+extra:'');
    return `<span class="${esc(cls)}" aria-hidden="true"><span class="sp-bot-avatar-initial">${esc(initial)}</span>${url?`<img src="${esc(url)}" alt="" loading="lazy" decoding="async" onerror="this.remove()">`:''}</span>`;
  }
  function avatarPairHtml(from, fromName, to, toName, kind){
    const lead=avatarHtml(from,fromName,'sp-bot-avatar-from');
    if(kind==='list'||kind==='list_running') return `<span class="sp-handoff-avatars">${lead}</span>`;
    return `<span class="sp-handoff-avatars">${lead}<span class="sp-handoff-arrow" aria-hidden="true">↪</span>${avatarHtml(to,toName,'sp-bot-avatar-to')}</span>`;
  }
  function joinNames(names){
    const list=Array.from(names||[]).map(n=>String(n||'').trim()).filter(Boolean);
    if(list.length<2) return list[0]||'';
    return list.slice(0,-1).join(', ')+' '+text('and')+' '+list[list.length-1];
  }
  function capitalize(value){ const s=String(value||''); return s.charAt(0).toUpperCase()+s.slice(1); }
  // The bot that made the tool call: the stamped speaker of its message, the
  // bot working on the live turn, or the conversation's own bot.
  function speakerOf(tc){
    if(tc&&typeof tc.bot_profile==='string'&&tc.bot_profile) return {id:tc.bot_profile,name:tc.bot_name||''};
    const st=session();
    const idx=Number(tc&&tc.assistant_msg_idx);
    const list=st&&Array.isArray(st.messages)?st.messages:[];
    if(Number.isInteger(idx)&&idx>=0&&idx<list.length){
      const m=list[idx];
      if(m&&typeof m.bot_profile==='string'&&m.bot_profile) return {id:m.bot_profile,name:m.bot_name||''};
    }
    const sid=st&&st.session&&st.session.session_id;
    try{
      const w=sid&&root.groupRouting&&typeof root.groupRouting.workingState==='function'?root.groupRouting.workingState(sid):null;
      if(w&&w.bot) return {id:w.bot,name:''};
    }catch(_){}
    const own=String((st&&st.session&&st.session.profile)||(st&&st.activeProfile)||'');
    return {id:own,name:''};
  }
  function parseResult(tc){
    const raw=tc&&(tc.result!==undefined&&tc.result!==null?tc.result:tc.snippet);
    if(raw&&typeof raw==='object') return raw;
    const s=String(raw||'').trim();
    if(!s||s.charAt(0)!=='{') return null;
    try{ const v=JSON.parse(s); return v&&typeof v==='object'?v:null; }catch(_){}
    // A shortened result keeps its leading fields; recover only the error text.
    const m=s.match(/^\{\s*"error"\s*:\s*"((?:[^"\\]|\\.)*)/);
    return m?{error:m[1]}:null;
  }
  function handoffError(message, toName){
    const msg=String(message||'');
    if(/four handoffs|chain is too deep/i.test(msg)) return text('handoff_limit');
    if(/delegating bot was revoked|originating authority changed/i.test(msg)) return text('handoff_failed',{to:toName});
    if(/authorized bot|not available|revoked|no longer in this conversation/i.test(msg)) return text('handoff_not_available',{to:toName});
    return text('handoff_failed',{to:toName});
  }
  function handoffInfo(tc){
    const a=args(tc);
    const action=['list','request_join'].includes(a.action)?a.action:'delegate';
    const mode=a.mode==='handoff'?'handoff':'background';
    const res=parseResult(tc);
    const sp=speakerOf(tc);
    const to=String(a.bot||(res&&typeof res.bot==='string'?res.bot:'')||'');
    const fromName=botName(sp.id,sp.name), toName=botName(to);
    const running=!!(tc&&tc.done===false);
    const task=typeof a.task==='string'?a.task.replace(/\s+/g,' ').trim():'';
    let kind, sentence;
    if(running){
      kind=action==='list'?'list_running':'running';
      sentence=action==='list'?text('handoff_list_running',{from:fromName}):text('handoff_running',{from:fromName,to:toName});
    }else if((res&&typeof res.error==='string')||(tc&&tc.is_error)){
      kind='error';
      sentence=handoffError(res&&res.error,toName);
    }else if(action==='list'){
      kind='list'; sentence=text('handoff_list',{from:fromName});
    }else if(action==='request_join'){
      kind='join'; sentence=text('handoff_join',{from:fromName,to:toName});
    }else if(mode==='handoff'){
      kind='handoff'; sentence=text('handoff_takeover',{to:toName});
    }else{
      kind='queued'; sentence=text('handoff_asked',{from:fromName,to:toName});
    }
    return {kind, action, mode, from:sp.id, fromName, to, toName, task, sentence:capitalize(sentence)};
  }
  // One calm line inside the asking bot's turn: both avatars, one sentence,
  // the task behind "Bekijk de opdracht". Plain text only.
  function handoffLineHtml(tc){
    const h=handoffInfo(tc);
    const short=h.kind==='queued'&&h.task?': '+clip(h.task,72):'';
    const line=`${avatarPairHtml(h.from,h.fromName,h.to,h.toName,h.kind)}<span class="sp-handoff-text">${esc(h.sentence+short)}</span>`;
    const tip=h.to?` title="${esc(h.fromName&&h.toName?h.fromName+' ↪ '+h.toName:'')}"`:'';
    if(!h.task) return `<div class="sp-handoff-line" data-kind="${esc(h.kind)}"${tip}><div class="sp-handoff-summary">${line}</div></div>`;
    return `<details class="sp-handoff-line" data-kind="${esc(h.kind)}"${tip}><summary class="sp-handoff-summary">${line}<span class="sp-handoff-more">${esc(text('handoff_view_task'))}</span></summary><div class="sp-handoff-brief">${esc(h.task)}</div></details>`;
  }
  // Helpers credited on a reply: only the structured bot_delegation result
  // records directly before it, never anything inferred from text.
  function assistedBy(messages, idx){
    const list=Array.isArray(messages)?messages:[];
    const seen=[];
    for(let i=Number(idx)-1;i>=0;i--){
      const m=list[i];
      const d=m&&m.role==='user'&&m.bot_delegation;
      if(!d||d.result!==true) break;
      const contributors=Array.isArray(d.contributors)?d.contributors:[d.from];
      for(const from of contributors.slice().reverse()){
        if(typeof from==='string'&&BOT_ID.test(from)&&!seen.includes(from)) seen.unshift(from);
      }
    }
    return seen;
  }
  function takePendingNames(){ const was=pendingNames; pendingNames=false; return was; }
  const bots={takePendingNames, name:botName, avatarUrl:botAvatarUrl, avatarHtml, joinNames, assistedBy, handoffInfo, handoffLineHtml, speakerOf};

  const api={bots,lang,errorCard,processedLine,setLanguage:v=>{forced=(v==='nl'||v==='en')?v:null;},text,family,describe,state,target,shellSummary,formatDuration,statusChipHtml,groupSummary,emojiFor:fam=>(F[fam]||F.unknown)[0],FAMILIES:Object.keys(F)};
  if(typeof module!=='undefined'&&module.exports) module.exports=api;
  root.SynPulseFriendlyTools=api;
})(typeof window!=='undefined'?window:globalThis);
