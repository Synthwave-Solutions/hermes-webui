import {attachTeam, bindTeam, confirmation, paintTeam, teamError} from './screen-team.js?v=team1';
import RFB from './vendor/novnc/core/rfb.js';
if(new URLSearchParams(location.search).get('embedded')==='1')document.body.classList.add('screen-embedded');
const $=id=>document.getElementById(id);
const words={nl:{more:'Verbinding en beheer',viewMode:'Meekijken',controlMode:'Privé overname',idleMode:'Scherm uit',privateMode:'Privé',start:'Scherm starten',takeover:'Overnemen',release:'Teruggeven',reconnect:'Opnieuw verbinden',fullscreen:'Volledig scherm',stop:'Scherm stoppen',recover:'Teruggeven aan bot',guide:'Interactieve gids',back:'Vorige',next:'Volgende',close:'Sluiten',cancel:'Annuleren',confirm:'Bevestigen',loading:'Verbinding maken…',watching:'Je kijkt mee · bot heeft controle',mine:'Jij hebt controle · privé',private:'Iemand heeft privé de controle. Het scherm is afgeschermd.',held:'Het scherm staat uit, maar de overname loopt nog. De bot kan pas verder na teruggeven.',stopped:'Het scherm staat uit. Kies Scherm starten.',offline:'Verbinding verbroken. Kies Opnieuw verbinden.',noBots:'Er zijn geen schermen voor jouw account beschikbaar.',missing:'De desktopsoftware is nog niet geïnstalleerd. Neem contact op met je beheerder.',blocked:'Het scherm kan nu niet starten. Controleer de beschikbare capaciteit op de server.',hint:'Dit is de computer van de bot. Tijdens jouw overname zien anderen geen schermbeeld. Geef de controle terug voordat je vertrekt.',confirmTake:'Scherm overnemen?',confirmTakeText:'Jij krijgt muis en toetsenbord. De bot kan dit scherm tijdelijk niet gebruiken en andere kijkers worden afgeschermd.',confirmStop:'Scherm stoppen?',confirmStopText:'Open applicaties op dit botscherm worden gesloten. Sla je werk eerst op.',confirmRecover:'Teruggeven aan de bot?',confirmRecoverText:'Dit beëindigt de overname van een andere of verbroken sessie. De bot kan daarna weer verder. Controleer eerst of niemand meer bezig is.',errors:{sign_in_required:'Log opnieuw in bij SynthPulse.',screens_disabled:'Bot Screens is nog niet ingeschakeld.',screen_forbidden:'Je hebt geen toegang tot dit botscherm.',screen_private:'Dit scherm is privé tijdens een overname.',another_controller:'Iemand anders heeft de controle. Wacht totdat die wordt teruggegeven.',hand_back_first:'Geef eerst de controle terug.',screen_stopped:'Start eerst het scherm.',confirmation_required:'De bevestiging is verlopen. Probeer opnieuw.',screen_unavailable:'Het scherm is niet bereikbaar. Probeer opnieuw.',busy:'Er zijn te veel verbindingen. Probeer straks opnieuw.'}},en:{more:'Connection and management',viewMode:'Viewing',controlMode:'Private control',idleMode:'Screen off',privateMode:'Private',start:'Start screen',takeover:'Take over',release:'Hand back',reconnect:'Reconnect',fullscreen:'Full screen',stop:'Stop screen',recover:'Hand back to bot',guide:'Interactive guide',back:'Previous',next:'Next',close:'Close',cancel:'Cancel',confirm:'Confirm',loading:'Connecting…',watching:'Watching · bot is in control',mine:'You are in control · private',private:'Someone has private control. The screen is hidden.',held:'The screen is off, but the takeover is still active. The bot can continue once control is handed back.',stopped:'The screen is off. Choose Start screen.',offline:'Disconnected. Choose Reconnect.',noBots:'No screens are available for your account.',missing:'Desktop software is not installed yet. Contact your administrator.',blocked:'The screen cannot start right now. Check the server’s available capacity.',hint:'This is the bot’s computer. Other viewers cannot see the screen while you control it. Hand control back before leaving.',confirmTake:'Take over this screen?',confirmTakeText:'You get the mouse and keyboard. The bot cannot use this screen temporarily and other viewers are hidden.',confirmStop:'Stop this screen?',confirmStopText:'Open applications on this bot screen will close. Save your work first.',confirmRecover:'Hand back to the bot?',confirmRecoverText:'This ends control held by another or disconnected session. The bot can continue afterward. First check that nobody is still working.',errors:{sign_in_required:'Sign in to SynthPulse again.',screens_disabled:'Bot Screens is not enabled yet.',screen_forbidden:'You do not have access to this bot screen.',screen_private:'This screen is private during a takeover.',another_controller:'Someone else is in control. Wait until they hand it back.',hand_back_first:'Hand control back first.',screen_stopped:'Start the screen first.',confirmation_required:'Confirmation expired. Please retry.',screen_unavailable:'The screen is unavailable. Please retry.',busy:'Too many connections. Please retry later.'}}};
const tours={nl:[['bot','Kies je bot','Elke bot heeft een eigen desktop en browserprofiel. Je ziet alleen schermen waarvoor je toegang hebt. Wisselen sluit je kijkvenster; geef een overname eerst terug.'],['start','Starten en meekijken','Start de desktop op de VPS. Zodra het beeld verschijnt kijk je mee, zonder de bot te bedienen. Een scherm dat niet wordt gebruikt kan automatisch stoppen.'],['takeover','Overnemen en privacy','Bevestig Overnemen om muis en toetsenbord te gebruiken, bijvoorbeeld voor inloggen of 2FA. De bot wordt geblokkeerd en andere kijkers krijgen geen nieuwe schermbeelden.'],['release','Controle teruggeven','Kies Teruggeven wanneer je klaar bent. De bot kan het scherm weer gebruiken. Vraag hem in de chat om verder te gaan. Sluiten of verbindingsverlies geeft de controle niet automatisch terug.'],['reconnect','Verbinding herstellen','Bij weggevallen internet of vernieuwen blijft een lopende overname beschermd. Verbind opnieuw vanuit dit tabblad. Een beheerder kan een achtergebleven overname via Teruggeven aan bot beëindigen.'],['fullscreen','Groter beeld','Open volledig scherm voor meer werkruimte. Met Escape keer je terug. Op kleine schermen schaalt het beeld mee; raak het scherm aan om tijdens overname te klikken.'],['stop','Stoppen en rechten','Stop het scherm nadat je documenten hebt opgeslagen en de controle hebt teruggegeven. Alleen schermbeheerders kunnen stoppen of een achtergebleven overname vrijgeven. Starten, kijken en bedienen worden gelogd; scherminhoud en toetsaanslagen niet.']],en:[['bot','Choose your bot','Each bot has its own desktop and browser profile. You only see screens you are allowed to access. Switching closes your viewer; hand control back first.'],['start','Start and watch','Start the desktop on the VPS. Once the picture appears, you watch without controlling the bot. An unused screen may stop automatically.'],['takeover','Take over privately','Confirm Take over to use the mouse and keyboard, for example to sign in or complete 2FA. The bot is blocked and other viewers receive no new screen frames.'],['release','Hand control back','Choose Hand back when finished. The bot can use the screen again. Ask it in chat to continue. Closing the tab or losing the connection does not automatically hand control back.'],['reconnect','Restore the connection','After a connection loss or refresh, your takeover stays protected. Reconnect from this tab. An administrator can end an abandoned takeover with Hand back to bot.'],['fullscreen','More room','Use full screen for more workspace. Escape returns to the page. The picture scales on smaller screens; touch the screen to click during takeover.'],['stop','Stop and permissions','Save documents and hand back before stopping. Only screen administrators can stop or release an abandoned takeover. Screen access and control actions are audited; screen content and keystrokes are not recorded.']]};
let lang=localStorage.getItem('sp-feature-guide-language')||'nl';if(!words[lang])lang='nl';
let tab=sessionStorage.getItem('sp-screen-tab');if(!tab){tab=crypto.randomUUID();sessionStorage.setItem('sp-screen-tab',tab);}
// A duplicated tab inherits sessionStorage. Reserve a separate viewer identity
// while preserving the original tab's private reconnect on reload.
if(navigator.locks){
  await new Promise(resolve=>{
    navigator.locks.request('bot-screen-'+tab,{ifAvailable:true},lock=>{
      if(!lock){tab=crypto.randomUUID();sessionStorage.setItem('sp-screen-tab',tab);}
      resolve();
      return lock?new Promise(done=>window.addEventListener('pagehide',done,{once:true})):undefined;
    }).catch(resolve);
  });
}
let csrf='',bot='',state=null,rfb=null,connected=false,busy=false,polling=false,epoch=0,tourIndex=-1;
const w=()=>words[lang];
function text(){document.documentElement.lang=lang;$('language').value=lang;for(const id of ['start','takeover','release','reconnect','fullscreen','stop','recover','guide','cancel','confirm'])$(id).textContent=w()[id];$('hint').textContent=w().hint;$('moreLabel').textContent=w().more;$('tourBack').textContent=w().back;$('tourNext').textContent=w().next;$('tourClose').textContent=w().close;paint();showTour();}
async function api(body=null,query=''){const r=await fetch('/api/bot-screen'+query,{method:body?'POST':'GET',headers:body?{'Content-Type':'application/json','X-CSRF-Token':csrf}:{},body:body?JSON.stringify(body):undefined,cache:'no-store'});const data=await r.json();if(!r.ok)throw new Error(data.error||'screen_unavailable');return data;}
function failure(e){$('error').textContent=w().errors[e.message]||(['team_changed','request_busy','driver_away'].includes(e.message)?teamError(lang):w().errors.screen_unavailable);$('error').hidden=false;}
function disconnect(){attachTeam(null);connected=false;if(rfb){const old=rfb;rfb=null;old.disconnect();}$('display').replaceChildren();}
function paint(){const s=state,rights=s?.rights||{};
 if(typeof window!=='undefined' && window.frameElement?.id==='chatScreenFrame'){
   const idle=!!s&&!s.running&&tourIndex<0&&!$('screenMore').open;
   window.frameElement.classList.toggle('screen-idle',idle);
   document.body.classList.toggle('inline-idle',idle);
 }
 $('start').hidden=!!s?.running||!rights.control;$('takeover').hidden=!s?.running||!!s?.mine||!rights.control||!!s?.private;$('release').hidden=!s?.mine;$('stop').hidden=!rights.admin;$('fullscreen').hidden=!connected;
 $('modeBadge').textContent=s?.mine?w().controlMode:s?.private?w().privateMode:s?.running?w().viewMode:w().idleMode;$('modeBadge').hidden=!s;$('modeBadge').dataset.mode=s?.mine?'control':s?.private?'private':s?.running?'view':'idle';$('start').disabled=busy||!bot||!!s?.running||!rights.control||!s?.can_start;$('takeover').disabled=busy||!connected||!rights.control||!!s?.mine||s?.holder==='human';$('release').disabled=busy||!s?.mine;$('stop').disabled=busy||!s?.running||!rights.admin||s?.holder==='human';$('recover').hidden=!rights.admin||!s?.private;$('recover').disabled=busy;$('bot').disabled=busy||!!s?.mine;$('reconnect').disabled=busy||!s?.running||!!s?.private;$('fullscreen').disabled=!connected;document.body.classList.toggle('controlling',!!s?.mine);if(rfb)rfb.viewOnly=!s?.mine;
 const message=!bot?w().noBots:s&&!s.running&&s.holder==='human'?w().held:s?.private?w().private:s&&!s.running?(s.missing?.length?w().missing:!s.can_start?w().blocked:w().stopped):connected?(s?.mine?w().mine:w().watching):w().offline;$('status').textContent=message;$('empty').textContent=message;$('empty').hidden=connected&&!s?.private;
 if(typeof paintTeam==='function'){
   $('hint').textContent=w().hint;
   paintTeam(s,lang,busy,connected);
 }
}
async function refresh(){
  if(!bot||polling||busy)return;
  const current=epoch;
  polling=true;
  try{
    const data=await api(null,'?'+new URLSearchParams({bot,tab}));
    if(current!==epoch)return;
    const canConnect=(!state?.running || state.private || (!rfb && data.team && data.epoch!==state.epoch) || (data.mine && data.epoch!==state.epoch)) && data.running && !data.private;
    state=data;
    if(state.private||!state.running)disconnect();
    paint();
    if(canConnect)connect();
  }catch(e){
    if(current===epoch){state=null;disconnect();paint();failure(e);}
  }finally{if(current===epoch)polling=false;}
}
function connect(){if(!state?.running||state.private)return;disconnect();const url=new URL('/api/bot-screen/ws',location.href);url.protocol=location.protocol==='https:'?'wss:':'ws:';url.search=new URLSearchParams({bot,tab,team:'1'});
 const socket=new WebSocket(url.href);
 attachTeam(socket);
 const instance=new RFB($('display'),socket);rfb=instance;instance.viewOnly=!state.mine;instance.scaleViewport=true;instance.resizeSession=false;instance.background='transparent';$('empty').textContent=w().loading;
 instance.addEventListener('connect',()=>{if(rfb!==instance)return;connected=true;$('error').hidden=true;paint();});instance.addEventListener('disconnect',()=>{if(rfb!==instance)return;rfb=null;connected=false;$('display').replaceChildren();paint();refresh();});instance.addEventListener('securityfailure',()=>failure(new Error('screen_unavailable')));}
async function confirmed(action){const challenge=await api({bot,tab,action:'confirm',operation:action});const key=action==='stop'?'Stop':action==='recover'?'Recover':'Take';$('confirmTitle').textContent=w()['confirm'+key];$('confirmText').textContent=w()['confirm'+key+'Text'];$('confirmDialog').returnValue='';$('confirmDialog').showModal();const accepted=await new Promise(resolve=>$('confirmDialog').addEventListener('close',()=>resolve($('confirmDialog').returnValue==='ok'),{once:true}));return accepted?challenge.challenge:null;}
bindTeam(act);
async function act(action){
 const prompt=confirmation(action,lang);
 if(action==='recover'&&state?.orphan&&state.running){
   if(!window.confirm(lang==='nl'?'Deze sessie wordt afgesloten zonder het scherm te delen. Niet-opgeslagen werk kan verloren gaan. Doorgaan?':'End this abandoned session without sharing its screen? Unsaved work may be lost.'))return;
 }
 if(prompt&&!window.confirm(prompt))return;
 const version=state?.epoch, request=state?.team?.pending?.token;
 if(busy||!bot)return;epoch++;polling=false;busy=true;paint();$('error').hidden=true;try{let challenge;if(['takeover','stop','recover'].includes(action)){challenge=await confirmed(action);if(!challenge)return;}state=await api({bot,tab,action,...(version===undefined?{}:{epoch:version,request}),...(challenge?{challenge}:{})});
 if(!state.running||state.private)disconnect();
 else if(action==='start'||action==='takeover'||action==='recover'||(state.mine&&state.epoch!==version))connect();
 paint();}catch(e){failure(e);}finally{busy=false;paint();}}
function showTour(){paint();document.querySelectorAll('.tour-target').forEach(n=>n.classList.remove('tour-target'));$('tour').hidden=tourIndex<0;if(tourIndex<0)return;const [target,title,body]=tours[lang][tourIndex];const node=$(target);const overflow=node.closest('details');if(overflow)overflow.open=true;const anchor=node.hidden?$('screenArea'):node;anchor.classList.add('tour-target');anchor.scrollIntoView({block:'nearest'});$('tourTitle').textContent=`${tourIndex+1}/${tours[lang].length} · ${title}`;$('tourText').textContent=body;$('tourBack').disabled=tourIndex===0;$('tourNext').textContent=tourIndex===tours[lang].length-1?w().close:w().next;}
for(const [id,action] of [['start','start'],['takeover','takeover'],['release','release'],['stop','stop'],['recover','recover']])$(id).onclick=()=>act(action);
$('reconnect').onclick=async()=>{await refresh();if(!connected&&!rfb)connect();};$('fullscreen').onclick=()=>document.fullscreenElement?document.exitFullscreen():$('screenArea').requestFullscreen().catch(failure);$('language').onchange=()=>{lang=$('language').value;localStorage.setItem('sp-feature-guide-language',lang);text();};$('guide').onclick=()=>{tourIndex=0;showTour();};$('tourBack').onclick=()=>{tourIndex--;showTour();};$('tourNext').onclick=()=>{tourIndex=tourIndex===tours[lang].length-1?-1:tourIndex+1;showTour();};$('tourClose').onclick=()=>{tourIndex=-1;showTour();};
$('screenMore').addEventListener('toggle',paint);
async function selectBot(value){
  epoch++;polling=false;
  disconnect();state=null;bot=value;
  $('error').hidden=true;$('bot').value=bot;
  paint();await refresh();
}
$('bot').onchange=()=>selectBot($('bot').value);
window.addEventListener('pagehide',disconnect);
window.addEventListener('beforeunload',e=>{if(state?.mine){e.preventDefault();e.returnValue='';}});
text();
try{
  const data=await api();
  csrf=data.csrf;
  const desired=new URLSearchParams(location.search).get('bot');
  const missing=desired!==null&&!data.bots.some(row=>row.id===desired);
  if(missing){
    const placeholder=new Option(w().errors.screen_forbidden,'');
    placeholder.disabled=true;
    $('bot').append(placeholder);
  }
  for(const row of data.bots){
    $('bot').append(new Option(row.id==='default'?'SynthPulse':row.id,row.id));
  }
  // An inaccessible deep link must never connect to a different desktop.
  if(missing){
    $('bot').value='';
    failure(new Error('screen_forbidden'));
  }else await selectBot(desired||data.bots[0]?.id||'');
}catch(e){failure(e);}
paint();
setInterval(()=>{if(!document.hidden)refresh();},1500);
