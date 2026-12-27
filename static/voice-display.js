// One transient view per voice connection. Only the server's scoped snapshot
// supplies card data. No transcript parsing, additional model call or chat send.
(() => {
  'use strict';
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  };
  const clean = value => String(value).replace(/[\u0000-\u001f\u202a-\u202e\u2066-\u2069]/g, ' ');
  const quote = value => JSON.stringify(clean(value));
  const column = (label, values) => 'Col('+quote(label)+',['+values.map(quote).join(',')+'])';

  function view(card, en) {
    if (card.kind === 'overview') return card;
    const day = value => new Date(value.slice(0,10)+'T12:00:00Z').toLocaleDateString(en?'en-GB':'nl-NL',
      {timeZone:'UTC',weekday:'short',day:'numeric',month:'short'});
    const until = (date, offset) => new Date(Date.parse(date)+offset*86400000).toISOString();
    const rows = card.events.map(({start,end,title}) => {
      const first=day(start), last=day(end.length===10 ? until(end,-1) : end);
      const time=start.length===10 ? (en?'All day':'Hele dag') :
        start.slice(11,16)+'–'+(first===last?'':last+' ')+end.slice(11,16);
      return [(card.days>1||first!==day(card.start)?first+' · ':'')+time+
        (start.length===10&&first!==last?' – '+last:''), title||(en?'Busy':'Bezet')];
    });
    const dates=day(card.start)+(card.days>1?' – '+day(until(card.start,card.days-1)):'');
    return {title:(en?'Calendar':'Agenda')+' · '+dates, labels:en?['Time','Event']:['Tijd','Afspraak'], rows,
      subtitle:[card.filtered?(en?'Filtered':'Gefilterd'):'',card.more?(en?'Partial list':'Gedeeltelijke lijst'):'','Europe/Amsterdam'].filter(Boolean).join(' · ')};
  }

  class SynthVoiceDisplay {
    constructor(target) {
      this.target=target;
      this.reduce=matchMedia('(prefers-reduced-motion: reduce)');
      this.onMessage=e=>this.receive(e);
      this.onVisibility=()=>this.play();
      this.themeObserver=new MutationObserver(()=>this.theme());
      this.themeObserver.observe(document.documentElement,{attributes:true,attributeFilter:['class','data-theme','data-skin']});
      window.addEventListener('message',this.onMessage);
      document.addEventListener('visibilitychange',this.onVisibility);
      this.reduce.addEventListener('change',this.onVisibility);
    }
    sync(state, card=this.card) {
      const target=this.target();
      if(!target?.isConnected)return;
      const moved=target!==this.anchor;
      if(moved){
        this.detach();
        this.anchor=target;
        this.en=String((typeof _currentLang!=='undefined'&&_currentLang)||document.documentElement.lang).startsWith('en');
        const chat=target.closest('#realtimeVoiceStage');
        this.watch=target.id==='liveCaption';
        const avatar=chat?.querySelector('.realtime-voice-orb') ||
          target.closest('#live')?.querySelector('.live-badge') ||
          target.closest('.sp-module-live')?.querySelector('.ml-signal');
        this.badge=avatar||el('span','sv-portrait');
        if(!avatar)target.before(this.badge);
        this.badge.classList.add('sv-host');
        this.existing=this.badge.querySelector('.realtime-voice-surfer');
        if(!this.existing){
          this.movie=el('video','sv-movie');
          this.movie.muted=true;this.movie.playsInline=true;this.movie.loop=true;
          this.movie.preload='none';this.movie.setAttribute('aria-hidden','true');
          this.movie.src=new URL('static/surfer_voice.mp4',document.baseURI).href;
          this.movie.onplaying=()=>this.movie?.classList.add('sv-playing');
          this.badge.append(this.movie);
        }
        this.poster=el('img','sv-poster');
        this.poster.src=new URL('static/super-agent/rest.webp',document.baseURI).href;
        this.poster.alt='';
        this.badge.append(this.poster);
        this.observer=new IntersectionObserver(([entry])=>{this.visible=entry.isIntersecting;this.play();});
        this.observer.observe(this.badge);
      }
      this.badge.dataset.voiceState=state;
      this.play();
      if(!moved && this.card?.id===card?.id)return;
      const changed=this.card?.id!==card?.id;
      if(changed){this.page=0;this.folded=false;}
      this.card=card;
      this.render();
      if(changed && card){
        const body=target.closest('.ml-body,#realtimeVoiceStage');
        if(body)body.scrollTop=0;
      }
    }
    play() {
      const v=this.movie;
      if(!v)return;
      const state=this.badge.dataset.voiceState;
      if(!this.visible||document.hidden||this.reduce.matches||state==='muted'||state==='off'){
        v.pause();return;
      }
      v.playbackRate=state==='speaking'?1.1:state==='thinking'?0.85:0.65;
      if(v.paused)v.play().catch(()=>{});
    }
    render(){
      this.panel?.remove();this.frame=null;this.ready=false;
      if(!this.card)return;
      const data=view(this.card,this.en);
      const panel=this.panel=el('section','sv-panel');
      const heading=el('div','sv-header');
      const toggle=el('button','sv-toggle',data.title);
      toggle.type='button';
      toggle.setAttribute('aria-expanded',String(!this.folded));
      toggle.onclick=()=>{
        this.folded=!this.folded;
        toggle.setAttribute('aria-expanded',String(!this.folded));
        body.hidden=this.folded;
      };
      heading.append(toggle);
      const body=el('div','sv-body');
      panel.append(heading,body);
      this.anchor.before(panel);
      body.hidden=this.folded;
      const size=this.watch?2:5;
      const first=this.page*size;
      const rows=data.rows.slice(first,first+size);
      const empty=this.en?'No appointments found':'Geen afspraken gevonden';
      const fallback=this.fallback=el('div','sv-fallback');
      if(!rows.length)fallback.textContent=empty;
      for(const row of rows){
        const line=el('div','sv-row');
        line.append(el('strong','',row[0]),el('span','',row[1]));
        fallback.append(line);
      }
      if(data.subtitle)body.append(el('small','',data.subtitle));
      body.append(fallback);
      if(data.rows.length>size){
        const nav=el('div','sv-pager');
        const move=(step,label)=>{
          const b=el('button','',step<0?'‹':'›');
          b.setAttribute('aria-label',label);b.type='button';
          b.disabled=step<0?first===0:first+size>=data.rows.length;
          b.onclick=()=>{this.page+=step;this.render();this.panel.querySelectorAll('.sv-pager button')[step<0?0:1]?.focus({preventScroll:true});};
          return b;
        };
        nav.append(move(-1,this.en?'Previous':'Vorige'),el('span','',(first+1)+'–'+(first+rows.length)+' / '+data.rows.length),
          move(1,this.en?'Next':'Volgende'));
        body.append(nav);
      }
      // Watch-sized viewports keep a compact text layout without horizontal panning.
      if(this.watch && window.innerWidth<350)return;
      this.source='root = Card(['+(rows.length?
        'Table(['+data.labels.map((label,i)=>column(label,rows.map(row=>row[i]))).join(',')+'])':
        'TextContent('+quote(empty)+')')+'])';
      const frame=this.frame=el('iframe','sv-frame');
      frame.title=data.title;frame.setAttribute('sandbox','allow-scripts');
      frame.referrerPolicy='no-referrer';
      frame.src=new URL('static/interactive-ui/openui.html?v=voice1',document.baseURI).href;
      fallback.after(frame);
    }
    send(msg){this.frame?.contentWindow?.postMessage({iui:1,...msg},'*');}
    theme(){
      if(!this.ready)return;
      const theme=typeof _iui!=='undefined'?_iui.themeMessage():{type:'theme',mode:'dark'};
      this.send(theme);
    }
    receive(e){
      if(!this.frame||e.source!==this.frame.contentWindow||e.origin!=='null'||e.data?.iui!==1)return;
      const msg=e.data;
      if(msg.type==='ready'){
        this.ready=true;
        this.theme();
        this.send({type:'kit',kit:'openui',final:true,lang:this.en?'en':'nl',spec:{source:this.source}});
      }else if(msg.type==='height'&&Number.isFinite(msg.height)&&msg.height>20){
        this.frame.style.height=Math.min(480,msg.height)+'px';
        this.frame.classList.add('sv-ready');
        this.fallback.hidden=true;
      }else if(msg.type==='error'){
        this.frame.remove();this.frame=null;this.fallback.hidden=false;
      }
    }
    detach(){
      this.observer?.disconnect();this.visible=false;
      this.movie?.pause();this.movie?.remove();this.movie=null;
      this.poster?.remove();this.panel?.remove();this.frame=null;
      this.badge?.classList.remove('sv-host');
      if(this.badge)delete this.badge.dataset.voiceState;
      if(this.badge?.classList.contains('sv-portrait'))this.badge.remove();
    }
    destroy(){
      this.detach();this.card=null;this.source='';
      this.themeObserver.disconnect();
      window.removeEventListener('message',this.onMessage);
      document.removeEventListener('visibilitychange',this.onVisibility);
      this.reduce.removeEventListener('change',this.onVisibility);
    }
  }
  window.SynthVoiceDisplay=SynthVoiceDisplay;
})();
