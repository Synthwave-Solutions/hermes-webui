'use strict'
// A fictional workday. All user input stays in memory in this document.
let english = (navigator.language || '').toLowerCase().startsWith('en')
const t = (nl, en) => english ? en : nl
const $ = selector => document.querySelector(selector)
const escapeText = text => String(text).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
const icons = [
  'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  'M21 12a9 9 0 1 1-9-9 M12 7a5 5 0 1 0 5 5 M12 12l8-8',
  'M3 4h18v13H9l-6 4z M8 10h8',
  'M3 4h18v16H3z M7 9l2 2 3-4 M14 10h3 M7 15h10'
]
const tabs = () => [t('Vandaag','Today'), 'Scouts', t('Assistent','Assistant'), 'Playbooks']
function scouts() {
  return [
    {
      name:'Sales Scout', title:t('Mila wil een proefopstelling','Mila wants a prototype'),
      summary:state.planned ? t('Je demonstratie van twee lampen voor de 24 werkplekken van Studio Vink staat om 14:00 in je agenda.',
        'Your demonstration of two lamps for the 24 desks at Studio Vink is on the calendar at 14:00.') :
        t('Mila van Studio Vink wil 24 bureaulampen voor haar nieuwe kantoor. Ze wil eerst twee modellen vergelijken. Je hebt om 14:00 een halfuur vrij voor een demonstratie.',
        'Mila at Studio Vink needs 24 desk lamps for her new office. She wants to compare two models first. You have 30 minutes free at 14:00 for a demo.'),
      task:t('Bevestig de demo met Mila','Confirm the demo with Mila'),
      contact:'mila@vink.example',
      draft:t('Hoi Mila,\n\nKun je vandaag om 14:00? Ik laat je dan de twee modellen zien voor jullie 24 werkplekken.\n\nGroet, Sam',
        'Hi Mila,\n\nCould we meet at 14:00 today? I can show you both models for your 24 desks.\n\nBest, Sam')
    },
    {
      name:'Project Scout', title:t('De levering komt een dag later','The delivery is a day late'),
      summary:t('De houten voeten voor project Duin komen morgen binnen. Het team kan vandaag alvast de kappen monteren. Bespreek de nieuwe volgorde om 11:00 met Jo.',
        'The wooden bases for project Dune will arrive tomorrow. The team can assemble the shades today. Discuss the new order with Jo at 11:00.'),
      task:t('Stem de planning af met Jo','Review the schedule with Jo'),
      contact:'jo@noordlicht.example',
      draft:t('Hoi Jo,\n\nDe voeten komen morgen. Kunnen we vandaag de kappen monteren? Laten we om 11:00 afstemmen.\n\nSam',
        'Hi Jo,\n\nThe bases arrive tomorrow. Can we assemble the shades today? Let’s check in at 11:00.\n\nSam')
    },
    {
      name:'Service Scout', title:t('Een vraag over dimmers','A question about dimmers'),
      summary:t('Robin vraagt of de nieuwe leeslamp op een bestaande dimmer past. Vraag eerst om het typenummer. Zo kan het serviceteam de juiste combinatie controleren.',
        'Robin wants to use a reading lamp with an existing dimmer. Ask for the model number so the service team can check compatibility.'),
      task:t('Vraag Robin om het typenummer','Ask Robin for the model number'),
      contact:'robin@haven.example',
      draft:t('Hoi Robin,\n\nWelk typenummer staat er op je dimmer? Dan controleren we of deze geschikt is voor je leeslamp.\n\nSam',
        'Hi Robin,\n\nWhat is the model number on your dimmer? We can check whether it works with your reading lamp.\n\nSam')
    }
  ]
}
const meetings = () => [
  ['09:30',t('Dagstart','Daily stand-up'),t('Atelier · 15 min','Workshop · 15 min')],
  ['11:00',t('Project Duin','Project Dune'),'Jo · 30 min'],
  ...(state.planned ? [['14:00',t('Demonstratie voor Mila','Demo for Mila'),'Studio Vink · 30 min']] : []),
  ['16:00',t('Weekplanning','Weekly planning'),t('Teamoverleg · 45 min','Team meeting · 45 min')]
]
function initial() {
  return {page:0, scout:0, tasks:new Set(), steps:new Set(), planned:false,
    draftOpen:false, notes:{}, drafts:{}, messages:[], custom:[], question:'', step:''}
}
let state = initial()
function button(action, label, primary = false) {
  return `<button type="button" data-do="${action}" class="${primary ? 'primary' : ''}">${label}</button>`
}
function agenda() {
  return `<section><h2>${t('Agenda van vandaag','Today’s calendar')}</h2><div class="list">
    ${meetings().map(([time,title,info])=>`<div class="event"><time>${time}</time><div>${title}<small>${info}</small></div></div>`).join('')}
    </div>${state.planned ? `<p class="success">${t('Demo met Mila ingepland','Demo with Mila scheduled')}</p>` :
      button('plan',t('Plan demo om 14:00','Book demo at 14:00'))}</section>`
}
function checklist(values, key) {
  const done = state[key]
  return `<div class="list">${values.map((text,i)=>`<label>
    <input type="checkbox" data-list="${key}" value="${i}" ${done.has(i) ? 'checked' : ''}>
    <span>${escapeText(text)}</span></label>`).join('')}</div>`
}
function overview() {
  const items = scouts()
  return `<div class="grid"><div class="stack">
    <section class="hero"><p class="overline">${t('Ochtendbriefing · 3 Scouts','Morning briefing · 3 Scouts')}</p>
      <h2>${t('Een kans voor 24 werkplekken','An opportunity for 24 desks')}</h2>
      <p>${items[0].summary}</p>
      <div class="actions">${button('brief',t('Open briefings','Open briefings'),true)}
      ${button('ask',t('Bespreek met assistent','Ask the assistant'))}</div>
    </section>
    <section><div class="row"><h2>${t('Mijn taken','My tasks')}</h2><span class="tag">${state.tasks.size} / 3</span></div>
      ${checklist(items.map(item=>item.task),'tasks')}
    </section></div>
    <div class="stack">${agenda()}
      <section><h2>${t('Aan de slag','Get started')}</h2><p>${t('Doorloop de werkinstructie voor een klantdemo.','Follow the customer demo playbook.')}</p>
        ${button('play',t('Open Playbook','Open playbook'))}</section>
    </div></div>`
}
function briefing() {
  const i = state.scout
  const item = scouts()[i]
  const draft = state.notes[i] ?? state.drafts[i] ?? item.draft
  return `<div class="grid"><div class="stack"><section class="hero">
    <div class="row"><span class="overline">${item.name}</span><small>${i+1} / 3</small></div>
    <h2>${item.title}</h2><p>${item.summary}</p>
    <div class="actions">${button('draft',state.drafts[i] !== undefined ? t('Bewerk concept','Edit draft') : t('Maak concept','Create draft'),true)}
      ${button('ask',t('Bespreek','Discuss'))}${button('read',t('Lees voor','Read aloud'))}</div>
    <p id="voice" role="status"></p>
    <div class="row">${button('prev',t('Vorige','Previous'))}${button('next',t('Volgende','Next'))}</div></section>
    ${state.draftOpen ? `<section><h2>${t('Concept aan','Draft to')} ${item.contact}</h2>
        <textarea id="draft" maxlength="4000" aria-label="${t('Concept','Draft')}" spellcheck="false">${escapeText(draft)}</textarea>
        <p>${t('Alleen in deze demo. Er wordt geen e-mail verstuurd.','Only in this demo. No email will be sent.')}</p>
        ${button('save',t('Bewaar concept','Save draft'),true)}</section>` : ''}
    ${!state.draftOpen && state.drafts[i] !== undefined ? `<section role="status"><h2 class="success">${t('Concept bewaard','Draft saved')}</h2><p>${escapeText(state.drafts[i])}</p></section>` : ''}
    </div><section><h2>${t('Alle briefings','All briefings')}</h2><div class="links">
    ${scouts().map((entry,n)=>`<button data-do="scout-${n}" class="link" aria-pressed="${i===n}"><span><small>${entry.name}</small><br>${entry.title}</span>›</button>`).join('')}
    </div></section></div>`
}
function answer(question) {
  const item = scouts()[state.scout]
  if (/agenda|calendar|meeting|afspraak|schedule|planning/i.test(question)) {
    return meetings().map(([time,title])=>time+'  '+title).join('\n')
  }
  if (/taak|taken|task|todo|priorit/i.test(question)) {
    return scouts().filter((_,i)=>!state.tasks.has(i)).map(s=>'• '+s.task).join('\n') || t('Alle taken zijn klaar.','All tasks are complete.')
  }
  if (/mail|concept|draft/i.test(question)) return state.drafts[state.scout] ?? item.draft
  if (/scout|brief|samenvat|summar/i.test(question)) return item.summary
  return t('Ik kan in deze demo je agenda, taken, briefing en mailconcept laten zien.','In this demo I can show your calendar, tasks, briefing and email draft.')
}
function chat() {
  const prompts = [t('Mijn agenda','My calendar'),t('Open taken','Open tasks'),t('Mailconcept','Email draft')]
  return `<div class="grid"><section><div class="row"><h2>Superagent</h2><span class="tag">${t('Simulatie','Simulation')}</span></div>
    <p>${t('Probeer een voorbeeldvraag. Antwoorden komen uit de fictieve werkplek.','Try a sample question. Answers come from this fictional workspace.')}</p>
    <div class="chat" aria-live="polite">${state.messages.map(([q,a])=>`<p class="user">${escapeText(q)}</p><p class="reply">${escapeText(a)}</p>`).join('')}</div>
    <div class="actions">${prompts.map((q,i)=>button('prompt-'+i,q)).join('')}</div>
    <form id="talk"><input id="question" type="text" required maxlength="250" autocomplete="off" spellcheck="false" aria-label="${t('Vraag','Question')}" placeholder="${t('Wat staat er in mijn agenda?', 'What’s on my calendar?')}">
    <button class="primary">${t('Vraag','Ask')}</button></form></section>
    <div class="stack"><section><h2>${scouts()[state.scout].name}</h2><p>${scouts()[state.scout].title}</p>
    ${button('draft',t('Naar concept','Open draft'))}</section>${agenda()}</div></div>`
}
function playbook() {
  const steps = [t('Vergelijk de twee modellen voor Mila.','Compare the two models for Mila.'),
    t('Reserveer een halfuur in de agenda.','Reserve 30 minutes on the calendar.'),
    t('Zet de uitnodiging klaar als concept.','Prepare the invitation as a draft.'), ...state.custom]
  return `<div class="grid"><section><div class="row"><h2>${t('Klantdemo voorbereiden','Prepare a customer demo')}</h2>
    <span class="tag">${state.steps.size} / ${steps.length}</span></div><progress max="${steps.length}" value="${state.steps.size}" aria-label="${t('Voortgang','Progress')}"></progress>
    ${checklist(steps,'steps')}
    ${state.steps.size===steps.length ? `<p class="success">${t('Playbook voltooid','Playbook complete')}</p>` : ''}
    <form id="add"><input id="step" required type="text" maxlength="160" autocomplete="off" spellcheck="false" aria-label="${t('Nieuwe stap','New step')}" placeholder="${t('Nieuwe stap','New step')}"><button>${t('Toevoegen','Add')}</button></form>
    </section><div class="stack"><section><h2>${t('Uitnodiging voor Mila','Invite Mila')}</h2><p>${t('Zet de afspraak en het bericht klaar in de demo.','Prepare the appointment and message in the demo.')}</p>
    ${button('invite',t('Open uitnodiging','Open invitation'))}</section>${agenda()}</div></div>`
}
function render() {
  if (reading) stopReading()
  const labels = tabs()
  document.documentElement.lang = english ? 'en' : 'nl'
  $('#lang').textContent = t('EN','NL')
  $('#reset').textContent = t('Opnieuw','Restart')
  $('nav').innerHTML = labels.map((name,i)=>`<button data-do="nav-${i}" ${state.page===i?'aria-current="page"':''}>
    <svg aria-hidden="true" viewBox="0 0 24 24"><path d="${icons[i]}"/></svg>${name}</button>`).join('')
  $('main').innerHTML = `<div class="heading"><div><p class="overline">Studio · Noordlicht</p>
    <h1>${state.page===0 ? t('Goedemorgen, Sam','Good morning, Sam') : labels[state.page]}</h1></div>
    <small>${t('Fictieve werkplek','Sample workspace')}</small></div>` +
    [overview,briefing,chat,playbook][state.page]()
  if ($('#question')) $('#question').value=state.question
  if ($('#step')) $('#step').value=state.step
  $('footer').textContent = t('Demo met fictieve gegevens. Wijzigingen verdwijnen als je afsluit of opnieuw begint.',
    'Demo with fictional data. Changes disappear when you leave or restart.')
}
let reading = false
function stopReading() {
  if (reading) window.speechSynthesis.cancel()
  reading = false
}
function read() {
  const status = $('#voice')
  if (reading) { stopReading(); status.textContent=''; return }
  // Never send text to a network speech service.
  const voice = window.speechSynthesis?.getVoices().find(v=>v.localService && v.lang.toLowerCase().startsWith(english?'en':'nl'))
  if (!voice) {
    status.textContent=t('Geen lokale stem voor deze taal beschikbaar.','No local voice available for this language.')
    return
  }
  const speech = new SpeechSynthesisUtterance(scouts()[state.scout].summary)
  speech.voice = voice
  speech.lang = voice.lang
  speech.onend = () => { reading=false; status.textContent='' }
  speech.onerror = () => { reading=false; status.textContent=t('Voorlezen gestopt.','Playback stopped.') }
  reading=true
  status.textContent=t('Tik nogmaals op Lees voor om te stoppen.','Tap Read aloud again to stop.')
  window.speechSynthesis.speak(speech)
}
function ask(q) {
  state.messages.push([q,answer(q)])
  state.messages=state.messages.slice(-5)
  state.question=''
  state.page=2
  render()
  $('#talk').scrollIntoView({block:'nearest'})
}
document.addEventListener('input', ({target})=>{
  if (target.id==='draft') state.notes[state.scout]=target.value
  if (target.id==='question') state.question=target.value
  if (target.id==='step') state.step=target.value
})
document.addEventListener('change', ({target})=>{
  if (!target.dataset.list) return
  const set = state[target.dataset.list]
  if (target.checked) set.add(Number(target.value))
  else set.delete(Number(target.value))
  render()
})
document.addEventListener('submit', event=>{
  event.preventDefault()
  const input=event.target.querySelector('input')
  const value=input.value.trim()
  if (!value) return
  if (input.id==='question') ask(value)
  else {
    state.custom.push(value)
    state.step=''
    render()
    $('#step').focus()
  }
})
document.addEventListener('click', event=>{
  const btn = event.target.closest('button')
  if (!btn || btn.type==='submit' && btn.form) return
  const action = btn.dataset.do || btn.id
  const index = Number(action.split('-')[1])
  const confirm = $('#confirm')
  confirm.hidden=true
  if (action==='reset') {
    confirm.innerHTML=`<p>${t('Alle wijzigingen in de demo wissen?', 'Clear all demo changes?')}</p>
      <div class="actions">${button('clear','Reset demo',true)}${button('cancel',t('Annuleren','Cancel'))}</div>`
    confirm.hidden=false
    return
  }
  if (action==='cancel') return
  if (action==='clear') state=initial()
  if (action==='lang') english=!english
  if (action.startsWith('nav-')) { state.page=index; state.draftOpen=false }
  if (action==='brief') { state.page=1; state.scout=0; state.draftOpen=false }
  if (action==='next'||action==='prev'||action.startsWith('scout-')) {
    state.scout=action==='next' ? (state.scout+1)%3 : action==='prev' ? (state.scout+2)%3 : index
    state.draftOpen=false
  }
  if (action==='plan') state.planned=true
  if (action==='read') return read()
  if (action==='ask') return ask(t('Vat deze briefing samen','Summarize this briefing'))
  if (action.startsWith('prompt-')) return ask(btn.textContent)
  if (action==='invite') state.scout=0
  if (action==='draft'||action==='invite') {
    state.page=1
    state.draftOpen=true
  }
  if (action==='save') {
    state.drafts[state.scout]=$('#draft').value
    state.draftOpen=false
  }
  render()
  if (state.draftOpen) $('#draft').scrollIntoView({block:'nearest'})
  else if (action!=='plan') window.scrollTo(0,0)
})
window.addEventListener('pagehide',stopReading)
render()
