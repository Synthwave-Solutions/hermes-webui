(() => {
  'use strict';
  const script = document.currentScript;
  const force = new URL(location.href).searchParams.get('watch');
  const square = Math.min(screen.width,screen.height) / Math.max(screen.width,screen.height) >= 0.84;
  if (force === '0' || (force !== '1' && !matchMedia('(shape: round)').matches &&
      !/Wear OS|Galaxy Watch|SM-L3|SM-R9/i.test(navigator.userAgent) &&
      !(square && Math.max(screen.width,screen.height) <= 500 && matchMedia('(pointer: coarse)').matches))) return;
  if (document.documentElement.hasAttribute('data-sw-watch')) return;

  const app = script.dataset.app;
  const root = document.documentElement;
  root.dataset.swWatch = app;
  let viewport = document.querySelector('meta[name=viewport]');
  if (!viewport) { viewport=document.createElement('meta'); viewport.name='viewport'; document.head.append(viewport); }
  viewport.content = 'width=device-width, initial-scale=1, viewport-fit=cover';
  const style = document.createElement('link');
  style.rel='stylesheet'; style.href=new URL('watch.css',script.src).href; document.head.append(style);

  function placeControls(){
    const v=window.visualViewport;
    if(!v)return;
    root.style.setProperty('--sw-center',(v.offsetLeft+v.width/2)+'px');
    root.style.setProperty('--sw-dock',Math.max(0,v.offsetTop+v.height-48)+'px');
  }
  placeControls();window.visualViewport?.addEventListener('resize',placeControls);
  window.visualViewport?.addEventListener('scroll',placeControls);
  function install() {
    if (document.getElementById('sw-watch-tools')) return;
    const tools=document.createElement('div');
    tools.id='sw-watch-tools';
    const trigger=document.createElement('button');
    trigger.type='button';trigger.id='sw-watch-trigger';trigger.textContent='Menu';
    trigger.setAttribute('aria-label','Horlogemenu');trigger.setAttribute('aria-expanded','false');
    const panel=document.createElement('dialog');panel.id='sw-watch-panel';
    panel.setAttribute('aria-label','Horlogemenu');
    const title=document.createElement('strong'), list=document.createElement('div');
    const close=document.createElement('button');
    close.type='button';close.textContent='Terug naar pagina';
    panel.append(title,close,list);tools.append(trigger,panel);document.body.append(tools);
    function hide(){if(panel.open)panel.close();trigger.setAttribute('aria-expanded','false');}
    function visible(el){
      return !tools.contains(el) && !el.closest('[hidden],[inert],[aria-hidden=true]') &&
        !!el.getClientRects().length && getComputedStyle(el).visibility!=='hidden';
    }
    function label(el){
      return (el.getAttribute('aria-label') || el.getAttribute('title') || el.labels?.[0]?.textContent ||
        el.getAttribute('placeholder') || el.innerText || el.querySelector('img[alt]')?.alt || el.getAttribute('name') || '').trim().replace(/\s+/g,' ').slice(0,85);
    }
    function group(name,selector,action,limit){
      const seen=new Set(),items=[];
      for(const el of document.querySelectorAll(selector)){
        if(!visible(el) || el.matches(':disabled,[aria-disabled=true]'))continue;
        const text=label(el);
        if(!text||seen.has(text))continue;
        seen.add(text);items.push([text,el]);
        if(items.length===limit)break;
      }
      if(!items.length)return;
      const heading=document.createElement('h2');heading.textContent=name;list.append(heading);
      for(const [text,el] of items){
        const b=document.createElement('button');b.type='button';b.textContent=text;
        b.onclick=()=>{hide();if(!el.isConnected)return;action(el);};
        list.append(b);
      }
    }
    function focus(el){
      el.scrollIntoView({block:'center',inline:'nearest'});
      if(!el.matches('a,button,input,textarea,select,[tabindex]')) el.setAttribute('tabindex','-1');
      el.focus({preventScroll:true});
    }
    function open(){
      list.replaceChildren();title.textContent=document.title.trim().slice(0,75)||'Horlogemenu';
      // Use the page's own navigation. Buttons, forms and confirmations stay in place.
      group('Navigatie','nav a[href], [role=navigation] a[href], aside a[href], header a[href], [role=tab]',el=>{
        if(el.matches('a') && new URL(el.href,location.href).origin===location.origin)el.click();else focus(el);
      },14);
      group('Invoeren','input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=checkbox]):not([type=radio]),textarea,select,[role=searchbox]',focus,8);
      group('Openen','main a[href],main button,[role=main] a[href],form button[type=submit]',focus,8);
      group('Op deze pagina','main h1,main h2,main h3,[role=main] h2,h1,h2,h3',focus,14);
      if(!list.children.length)group('Bediening','a[href],button,[role=button]',focus,15);
      if(!list.children.length){
        const note=document.createElement('p');note.textContent='Gebruik de bediening op de pagina.';list.append(note);
      }
      panel.showModal();panel.scrollTop=0;trigger.setAttribute('aria-expanded','true');close.focus({preventScroll:true});
    }
    trigger.onclick=open;close.onclick=hide;
    panel.addEventListener('close',()=>trigger.setAttribute('aria-expanded','false'));
  }
  if(document.body)install();else addEventListener('DOMContentLoaded',install,{once:true});
})();
