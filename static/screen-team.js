// Overlay coordinates are relative to the rendered noVNC canvas, never to the page.
const $ = id => document.getElementById(id);
const labels = {
  nl: {
    share:'Samenwerken', request:'Bediening vragen', claim:'Bediening nemen',
    accept:'Accepteren', decline:'Weigeren', shield:'Privé werken', resume:'Opnieuw delen',
    handback:'Terug naar bot', active:'Jij bedient · gedeeld', waiting:'Aanvraag verstuurd',
    away:'Verbinding verbroken · bediening gereserveerd', free:'Bediening vrij · bot gepauzeerd',
    drives:'bedient', asks:'vraagt om bediening', you:'jij', private:'Privé overnemen',
    hint:'Iedereen met schermtoegang kan meekijken. Kies Privé werken vóór je inlogt.',
    confirmShare:'De bot pauzeert. Iedereen met schermtoegang kan meekijken en aanwijzen. Doorgaan?',
    confirmResume:'Zijn alle gevoelige vensters dicht? Het scherm wordt weer zichtbaar voor alle bevoegde kijkers.',
    confirmBack:'Controleer het scherm en sluit gevoelige vensters. De bot kan weer verder en kijkers zien het scherm.',
    changed:'De sessie is veranderd. Controleer wie bedient en probeer opnieuw.'
  },
  en: {
    share:'Collaborate', request:'Request control', claim:'Take control',
    accept:'Accept', decline:'Decline', shield:'Work privately', resume:'Share again',
    handback:'Return to bot', active:'You control · shared', waiting:'Request sent',
    away:'Disconnected · control reserved', free:'Control available · bot paused',
    drives:'controls', asks:'requests control', you:'you', private:'Take over privately',
    hint:'Anyone with screen access can watch. Choose Work privately before signing in.',
    confirmShare:'The bot will pause. Everyone with screen access can watch and point. Continue?',
    confirmResume:'Have you closed sensitive windows? All authorized viewers will see the screen again.',
    confirmBack:'Check the desktop and close sensitive windows. The bot may resume and viewers will see the screen.',
    changed:'The session changed. Check who is in control and try again.'
  }
};
const colors = ['#7dd3fc','#fcd34d','#c4b5fd','#86efac','#fda4af','#f9a8d4','#fdba74','#5eead4'];
const symbols = ['●','◆','▲','■','✦','⬟','✚','★'];
let channel, snapshot, lastPoint = 0, signature;
export function bindTeam(act) {
  for (const id of ['share','request','accept','decline','shield','resume','handback']) {
    $(id).onclick = () => act(id);
  }
  $('display').addEventListener('pointermove', e => {
    if (!snapshot?.team || channel?.readyState !== 1 || channel.bufferedAmount > 8192) return;
    if (performance.now() - lastPoint < 70) return;
    const rect = $('display').querySelector('canvas')?.getBoundingClientRect();
    if (!rect?.width || !rect.height) return;
    const x = (e.clientX-rect.left)/rect.width, y = (e.clientY-rect.top)/rect.height;
    if (x < 0 || x > 1 || y < 0 || y > 1) return;
    lastPoint = performance.now();
    channel.send(JSON.stringify([snapshot.epoch,x,y]));
  }, true);
}
export function attachTeam(socket) {
  channel = socket;
  $('pointers').replaceChildren();
  if (!socket) return;
  socket.addEventListener('message', e => {
    if (typeof e.data !== 'string') return;
    e.stopImmediatePropagation(); // noVNC handles only the binary RFB stream
    if (channel !== socket || !snapshot?.team) return;
    const [epoch,points] = JSON.parse(e.data);
    if (epoch !== snapshot.epoch) return;
    const area = $('pointers'), bounds = area.getBoundingClientRect();
    const rect = $('display').querySelector('canvas')?.getBoundingClientRect();
    area.replaceChildren();
    if (!rect) return;
    for (const p of snapshot.team.people) {
      if (!points[p.id] || p.me) continue;
      const [x,y] = points[p.id];
      const cursor = document.createElement('span');
      cursor.style.left = rect.left - bounds.left + rect.width*x + 'px';
      cursor.style.top = rect.top - bounds.top + rect.height*y + 'px';
      cursor.style.color = colors[p.slot];
      cursor.textContent = symbols[p.slot]+' '+p.name;
      if (x > .7) cursor.classList.add('point-left');
      if (y > .85) cursor.classList.add('point-up');
      area.append(cursor);
      setTimeout(()=>cursor.remove(),2100);
    }
  });
}
export function confirmation(action,lang) {
  const t = labels[lang];
  return {share:t.confirmShare,resume:t.confirmResume,handback:t.confirmBack,release:t.confirmBack}[action];
}
export function paintTeam(s,lang,busy,connected) {
  const t = labels[lang], team = s?.team, mine = s?.mine, control = s?.rights?.control;
  if (s?.epoch !== snapshot?.epoch || !team || !connected) $('pointers').replaceChildren();
  snapshot = s;
  function show(id,visible,label=t[id],disabled=false) {
    $(id).hidden = !visible;
    $(id).disabled = busy || !connected || disabled;
    $(id).textContent = label;
  }
  show('share',s?.running && s.collaboration && control && s.holder==='agent');
  show('resume',mine && s.protected && s.collaboration);
  show('shield',team && mine);
  show('handback',team && mine);
  show('request',team && !mine && control,team?.free?t.claim:team?.pending?.mine?t.waiting:t.request,
       !!team?.pending || team?.away);
  show('accept',team?.pending && mine);
  show('decline',team?.pending && mine);
  $('participants').hidden = !team;
  $('asking').hidden = !team?.pending || !mine;
  $('takeover').textContent = t.private;
  if (s?.team_lease && s.running && !s.orphan) $('recover').hidden = true;
  $('recover').textContent = s?.orphan && s.running
    ? (lang==='nl'?'Verlaten sessie sluiten':'End abandoned session')
    : (lang==='nl'?'Teruggeven aan bot':'Hand back to bot');
  if (!team) { signature = null; $('people').replaceChildren(); return; }
  $('takeover').hidden = $('release').hidden = true;
  $('modeBadge').textContent = t.share;
  $('hint').textContent = t.hint;
  const driver = team.people.find(p=>p.driver);
  const title = mine?t.active:team.away?t.away:driver?driver.name+' '+t.drives:t.free;
  if (connected) $('status').textContent = title;
  const next = JSON.stringify([lang,team]);
  if (next === signature) return;
  signature = next;
  $('asking').textContent = team.pending ? team.pending.name+' '+t.asks : '';
  $('people').replaceChildren(...team.people.map(p=>{
    const node = document.createElement('span');
    node.style.color = colors[p.slot];
    node.textContent = symbols[p.slot]+' '+p.name+(p.me?' ('+t.you+')':'')+(p.driver?' · '+t.drives:'');
    return node;
  }));
}
export function teamError(lang) { return labels[lang].changed; }
