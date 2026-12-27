/* A presentation of canonical activity_scene_v1 rows. No event subscription,
   timers, task storage, or inferred completion from elapsed time. */
(function(){
  'use strict';
  const text=(key,...args)=>t('work_steps_'+key,...args);
  function state(row,tc,settled){
    if(tc.is_error)return 'failed';
    const raw=String(row.status||'').toLowerCase();
    if(['cancelled','canceled','interrupted','stopped'].includes(raw))return 'stopped';
    if(['waiting_approval','pending_approval'].includes(raw))return 'waiting';
    if(raw==='queued')return 'queued';
    // A finished parent call does not imply its asynchronous helper finished.
    if(tc.name==='subagent_progress'&&window.SynPulseFriendlyTools){
      const status=window.SynPulseFriendlyTools.describe(tc).state;
      return status==='last_seen'?'unknown':status;
    }
    if(['completed','done','success'].includes(raw))return 'done';
    if(['running','pending'].includes(raw))return settled?'unknown':'running';
    if(row.tool?.done===true)return 'done';
    return 'unknown';
  }
  // Only live compact turns use this path. Scope identity to the actual list,
  // never to an ordinal or a global call id. Nothing is serialized into HTML.
  const rendered=new WeakMap();
  function align(parent,nodes){
    const kept=new Set(nodes);
    for(const child of Array.from(parent.children)){
      if(!kept.has(child))child.remove();
    }
    let cursor=parent.firstElementChild;
    for(const node of nodes){
      if(node!==cursor) parent.insertBefore(node,cursor);
      cursor=node.nextElementSibling;
    }
  }
  function updateCard(node,fresh){
    const header=node.querySelector('.tool-card-header');
    const next=fresh.querySelector('.tool-card-header');
    if(!header||!next)return fresh;
    const card=header.closest('.tool-card');
    const open=card.classList.contains('open');
    const incoming=next.closest('.tool-card');
    for(const name of node.getAttributeNames()){
      if(!fresh.hasAttribute(name))node.removeAttribute(name);
    }
    for(const attr of fresh.attributes)node.setAttribute(attr.name,attr.value);
    card.className=incoming.className;
    node._tcData=fresh._tcData;
    // Removing tabindex even momentarily blurs the focused button.
    if(!next.hasAttribute('onclick')){
      for(const name of ['onclick','role','tabindex','aria-expanded'])header.removeAttribute(name);
    }
    for(const attr of next.attributes)header.setAttribute(attr.name,attr.value);
    header.replaceChildren(...next.childNodes);
    const detail=card.querySelector('.tool-card-detail');
    const content=incoming.querySelector('.tool-card-detail');
    if(content && detail){
      const previous=detail.querySelector('.step-mail-list') ? detail._stepMarkup : detail.innerHTML;
      if(previous!==content.innerHTML)detail.replaceChildren(...content.childNodes);
    }else if(content)card.append(content);
    else detail?.remove();
    card.classList.toggle('open',open&&!!content);
    return node;
  }
  window.reconcileWorkSteps=function(list,rows,opts){
    const previous=rendered.get(list)||new Map();
    const next=new Map(),blocks=[],runs=new Map();
    const wrappers=Array.from(list.children).filter(el=>el.hasAttribute('data-worklog-tools'));
    let run=null;
    for(const row of rows){
      if(row.role!=='tool'){
        const node=_anchorSceneNodeForRow(row,opts);
        if(node){run=null;blocks.push(node);}
        continue;
      }
      const key=_anchorSceneToolRowLogicalKey(row)||row.row_id||row.event_id||row.local_id;
      const saved=key&&previous.get(key);
      const signature=JSON.stringify([row,document.documentElement.lang,window._friendlyToolRows]);
      let node=saved?.node;
      if(!node||saved.signature!==signature){
        const fresh=_anchorSceneNodeForRow(row,opts);
        if(!fresh)continue;
        node=node?updateCard(node,fresh):fresh;
      }
      if(key)next.set(key,{node,signature});
      if(!run){
        run=wrappers[runs.size]||document.createElement('div');
        if(!run.hasAttribute('data-worklog-tools')){
          run.className='wl-step-tools tool-worklog-tools';
          run.setAttribute('data-worklog-tools','1');
        }
        blocks.push(run);
        runs.set(run,[]);
      }
      runs.get(run).push(node);
    }
    for(const [wrapper,nodes] of runs)align(wrapper,nodes);
    align(list,blocks);
    rendered.set(list,next);
    return blocks.length>0;
  };
  // Render only preview data already supplied for this row. Incomplete JSON
  // (including truncated tool output) keeps its original text presentation.
  function mailDetails(node){
    const detail=node.querySelector('.tool-card-detail');
    if(!detail||detail.querySelector('.step-mail-list'))return;
    const tc=node._tcData;
    if(!tc?.snippet||tc.is_error||tc.done===false||tc.is_diff)return;
    const app=window.SynthPulseConnectorIcons?.forTool(tc);
    if(app?.key!=='google-mail'&&app?.key!=='outlook')return;
    let data=tc.snippet;
    if(typeof data==='string'){
      if(data.length>16000||!/^\s*[\[{]/.test(data))return;
      try{data=JSON.parse(data);}catch{return;}
    }
    const source=data?.data??data?.result??data;
    const items=Array.isArray(source)?source:source?.messages??source?.threads??source?.results??source?.value;
    if(!Array.isArray(items)||!items.length||items.length>50)return;
    const clean=value=>typeof value==='string'?value.trim():'';
    const rows=items.map(item=>{
      const headers=item?.payload?.headers;
      const field=key=>Array.isArray(headers)?headers.find(h=>String(h?.name).toLowerCase()===key)?.value:'';
      const subject=clean(item?.subject)||clean(field('subject'));
      const sender=clean(item?.from?.emailAddress?.name)||clean(item?.from)||clean(item?.sender)||clean(field('from'));
      const preview=clean(item?.snippet)||clean(item?.bodyPreview)||clean(item?.preview);
      return {subject,sender,preview};
    });
    if(rows.some(row=>!row.subject))return;
    const nl=window.SynPulseFriendlyTools?.lang()==='nl';
    const make=(tag,cls,label)=>{
      const el=document.createElement(tag);
      el.className=cls;
      if(label)el.textContent=label;
      return el;
    };
    const list=make('div','step-mail-list');
    const query=Array.from(detail.querySelectorAll('.tool-arg-pair')).find(el=>
      /^(query|q|search)$/i.test(el.querySelector('.tool-arg-key')?.textContent)
    )?.querySelector('.tool-arg-val')?.textContent;
    const noun=nl?(rows.length===1?'mail':'mails'):(rows.length===1?'message':'messages');
    list.append(make('div','step-mail-count',rows.length+' '+noun+(query?(nl?' over ':' for ')+'‘'+query+'’':'')));
    for(const {subject,sender,preview} of rows){
      const expand=!!(preview||sender);
      const entry=make(expand?'details':'div','step-mail');
      const line=make(expand?'summary':'div','step-mail-line');
      const icon=make('span','step-envelope');
      icon.setAttribute('aria-hidden','true');
      line.append(icon,make('span','step-mail-subject',subject));
      if(sender)line.append(make('span','step-sender',sender.split('<')[0].trim()||sender));
      entry.append(line);
      if(expand){
        const body=make('div','step-mail-body');
        if(sender)body.append(make('strong','',sender));
        if(preview)body.append(make('div','',preview));
        entry.append(body);
      }
      list.append(entry);
    }
    // Preserve the full original inputs and the existing Show more control.
    detail._stepMarkup=detail.innerHTML;
    const raw=make('details','step-original');
    raw.append(make('summary','',nl?'Technische details':'Technical details'),...detail.childNodes);
    detail.append(list,raw);
  }
  // Only structured file inputs of this operation, never arbitrary text or URLs
  // from tool output. The session file route enforces workspace/upload access.
  function imageInputs(value){
    if(Array.isArray(value))return value.slice(0,32);
    // Compact stream snapshots stringify Python lists. Accept only complete
    // lists of simple quoted paths. Never evaluate provider-supplied strings.
    if(typeof value==='string'&&value.length<=4096&&value.startsWith('[')){
      try{
        const list=JSON.parse(value);
        return Array.isArray(list)?list.slice(0,32):[];
      }catch{
        if(/^\[\s*'[^'\\]+'(?:\s*,\s*'[^'\\]+')*\s*\]$/.test(value)){
          return Array.from(value.matchAll(/'([^'\\]+)'/g),match=>match[1]).slice(0,32);
        }
        return [];
      }
    }
    return [value];
  }
  // A settled card can have only the short argument snapshot. Recover
  // a truncated image_url only from the same assistant call in this chat.
  function visionArgs(tc){
    const args=tc.args||{}, id=tc.tid||tc.id;
    if(tc.name!=='vision_analyze'||!id||!Array.isArray(S.messages)||
        (args.image_url&&!String(args.image_url).endsWith('...')))return args;
    const prefix=String(args.image_url||'').replace(/\.\.\.$/,'');
    for(let i=S.messages.length-1;i>=0;i--){
      const m=S.messages[i];
      if(m?.role!=='assistant'||!Array.isArray(m.tool_calls))continue;
      const call=m.tool_calls.find(c=>(c?.id||c?.call_id)===id&&c?.function?.name===tc.name);
      if(!call)continue;
      const raw=call.function.arguments;
      try{
        const full=typeof raw==='string'?JSON.parse(raw):raw;
        if(typeof full?.image_url==='string'&&full.image_url.startsWith(prefix)){
          return {...args,image_url:full.image_url};
        }
      }catch{/* Partial tool input. Wait for the next update. */}
      break;
    }
    return args;
  }
  // Keep the preview outside the collapsible arguments. The worklog itself
  // remains the lazy-load boundary, including when restoring a settled turn.
  function stepImages(node,tc){
    const previous=node.querySelector(':scope > .step-images');
    const session=typeof S!=='undefined'&&S.session;
    if(!tc||tc.is_error||typeof session?.session_id!=='string'||!session.session_id){
      previous?.remove();
      return;
    }
    const paths=new Set(),a=visionArgs(tc);
    const workspace=String(session.workspace||'').replace(/\/+$/,'');
    const uploadDir='/attachments/'+session.session_id.replace(/[^\w.-]/g,'_').slice(0,120)+'/';
    for(const key of ['path','paths','file','files','file_path','file_paths','image','images','image_path','image_paths','image_url','image_urls','image_source','source','url','input_image','input_images']){
      for(const value of imageInputs(a[key])){
        let path=typeof value==='string'?value:value?.path||value?.url||value?.image_url?.url||value?.image_url;
        if(typeof path!=='string'||path.length>2048||!/\.(png|jpe?g|gif|webp|avif)$/i.test(path))continue;
        if(/[\\:\x00-\x1f?#]/.test(path)||path.startsWith('//')||path.split('/').includes('..'))continue;
        const upload=path.includes('/attachments/');
        if(upload&&!path.startsWith(uploadDir,path.indexOf('/attachments/')))continue;
        if(workspace&&path.startsWith(workspace+'/'))path=path.slice(workspace.length+1);
        else if(path.startsWith('/')){
          // Hermes vision also consumes local screenshots and cached images
          // outside the workspace. Use the existing authenticated media route.
          const cache=/^\/(?:[^/]+\/)*\.hermes\/(?:profiles\/([\w.-]+)\/)?cache\/(?:scratch|images|screenshots)\//.exec(path);
          if(!upload&&(!cache||(cache[1]&&cache[1]!==session.profile)))continue;
        }
        if(path.startsWith('~'))continue;
        paths.add(path.replace(/^\.\//,''));
        if(paths.size>=12)break;
      }
      if(paths.size>=12)break;
    }
    if(!paths.size){previous?.remove();return;}
    if(previous&&previous.dataset.session===session.session_id&&
        previous.children.length===paths.size&&
        Array.from(paths).every((path,i)=>previous.children[i].dataset.path===path))return;
    const nl=window.SynPulseFriendlyTools?.lang()==='nl';
    const strip=document.createElement('div');
    strip.className='step-images';
    strip.dataset.session=session.session_id;
    for(const path of paths){
      const button=document.createElement('button');
      button.type='button';
      button.className='step-image';
      button.dataset.path=path;
      button.title=path.split('/').pop();
      button.setAttribute('aria-label',(nl?'Vergroot ':'Enlarge ')+button.title);
      button.setAttribute('aria-haspopup','dialog');
      button.innerHTML=li('plus',14);
      strip.append(button);
    }
    if(previous)previous.replaceWith(strip);
    else node.append(strip);
  }
  function loadStepImages(root){
    for(const strip of root.querySelectorAll('.step-images')){
      if(strip.dataset.session!==S.session?.session_id)continue;
      for(const button of strip.querySelectorAll('.step-image:not(:has(img)):not(:disabled)')){
        const img=document.createElement('img');
        img.alt=button.title;
        img.decoding='async';
        const path=button.dataset.path;
        const endpoint=path.startsWith('/')?'api/media?inline=1&':'api/file/raw?';
        img.src=endpoint+'session_id='+encodeURIComponent(strip.dataset.session)+'&path='+encodeURIComponent(path);
        button.prepend(img);
      }
    }
  }
  document.addEventListener('error',event=>{
    const button=event.target.closest?.('.step-image');
    if(!button)return;
    button.disabled=true;
    button.textContent=window.SynPulseFriendlyTools?.lang()==='nl'?'Geen preview':'No preview';
    button.setAttribute('aria-label',button.textContent+' '+button.title);
  },true);
  document.addEventListener('click',event=>{
    const thumb=event.target.closest?.('.step-image');
    if(thumb){
      const strip=thumb.closest('.step-images');
      if(!strip||strip.dataset.session!==S.session?.session_id)return;
      const images=Array.from(strip.querySelectorAll('img'));
      const img=thumb.querySelector('img');
      if(img)_openImgLightboxWithNav(img.src,img.alt,images,images.indexOf(img));
      return;
    }
    const header=event.target.closest?.('.tool-card-header,.tool-worklog-summary');
    if(header){
      const group=header.closest('.tool-worklog-group.open');
      if(group)loadStepImages(group);
    }
  });
  function updateText(el,value){
    if(el.textContent!==value)el.textContent=value;
  }
  // The same local line icon represents a task in the live title and the history.
  // Connector artwork and handoff avatars take precedence over generic actions.
  const glyphs={
    code:'terminal',shell:'terminal',opencode:'terminal',image:'image',vision:'image',
    read:'file-text',write:'file-pen',list:'folder',search:'search',web:'globe',browser:'globe',
    process:'cpu',todo:'list-todo',memory:'brain',skill:'book-open',schedule:'clock',
    voice:'audio-lines',message:'message-square',clarify:'message-square',tools:'wrench',
    calendar:'calendar',mail:'message-square',drive:'folder',notion:'book-open',crm:'user',
    delegate:'bot',subagent:'shuffle'
  };
  function actionGlyph(tc){
    if(!tc)return;
    const family=window.SynPulseFriendlyTools?.family(tc);
    if(family==='handoff')return;
    return glyphs[family]||(/^mcp[_.]/.test(tc.name)?'plug':'wrench');
  }
  function putGlyph(slot,name,before=null){
    if(!slot||!name||slot.querySelector('.step-glyph')?.dataset.icon===name)return;
    const glyph=document.createElement('span');
    glyph.className='step-glyph';
    glyph.dataset.icon=name;
    glyph.setAttribute('aria-hidden','true');
    glyph.innerHTML=li(name,17);
    if(before){slot.querySelector('.step-glyph')?.remove();slot.insertBefore(glyph,before);}
    else slot.replaceChildren(glyph);
  }
  function liveTitle(header,active,app,glyph){
    let title=header.querySelector('.work-step-title');
    const icon=header.querySelector('.step-app-icon');
    if(!active||!app)icon?.remove();
    if(!active||app||!glyph)header.querySelector('.step-glyph')?.remove();
    if(!active){title?.remove();return;}
    if(!title){
      title=document.createElement('span');
      title.className='work-step-title';
      title.setAttribute('aria-live','polite');
      header.insertBefore(title,header.querySelector('.tool-worklog-label'));
    }
    if(app){
      if(icon?.getAttribute('src')!==app.src){
        icon?.remove();
        header.insertBefore(window.SynthPulseConnectorIcons.image(app,active),title);
      }else if(title.textContent!==active){
        icon.alt=active.includes(app.name)?'':app.name;
      }
    }
    if(!app&&glyph)putGlyph(header,glyph,title);
    if(title.textContent===active)return;
    title.textContent=active;
    if(window.matchMedia('(prefers-reduced-motion: no-preference)').matches){
      // Let the continuous CSS highlight keep its phase across updates.
      title.getAnimations().find(animation=>animation.id==='step-entry')?.cancel();
      title.animate([{opacity:.4,transform:'translateY(2px)'},{opacity:1,transform:'none'}],
        {id:'step-entry',duration:180,easing:'ease-out'});
    }
  }
  function compactByDefault(group,header,rows){
    // Never auto-hide a question, prose or a user's explicitly opened details.
    if(!group.hasAttribute('data-live-anchor-scene-owner'))return;
    if(_worklogDetailsExpandedDefault() || typeof _liveActivityUserExpanded==='boolean' ||
       _readActivityDisclosureState(group.dataset.activityDisclosureKey))return;
    const compact=rows.length>0&&rows.every(row=>row.role==='tool');
    if(!compact && !group.hasAttribute('data-step-auto-fold'))return;
    if(compact&&(group.querySelector('.tool-card.open')||group.contains(document.activeElement)))return;
    group.toggleAttribute('data-step-auto-fold',compact);
    group.classList.toggle('tool-call-group-collapsed',compact);
    group.classList.toggle('open',!compact);
    header.setAttribute('aria-expanded',String(!compact));
  }
  function label(summary){
    const counts=JSON.parse(summary.dataset.stepCounts||'{}');
    const total=Object.values(counts).reduce((sum,n)=>sum+n,0);
    const group=summary.closest('[data-anchor-scene-owner]');
    const elapsed=group?.querySelector('.tool-worklog-label');
    if(elapsed){
      updateText(elapsed,(group.hasAttribute('data-live-anchor-scene-owner')?_activityProcessedElapsedLabel(group):_activitySettledProcessedLabel(group))||t('processed_elapsed',''));
      elapsed.dataset.sweepLabel=elapsed.textContent;
    }
    updateText(summary,[text(total===1?'one':'many',total),...['waiting','running','queued','failed','stopped','unknown','done'].filter(key=>counts[key]).map(key=>text(key,counts[key]))].join(' · '));
  }
  window.syncWorkStepOverview=function(group,rows,opts){
    const tools=rows.filter(row=>row.role==='tool');
    const header=group.querySelector('.tool-call-group-summary');
    if(!header)return;
    let summary=header.querySelector('.work-step-summary');
    if(!tools.length){
      summary?.remove();
      liveTitle(header,'');
      compactByDefault(group,header,rows);
      return;
    }
    const counts={};
    // Collapsed history keeps rows lazy. Reconcile result errors once per
    // summary instead of rescanning the transcript for every tool.
    const toolOpts=opts?.settled?{...opts,historyErrors:_toolResultErrorsByTid(S.messages)}:opts;
    const statuses=[];
    let active='',app,glyph;
    for(const row of tools){
      const tc=_anchorSceneToolCallFromRow(row,toolOpts);
      const status=state(row,tc,!!opts?.settled);
      statuses.push(status);
      if(status==='running'&&!opts?.settled&&group.hasAttribute('data-live-anchor-scene-owner')){
        const friendly=_friendlyToolInfo(tc);
        app=window.SynthPulseConnectorIcons?.forTool(tc);
        glyph=app?null:actionGlyph(tc);
        active=friendly?.title||_toolActionLabelText(tc,{generic:true,limit:64});
      }
      counts[status]=(counts[status]||0)+1;
    }
    compactByDefault(group,header,rows);
    if(counts.failed||counts.waiting)liveTitle(header,'');
    else liveTitle(header,active,app,glyph);
    if(!summary){summary=document.createElement('span');summary.className='work-step-summary';header.insertBefore(summary,header.querySelector('.tool-call-group-chevron'));}
    summary.dataset.stepCounts=JSON.stringify(counts);label(summary);
    group.querySelectorAll('[data-anchor-row-role="tool"]').forEach((node,index)=>{
      const target=node.querySelector('.tool-card-header');if(!target)return;
      if(target.querySelector('.step-app-icon'))mailDetails(node);
      else putGlyph(target.querySelector('.tool-card-icon'),actionGlyph(node._tcData));
      const tc=node._tcData;
      if(tc&&['image','vision','read'].includes(window.SynPulseFriendlyTools?.family(tc))){
        stepImages(node,tc);
      }else node.querySelector(':scope > .step-images')?.remove();
      let number=target.querySelector('.work-step-number');
      if(!number){number=document.createElement('span');number.className='work-step-number';target.prepend(number);}
      const status=statuses[index]||'unknown';
      if(node.dataset.stepState!==status)node.dataset.stepState=status;
      updateText(number,String(index+1));number.setAttribute('aria-label',text('number',index+1));
      if(target.hasAttribute('onclick')){
        target.setAttribute('role','button');target.tabIndex=0;
        target.setAttribute('aria-expanded',String(target.closest('.tool-card').classList.contains('open')));
      }
    });
    if(group.classList.contains('open'))loadStepImages(group);
  };
  window.syncWorkStepsLocale=function(){
    document.querySelectorAll('.work-step-summary').forEach(label);
    document.querySelectorAll('.work-step-number').forEach(number=>number.setAttribute('aria-label',text('number',number.textContent)));
  };
  // Existing click toggles remain authoritative and survive cached HTML restore.
  document.addEventListener('keydown',event=>{
    // Transparent Stream already handles these keys on its own header.
    if(event.defaultPrevented)return;
    const header=event.target.closest?.('.tool-card-header[role="button"]');
    if(header===event.target&&(event.key==='Enter'||event.key===' ')){
      event.preventDefault();if(!event.repeat)header.click();
    }
  });
  document.addEventListener('click',event=>{
    const step=event.target.closest?.('.tool-card-header[role="button"]');
    if(step)step.setAttribute('aria-expanded',String(step.closest('.tool-card').classList.contains('open')));
  });
})();
