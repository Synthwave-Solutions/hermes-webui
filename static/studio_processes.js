/* Named process maps live alongside the playbook library. Nodes keep only a playbook ID. */
(() => {
  'use strict';
  const state = { active: false, id: '', draft: null, pending: false, list: false, dept: '', atlas: false, branch: '', pendingBook: '' };
  const t = (nl, en) => String(document.documentElement.lang || 'nl').startsWith('en') ? en : nl;
  const h = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const btn = (action, label, value = '', cls = 'sm-btn') => '<button type="button" class="'+cls+'" data-flow="'+action+'" data-id="'+h(value)+'">'+h(label)+'</button>';
  const mapTitle = () => t('Proceskaarten','Process maps');
  const bookTitle = () => t('Playbooks','Playbooks');
  const byId = books => new Map(books.map(b => [b.id,b]));
  const publicBooks = books => books.filter(b => b.status === 'published' && b.visibility === 'org');
  const area = b => b?.category || b?.team || t('Organisatie','Organisation');
  const colors = {Commercieel:'#1599c5',Delivery:'#7763db',Tech:'#547fde',Finance:'#169887',Marketing:'#c65d8b',Management:'#b17e38'};
  function reset(){ Object.assign(state,{active:false,id:'',draft:null,list:false,dept:'',atlas:false,branch:'',pendingBook:''}); }

  // Ignore only DFS back edges for ranking. The diagram still draws those as return arrows.
  function layers(map){
    const outgoing = new Map(map.nodes.map(id => [id,[]]));
    const incoming = new Set();
    for(const e of map.edges){outgoing.get(e.from).push(e.to);incoming.add(e.to);}
    const visiting = new Set(), seen = new Set(), order = [], back = new Set();
    function visit(id){
      if(seen.has(id))return;
      visiting.add(id);
      for(const to of outgoing.get(id)){
        if(visiting.has(to))back.add(id+':'+to);
        else visit(to);
      }
      visiting.delete(id);seen.add(id);order.push(id);
    }
    map.nodes.filter(id=>!incoming.has(id)).forEach(visit);map.nodes.forEach(visit);
    const rank = new Map(map.nodes.map(id=>[id,0]));
    for(const id of order.reverse())for(const to of outgoing.get(id)){
      if(!back.has(id+':'+to))rank.set(to,Math.max(rank.get(to),rank.get(id)+1));
    }
    const result = [];
    for(const id of map.nodes)(result[rank.get(id)] ||= []).push(id);
    return result;
  }
  function withOutcomes(map){
    const ends = new Map((map.outcomes || []).map((o,i) => ['end-'+i,o]));
    return {ends,nodes:[...map.nodes,...ends.keys()],edges:[...map.edges,...[...ends].map(([to,o])=>({from:o.from,to,label:''}))]};
  }
  function miniature(map){
    map=withOutcomes(map);
    const rows=layers(map), loc=new Map();
    rows.forEach((row,i)=>row.forEach((id,j)=>loc.set(id,[12+(rows.length===1?58:116*i/(rows.length-1)),8+(row.length===1?12:24*j/(row.length-1))])));
    return '<svg class="pf-mini" aria-hidden="true" viewBox="0 0 140 40">'+map.edges.map(e=>{
      const [x,y]=loc.get(e.from),[a,b]=loc.get(e.to),mid=(x+a)/2;
      return '<path d="M'+x+' '+y+' C'+mid+' '+y+' '+mid+' '+b+' '+a+' '+b+'"/>';
    }).join('')+[...loc.values()].map(([x,y])=>'<circle cx="'+x+'" cy="'+y+'" r="3.6"/>').join('')+'</svg>';
  }

  class FlowDiagram extends HTMLElement {
    connectedCallback(){
      this.observer=new ResizeObserver(()=>this.draw());
      this.observer.observe(this);
      this.querySelectorAll('[data-node]').forEach(n=>this.observer.observe(n));
      this.draw();
    }
    disconnectedCallback(){this.observer?.disconnect();}
    draw(){
      const svg=this.querySelector('svg'), origin=this.getBoundingClientRect();
      if(!svg||!origin.width)return;
      const nodes=new Map([...this.querySelectorAll('[data-node]')].map(el=>{
        const r=el.getBoundingClientRect();
        return [el.dataset.node,{x:r.left-origin.left+r.width/2,y:r.top-origin.top,b:r.bottom-origin.top,left:r.left-origin.left,rank:Number(el.dataset.rank)}];
      }));
      const edges=JSON.parse(this.dataset.edges);
      let paths='<defs><marker id="pf-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L9,5 L0,10 z"/></marker></defs>';
      edges.forEach((e,i)=>{
        const a=nodes.get(e.from),b=nodes.get(e.to);
        if(!a||!b)return;
        const y=a.b+2, end=b.y-4, mid=(y+end)/2;
        const adjacent=b.rank===a.rank+1;
        const rail=8+6*(i%4);
        const path=adjacent?'M'+a.x+' '+y+' C'+a.x+' '+mid+' '+b.x+' '+mid+' '+b.x+' '+end:
          'M'+a.x+' '+y+' v10 Q'+a.x+' '+(y+16)+' '+(a.x-7)+' '+(y+16)+' H'+rail+' V'+(end-13)+' H'+(b.x-6)+' Q'+b.x+' '+(end-13)+' '+b.x+' '+(end-6)+' V'+end;
        paths+='<path class="pf-wire" d="'+path+'" marker-end="url(#pf-arrow)"/>';
      });
      svg.innerHTML=paths;
    }
  }
  customElements.define('sp-flow-diagram',FlowDiagram);

  const atlasTitle = () => t('Organisatiekaart','Organisation map');
  const deptName = row => row.key==='commercieel' ? 'Sales' : row.key==='_unassigned' ? t('Zonder afdeling','Unassigned') : row.name;
  function routeHref(view, department='', book=''){
    const params = new URLSearchParams({studio_process:view});
    if(department) params.set('department',department);
    if(book) params.set('playbook',book);
    return '?'+params;
  }
  function currentRoute(book=''){
    return routeHref(state.id || (state.atlas?'organization':state.active?'catalog':'library'),state.branch,book);
  }
  function writeRoute(book=''){
    const href=currentRoute(book);
    if(location.search!==href) history.pushState(null,'',href);
  }
  const navlink = (action,label,id,href,cls) => '<a class="'+cls+'" data-flow="'+action+'" data-id="'+h(id)+'" href="'+h(href)+'">'+h(label)+'</a>';
  function atlasView(departments,maps,books){
    const department=departments.find(row=>row.key===state.branch);
    if(!department){
      const depts=[...departments].sort((a,b)=>deptName(a).localeCompare(deptName(b)));
      const total=new Set(depts.flatMap(d=>d.processes)).size;
      return '<div class="pf-heading"><h2>'+atlasTitle()+'</h2></div><div class="pa-tree"><div class="pa-root"><strong>'+t('Organisatie','Organisation')+'</strong><small>'+depts.length+' '+t('afdelingen','departments')+' · '+total+' '+t('processen','processes')+'</small></div>'+
        '<div class="pa-branches">'+depts.map(d=>'<a class="pa-branch" style="--pa-ink:'+(colors[d.name]||'var(--accent)')+'" href="'+h(routeHref('organization',d.key))+'" data-flow="department" data-id="'+h(d.key)+'"><strong>'+h(deptName(d))+'</strong><small>'+d.processes.length+' '+t('processen','processes')+' · '+d.playbooks.length+' playbooks</small><span aria-hidden="true">›</span></a>').join('')+'</div></div>';
    }
    const title=deptName(department), index=byId(books), assigned=new Set(department.processes);
    const inventory=department.playbooks.map(id=>index.get(id)).filter(Boolean).sort((a,b)=>a.title.localeCompare(b.title));
    return '<div class="pf-top">'+navlink('atlas','← '+atlasTitle(),'',routeHref('organization'),'sm-btn')+'</div><div class="pf-heading"><h2>'+h(title)+'</h2></div><section class="pa-section"><h3>'+t('Processen','Processes')+' <small>'+assigned.size+'</small></h3>'+
      (assigned.size?'<div class="pf-catalog">'+maps.filter(m=>assigned.has(m.id)).map(m=>mapCard(m,index)).join('')+'</div>':'<p class="om-intro">'+t('Deze afdeling heeft nog geen gekoppeld proces.','No process linked to this department yet.')+'</p>')+'</section><details class="pa-books"'+(assigned.size?'':' open')+'><summary>'+t('Alle playbooks','All playbooks')+' <small>'+inventory.length+'</small></summary><div>'+inventory.map(b=>navlink('open',b.title,b.id,currentRoute(b.id),'pf-inline')).join('')+'</div></details>';
  }
  function mapCard(m,index){
    const depts=[...new Set(m.nodes.map(id=>area(index.get(id))))];
    return '<a class="pf-map-card" data-flow="map" data-id="'+h(m.id)+'" href="'+h(routeHref(m.id,state.branch))+'">'+miniature(m)+'<strong>'+h(m.title)+'</strong>'+
      (m.result?'<span>'+h(m.result)+'</span>':'')+'<small>'+m.nodes.length+' playbooks · '+h(depts.join(' / '))+'</small></a>';
  }
  function nav(){
    return '<div class="om-seg pf-nav">'+btn('library',bookTitle(),'','pf-tab'+(!state.active?' selected':''))+navlink('atlas',atlasTitle(),'',routeHref('organization'),'pf-tab'+(state.active&&state.atlas?' selected':''))+btn('maps',mapTitle(),'','pf-tab'+(state.active&&!state.atlas?' selected':''))+'</div>';
  }
  function mapList(maps,books){
    const index=byId(books);
    const departments=[...new Set(maps.flatMap(m=>m.nodes.map(id=>area(index.get(id)))))].sort();
    const shown=maps.filter(m=>!state.dept||m.nodes.some(id=>area(index.get(id))===state.dept));
    const filter=departments.length?'<label class="pf-dept-filter">'+t('Afdeling','Department')+' <select class="om-select" data-pf-department><option value="">'+t('Alle afdelingen','All departments')+'</option>'+departments.map(d=>'<option '+(state.dept===d?'selected ':'')+'value="'+h(d)+'">'+h(d)+'</option>').join('')+'</select></label>':'';
    return '<div class="pf-heading"><h2>'+mapTitle()+'</h2>'+btn('new',t('+ Nieuwe proceskaart','+ New process map'),'','sm-btn primary')+'</div>'+
      filter+(shown.length?'<div class="pf-catalog">'+shown.map(m=>mapCard(m,index)).join('')+'</div>':'<p class="om-intro">'+t('Maak een proceskaart en verbind de playbooks die samen één resultaat opleveren.','Create a map and connect the playbooks that deliver one outcome.')+'</p>');
  }
  function nodeButton(id,index,rank,condition,codes){
    const b=index.get(id);
    return '<button type="button" class="pf-node" data-flow="open" data-id="'+h(id)+'" data-node="'+h(id)+'" data-rank="'+rank+'" style="--pf-ink:'+(colors[area(b)]||'#318aa3')+'">'+
      (condition?'<small class="pf-condition">'+h(condition)+'</small>':'')+'<small class="pf-dept">'+h(area(b))+(codes?.length?' · '+h(codes.join(' / ')):'')+'</small><strong>'+h(b?.title)+'</strong></button>';
  }
  function diagram(map,books){
    const index=byId(books);
    const bindings=map.bindings || {};
    map=withOutcomes(map);
    const rows=layers(map),hasLabels=map.edges.some(e=>e.label);
    const endTitle=t('Eindpunt','Outcome');
    const list='<ol class="pf-route-list">'+rows.flat().filter(id=>!map.ends.has(id)).map(id=>{
      const out=map.edges.filter(e=>e.from===id);
      return '<li>'+btn('open',index.get(id)?.title,id,'pf-list-node')+'<small>'+h(area(index.get(id)))+'</small>'+
        (out.length?'<ul>'+out.map(e=>map.ends.has(e.to)?'<li>✓ '+h(map.ends.get(e.to).label)+'</li>':'<li>'+h(e.label||t('Vervolg','Next'))+' → '+btn('open',index.get(e.to)?.title,e.to,'pf-inline')+'</li>').join('')+'</ul>':'')+'</li>';
    }).join('')+'</ol>';
    const graph='<div class="pf-scroll" tabindex="0" aria-label="'+mapTitle()+'"><sp-flow-diagram data-edges="'+h(JSON.stringify(map.edges))+'" style="--pf-lanes:'+Math.max(1,...rows.map(r=>r.length))+'"><svg aria-hidden="true" class="pf-lines"></svg>'+
      rows.map((row,i)=>'<div class="pf-rank">'+row.map(id=>{
        if(map.ends.has(id))return '<div class="pf-node pf-end" data-node="'+h(id)+'" data-rank="'+i+'"><small>✓ '+endTitle+'</small><strong>'+h(map.ends.get(id).label)+'</strong></div>';
        const incoming=map.edges.filter(e=>e.to===id&&e.label);
        const labels=incoming.map(e=> (incoming.length>1?index.get(e.from)?.title+' · ':'')+e.label).join(' / ');
        return nodeButton(id,index,i,hasLabels&&labels,bindings[id]);
      }).join('')+'</div>').join('')+'</sp-flow-diagram></div>';
    return '<div class="pf-visual'+(state.list?' pf-list-mode':'')+'">'+graph+list+'</div>';
  }
  function enginePanel(map, id){
    const codes = id ? map?.bindings?.[id] : [...new Set(Object.values(map?.bindings || {}).flat())];
    return codes?.length ? '<sp-delivery-project data-codes="'+h(codes.join(','))+'"></sp-delivery-project>' : '';
  }

  function editor(map,books){
    const index=byId(books);
    const opts=ids=>ids.map(id=>'<option value="'+h(id)+'">'+h(index.get(id)?.title)+'</option>').join('');
    const available=publicBooks(books).filter(b=>!map.nodes.includes(b.id)).sort((a,b)=>a.title.localeCompare(b.title));
    const selected=opts(map.nodes);
    const demo=publicBooks(books).length ? btn('demo',t('Maak met live demo','Create from live demo')) : '';
    const mark=t('Voorwaarde (optioneel)','Condition (optional)');
    return '<div class="pf-edit"><div class="pf-heading"><h2>'+t('Proceskaart bewerken','Edit process map')+'</h2>'+demo+'</div>'+
      '<p class="om-intro">'+t('Deze kaart is zichtbaar voor de organisatie. Kies gepubliceerde organisatieplaybooks.','This map is visible to the organisation. Choose published organisation playbooks.')+'</p>'+
      (map.unavailable?'<p role="status">'+t('Bij opslaan vervallen niet meer beschikbare stappen: ','Saving removes unavailable steps: ')+Number(map.unavailable)+'</p>':'')+
      '<label>'+t('Procesnaam','Process name')+'<input class="om-select" data-pf-field="title" maxlength="120" value="'+h(map.title)+'"></label>'+
      '<label>'+t('Beoogd resultaat','Expected outcome')+'<input class="om-select" data-pf-field="result" maxlength="260" value="'+h(map.result)+'"></label>'+
      '<h3>'+bookTitle()+'</h3><ul class="pf-edit-items">'+map.nodes.map(id=>'<li><span>'+h(index.get(id)?.title)+'</span>'+btn('remove-node',t('Verwijder','Remove'),id)+'</li>').join('')+'</ul>'+
      (available.length?'<div class="pf-edit-row"><label>'+t('Playbook kiezen','Choose a playbook')+'<select class="om-select" data-pf-add>'+opts(available.map(b=>b.id))+'</select></label>'+btn('add-node',t('Toevoegen','Add'))+'</div>':'')+
      (map.nodes.length?'<details class="pf-bindings"'+(Object.keys(map.bindings||{}).length?' open':'')+'><summary>Build Engine</summary><p>'+t('Koppel een stapcode aan elk relevant playbook. Gebruik komma’s voor meerdere codes, bijvoorbeeld O17, 9.','Enter step codes for the relevant playbooks. Separate multiple codes with commas, for example O17, 9.')+'</p>'+map.nodes.map(id=>'<label>'+h(index.get(id)?.title)+'<input class="om-select" data-pf-binding="'+h(id)+'" maxlength="250" value="'+h((map.bindings?.[id]||[]).join(', '))+'"></label>').join('')+'</details>':'')+
      '<h3>'+t('Verbindingen','Connections')+'</h3><ul class="pf-edit-items links">'+map.edges.map((e,i)=>'<li><div><strong>'+h(index.get(e.from)?.title)+' → '+h(index.get(e.to)?.title)+'</strong><input class="om-select" aria-label="'+mark+'" placeholder="'+mark+'" data-pf-label="'+i+'" maxlength="80" value="'+h(e.label)+'"></div>'+btn('remove-edge',t('Verwijder','Remove'),i)+'</li>').join('')+'</ul>'+
      (map.nodes.length>1?'<div class="pf-edit-row links"><label>'+t('Van','From')+'<select class="om-select" data-pf-from>'+selected+'</select></label><label>'+t('Naar','To')+'<select class="om-select" data-pf-to>'+selected+'</select></label><label>'+mark+'<input class="om-select" data-pf-condition maxlength="80"></label>'+btn('add-edge',t('Verbind','Connect'))+'</div>':'')+
      '<h3>'+t('Eindpunten','Outcomes')+'</h3><ul class="pf-edit-items">'+(map.outcomes||[]).map((o,i)=>'<li><span>'+h(index.get(o.from)?.title)+' → '+h(o.label)+'</span>'+btn('remove-outcome',t('Verwijder','Remove'),i)+'</li>').join('')+'</ul>'+
      (map.nodes.length?'<div class="pf-edit-row"><label>'+t('Na playbook','After playbook')+'<select data-pf-end-from class="om-select">'+selected+'</select></label><label>'+t('Eindresultaat','Outcome')+'<input data-pf-end-label class="om-select" maxlength="100"></label>'+btn('add-outcome',t('Eindpunt toevoegen','Add outcome'))+'</div>':'')+
      '<details class="pf-bindings"><summary>'+t('Bronnen','Sources')+'</summary><ul class="pf-edit-items">'+(map.sources||[]).map((s,i)=>'<li><a href="'+h(s.url)+'" target="_blank" rel="noopener noreferrer">'+h(s.label)+'</a>'+btn('remove-source',t('Verwijder','Remove'),i)+'</li>').join('')+'</ul><div class="pf-edit-row"><label>'+t('Brontitel','Source title')+'<input data-pf-source-label maxlength="160" class="om-select"></label><label>URL<input data-pf-source-url type="url" maxlength="2048" class="om-select"></label>'+btn('add-source',t('Bron toevoegen','Add source'))+'</div></details>'+
      '<div class="pf-actions">'+btn('save',t('Kaart opslaan','Save map'),'','sm-btn primary')+btn('cancel',t('Annuleren','Cancel'))+
      (map.revision?btn('delete',t('Kaart verwijderen','Delete map'),'','sm-btn danger'):'')+'</div></div>';
  }
  function render(maps,books,departments){
    if(state.draft)return editor(state.draft,books);
    const m=maps.find(m=>m.id===state.id);
    if(!m)return state.atlas ? atlasView(departments,maps,books) : mapList(maps,books);
    const branch=departments.find(d=>d.key===state.branch);
    const back=branch ? navlink('department','← '+deptName(branch),branch.key,routeHref('organization',branch.key),'sm-btn') : btn('maps','← '+mapTitle());
    return '<div class="pf-top">'+back+'<a class="sm-btn pf-permalink" href="'+h(currentRoute())+'">'+t('Directe link','Direct link')+'</a>'+(m.editable?btn('edit',t('Bewerken','Edit'),m.id):'')+'</div>'+
      '<div class="pf-heading"><div><h2>'+h(m.title)+'</h2>'+(m.result?'<p>'+h(m.result)+'</p>':'')+'</div></div>'+
      '<div class="pf-tools"><span>'+m.nodes.length+' playbooks · '+m.edges.length+' '+t('verbindingen','connections')+'</span>'+btn('view',state.list?t('Diagram','Diagram'):t('Stappenlijst','Step list'))+'</div>'+enginePanel(m)+diagram(m,books)+((m.sources||[]).length?'<section class="pa-sources"><h3>'+t('Bronnen','Sources')+'</h3>'+m.sources.map(s=>'<a href="'+h(s.url)+'" target="_blank" rel="noopener noreferrer">'+h(s.label)+'</a>').join('')+'</section>':'');
  }
  function membership(maps,books,id){
    const here=maps.filter(m=>m.nodes.includes(id));
    if(!here.length)return '';
    const m=here.find(m=>m.id===state.id),index=byId(books);
    const related = m || {bindings: {[id]: [...new Set(here.flatMap(map=>map.bindings?.[id]||[]))]}};
    return '<aside class="pf-members"><div><strong>'+mapTitle()+'</strong>'+here.map(m=>btn('map',m.title,m.id,'pf-inline')).join('')+'</div>'+
      enginePanel(related,id)+(m?m.edges.filter(e=>e.from===id).map(e=>'<div><small>'+h(e.label||t('Volgende stap','Next step'))+' → </small>'+btn('open',index.get(e.to)?.title,e.to,'pf-inline')+'</div>').join(''):'')+'</aside>';
  }
  function input(el){
    if(!state.draft)return;
    if(el.dataset.pfBinding){
      state.draft.bindings ||= {};
      state.draft.bindings[el.dataset.pfBinding]=el.value.toUpperCase().split(/[\s,]+/).filter(Boolean);
    }
    if(el.dataset.pfField!==undefined)state.draft[el.dataset.pfField]=el.value;
    if(el.dataset.pfLabel!==undefined)state.draft.edges[Number(el.dataset.pfLabel)].label=el.value;
  }
  async function click(b,ctx){
    if(state.pending)return;
    const {maps,books,body,paint,open,save,reload,toast}=ctx;
    const action=b.dataset.flow,id=b.dataset.id,m=maps.find(m=>m.id===id),d=state.draft;
    const field=sel=>body.querySelector(sel)?.value||'';
    if(['atlas','department','map','maps'].includes(action)&&!new URLSearchParams(location.search).has('studio_process'))
      history.replaceState(history.state,'',currentRoute());
    if(action==='open'){if(await open(id))writeRoute(id);return;}
    if(action==='library'){reset();writeRoute();paint();return;}
    if(action==='atlas'||action==='department'){reset();state.active=true;state.atlas=true;state.branch=action==='department'?id:'';}
    if(action==='maps'){state.atlas=false;state.branch='';state.active=true;state.id='';state.draft=null;}
    if(action==='map'){state.active=true;state.id=id;state.draft=null;state.list=false;}
    if(action==='view')state.list=!state.list;
    if(action==='edit'&&m?.editable)state.draft=structuredClone(m);
    if(action==='new')state.draft={id:'pm_'+Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join(''),title:'',result:'',nodes:[],edges:[],outcomes:[],revision:0};
    if(action==='demo' && d){
      const catalog=publicBooks(books).map(({id,title})=>({id,title}));
      return window.SPLive.start({mode:'process',anchor:b,title:d.title || mapTitle(),
        context:JSON.stringify({result:d.result,nodes:d.nodes,edges:d.edges,playbooks:catalog}),
        apply(proposal){
          if(!b.isConnected || d!==state.draft || state.pending)throw Error(t('Start een nieuwe demo.','Start a new demo.'));
          const allowed=byId(publicBooks(books));
          const invalid=()=>Error(t('Gebruik alleen gepubliceerde organisatieplaybooks en geldige verbindingen.','Use only published organisation playbooks and valid connections.'));
          if(!Array.isArray(proposal.nodes)||!proposal.nodes.length||!Array.isArray(proposal.edges)||
              proposal.nodes.some(id=>!allowed.has(id)))throw invalid();
          const nodes=[...new Set([...d.nodes,...proposal.nodes])], edges=d.edges.slice();
          for(const edge of proposal.edges){
            if(!edge || !nodes.includes(edge.from) || !nodes.includes(edge.to) || edge.from===edge.to)throw invalid();
            if(!edges.some(e=>e.from===edge.from && e.to===edge.to))
              edges.push({from:edge.from,to:edge.to,label:String(edge.label||'').slice(0,80)});
          }
          if(nodes.length>100 || edges.length>250)throw invalid();
          if(!d.title.trim())d.title=String(proposal.title||'').slice(0,120);
          if(!d.result?.trim())d.result=String(proposal.result||'').slice(0,260);
          Object.assign(d,{nodes,edges});
          paint();
        }});
    }
    if(action==='cancel')state.draft=null;
    if(action==='add-node'&&d){const add=field('[data-pf-add]');if(add&&!d.nodes.includes(add))d.nodes.push(add);}
    if(action==='remove-node'&&d){if(d.bindings)delete d.bindings[id];d.nodes=d.nodes.filter(n=>n!==id);d.edges=d.edges.filter(e=>e.from!==id&&e.to!==id);d.outcomes=(d.outcomes||[]).filter(o=>o.from!==id);}
    if(action==='remove-edge'&&d)d.edges.splice(Number(id),1);
    if(action==='remove-source'&&d)d.sources.splice(Number(id),1);
    if(action==='add-source'&&d){
      const label=field('[data-pf-source-label]').trim(), url=field('[data-pf-source-url]').trim();
      if(!label||!/^https:\/\//i.test(url)){toast(t('Vul een brontitel en HTTPS-link in.','Enter a source title and HTTPS link.'));return;}
      d.sources ||= []; if(!d.sources.some(s=>s.url===url)) d.sources.push({label,url});
    }
    if(action==='remove-outcome'&&d)d.outcomes.splice(Number(id),1);
    if(action==='add-outcome'&&d){
      const from=field('[data-pf-end-from]'),label=field('[data-pf-end-label]').trim();
      if(!label){toast(t('Vul het eindresultaat in.','Enter an outcome.'));return;}
      if(!d.outcomes.some(o=>o.from===from&&o.label===label))d.outcomes.push({from,label});
    }
    if(action==='add-edge'&&d){
      const from=field('[data-pf-from]'),to=field('[data-pf-to]');
      if(from===to||d.edges.some(e=>e.from===from&&e.to===to)){toast(t('Kies twee verschillende stappen met een nieuwe verbinding.','Choose a new connection between two distinct steps.'));return;}
      d.edges.push({from,to,label:field('[data-pf-condition]').trim()});
    }
    if((action==='save'||action==='delete')&&d){
      if(action==='save'&&(!d.title.trim()||!d.nodes.length)){toast(t('Geef de kaart een naam en voeg een playbook toe.','Name the map and add a playbook.'));return;}
      if(action==='delete'&&!confirm(t('Deze proceskaart verwijderen? De playbooks blijven beschikbaar.','Delete this process map? Its playbooks stay available.')))return;
      state.pending=true;b.disabled=true;
      try{
        const stored=await save(action==='delete'?{id:d.id,revision:d.revision,delete:true}:d);
        await reload();state.draft=null;state.id=action==='delete'?'':stored.id;
      }catch(err){toast(err.message||String(err));if(String(err.message).includes('changed'))await reload();return;}
      finally{state.pending=false;b.disabled=false;}
    }
    if(['atlas','department','maps','map','save','delete'].includes(action))writeRoute();
    paint();
    if(action==='add-source'||action==='remove-source'){
      const label=body.querySelector('[data-pf-source-label]');
      if(label){label.closest('details').open=true;label.focus();}
    }
    if(action==='new')body.querySelector('[data-pf-field="title"]')?.focus();
    if(action==='add-node'||action==='edit'){
      const to=body.querySelector('[data-pf-to]'),from=body.querySelector('[data-pf-from]');
      if(to&&from){to.selectedIndex=to.options.length-1;from.selectedIndex=Math.max(0,to.selectedIndex-1);}
    }
  }
  function readRoute(){
    const query=new URLSearchParams(location.search), view=query.get('studio_process');
    const map=/^pm_[a-f0-9]{32}$/.test(view||'');
    if(!map&&!['organization','library','catalog'].includes(view))return false;
    reset();state.branch=query.get('department')||'';state.id=map?view:'';
    state.atlas=view==='organization'||(map&&!!state.branch);state.active=view!=='library';
    const book=query.get('playbook');state.pendingBook=/^pb_[a-f0-9]{12}$/.test(book||'')?book:'';
    return true;
  }
  async function openRoute(){
    if(!readRoute())return;
    await switchPanel('studio');
    if(typeof _currentPanel!=='undefined'&&_currentPanel==='studio')window.SPLibrary.showProcessRoute();
  }
  window.addEventListener('popstate',openRoute);
  if(typeof S!=='undefined'&&S._bootReady)queueMicrotask(openRoute);
  else window.addEventListener('synpulse:boot-ready',openRoute,{once:true});
  window.SPProcesses={filter:d=>{state.dept=d;},get active(){return state.active;},
    takeBook(){const id=state.pendingBook;state.pendingBook='';return id;},
    backLabel(depts){const dept=depts.find(d=>d.key===state.branch);return !state.id&&dept?deptName(dept):t('Terug naar proceskaart','Back to process map');},
    writeRoute,reset,nav,render,membership,click,input};
})();
