import React,{useEffect,useMemo,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {Blocks} from 'genui/core/Blocks';
import {readBlocksNoted} from 'genui/core/readBlocks';
import {BlockActions} from 'genui/host/actions';
import skin from 'genui/styles';
import {workflow} from 'archify';
import {Flow} from 'mostra';
import {buildTimeline,frameIndexAt} from 'timeline';
import './board.css';

const style=document.createElement('style');
style.textContent=skin;
document.head.append(style);
const txt=v=>typeof v==='string'?v.slice(0,600):'';
const say=(key,value)=>parent.postMessage({channel:'sp-visual',key,value},'*');
window.addEventListener('boardticks',e=>say('ticks',e.detail));
const draft=text=>say('draft',txt(text));
const actions={send:async text=>{draft(text);return 'drafted';},fill:draft};
const t=(nl,en)=>document.documentElement.lang==='en'?en:nl;

function diagram(title,items){
  return {schema_version:2,diagram_type:'workflow',meta:{title,output:'process.html'},
    lanes:[{id:'process',label:title}],
    nodes:items.map((it,i)=>({id:'step'+i,lane:'process',label:it.title,col:i,type:'backend'})),
    edges:items.slice(1).map((_,i)=>({from:'step'+i,to:'step'+(i+1)}))};
}
function Graph({doc,active,select}){
  const [narrow,resize]=useState(window.innerWidth<445);
  useEffect(()=>{
    const update=()=>resize(window.innerWidth<445);
    window.addEventListener('resize',update);
    return ()=>window.removeEventListener('resize',update);
  },[]);
  const lanes=new Map(doc.lanes.map((lane,i)=>[lane.id,i]));
  const nodes=doc.nodes.map(({id,col,label,lane},i)=>{
    const row=lanes.get(lane)||0;
    const position=narrow?{x:row*204,y:col*96}:{x:col*198,y:row*120};
    return {id,position,data:{label},className:i===active?'picked':'',
      sourcePosition:narrow?'bottom':'right',targetPosition:narrow?'top':'left'};
  });
  const edges=doc.edges.map((e,i)=>({id:'e'+i,source:e.from,target:e.to,label:e.label,markerEnd:{type:'arrowclosed'}}));
  return <Flow key={String(narrow)} nodes={nodes} edges={edges} height={narrow?300:Math.min(380,165+95*(lanes.size-1))}
    onNodeClick={n=>select(nodes.findIndex(x=>x.id===n.id))}/>;
}
function Explorer({view}){
  const [index,set]=useState(0),[running,play]=useState(false),[query,search]=useState(''),[sort,order]=useState('original');
  const list=useMemo(()=>{
    const rows=view.items.filter(it=>[it.title,it.text,it.group].join(' ').toLowerCase().includes(query.toLowerCase()));
    if(sort==='impact')rows.sort((a,b)=>(b.impact??-1)-(a.impact??-1));
    if(sort==='effort')rows.sort((a,b)=>(a.effort??Infinity)-(b.effort??Infinity));
    if(sort==='start')rows.sort((a,b)=>(a.start||'z').localeCompare(b.start||'z'));
    return rows;
  },[query,sort,view]);
  const active=list[index];
  useEffect(()=>{
    if(running)document.querySelector('.results [aria-pressed=true]')?.scrollIntoView({block:'nearest'});
  },[running,index]);
  const move=i=>{play(false);set(i);};
  useEffect(()=>{
    if(!running)return;
    const tl=buildTimeline(list.slice(1).map(()=>({duration:180})),3800);
    const start=performance.now()-tl.start[index];
    const timer=setInterval(()=>{
      const now=performance.now()-start;
      set(frameIndexAt(tl,now).index);
      if(now>=tl.total)play(false);
    },125);
    return ()=>clearInterval(timer);
  },[running,list]);
  const offset=view.graph?0:Math.floor(index/5)*5;
  const graph=view.graph || (view.process && diagram(view.label,list.slice(offset,offset+5)));
  const dates=list.flatMap(r=>[Date.parse(r.start),Date.parse(r.end)]).filter(Number.isFinite);
  const first=Math.min(...dates),span=Math.max(...dates)-first+86400000;
  function range(row){
    const start=Date.parse(row.start),end=Date.parse(row.end);
    if(!view.roadmap||!Number.isFinite(start))return null;
    const days=Math.max(0,(Number.isFinite(end)?end:start)-start)+86400000;
    return <span className="period" aria-hidden="true"><i style={{left:100*(start-first)/span+'%',width:100*days/span+'%'}}/></span>;
  }
  return <>
    {!graph && <div className="tools">
      <input type="search" aria-label={t('Filter','Filter')} placeholder={t('Filter op naam of inhoud','Filter by name or content')}
        value={query} onChange={e=>{move(0);search(e.target.value);}}/>
      <select aria-label={t('Sorteren','Sort')} value={sort} onChange={e=>{move(0);order(e.target.value)}}>
        <option value="original">{t('Huidige volgorde','Current order')}</option>
        {view.items.some(it=>it.start)&&<option value="start">{t('Startdatum','Start date')}</option>}
        {view.items.some(it=>it.impact!=null)&&<option value="impact">{t('Impact hoog → laag','Highest impact')}</option>}
        {view.items.some(it=>it.effort!=null)&&<option value="effort">{t('Inspanning laag → hoog','Lowest effort')}</option>}
      </select>
    </div>}
    {!active?<p>{t('Geen resultaten','No results')}</p>:<>
      {graph && workflow(graph) && <Graph key={offset} doc={graph} active={index-offset} select={i=>move(i+offset)}/>}
      {!graph && <div className="results">{list.map((it,i)=><button key={i} aria-pressed={i===index} onClick={()=>move(i)}>
        <span>{it.title}</span><small>{it.start||it.group}</small>{range(it)}</button>)}</div>}
      <article aria-live="polite">
        <small>{[active.group,active.start&&[active.start,active.end].filter(Boolean).join(' → ')].filter(Boolean).join(' · ')}</small>
        <h3>{active.title}</h3>
        {active.text&&<p>{active.text}</p>}
        {['impact','effort'].map(key=>active[key]!=null&&<div className="score" key={key}>
          {key==='impact'?'Impact':t('Inspanning','Effort')}<meter min="0" max="5" value={active[key]}/><b>{active[key]}</b></div>)}
      </article>
      <footer>
        <button disabled={!index} onClick={()=>move(index-1)} aria-label={t('Vorige','Previous')}>←</button>
        <span>{index+1} / {list.length}</span>
        <button disabled={index+1===list.length} onClick={()=>move(index+1)} aria-label={t('Volgende','Next')}>→</button>
        {list.length>1&&<button className="play" onClick={()=>{if(index===list.length-1)set(0);play(!running);}}>
          {running?t('Pauze','Pause'):t('Afspelen','Play')}</button>}
      </footer>
    </>}
  </>;
}

function Board({spec}){
  const [page,show]=useState(0);
  const views=[...(spec.views||[])];
  const data=readBlocksNoted(spec.blocks||[]);
  for(const block of data.blocks){
    const ticks=spec.ticks?.[block.path];
    if(block.type==='checklist' && Array.isArray(ticks))block.ticked=ticks.filter(i=>Number.isInteger(i)&&i>=0&&i<block.items.length);
  }
  const broken=t('Kan deze weergave niet openen.','Could not display this view.');
  if(spec.workflow){
    const specGraph=spec.workflow;
    if(!workflow(specGraph)||specGraph.nodes.length>80||specGraph.edges.length>200)return <p>{broken}</p>;
    views.push({label:specGraph.meta.title,graph:specGraph,items:specGraph.nodes.map(n=>({title:n.label,text:n.sublabel,group:specGraph.lanes.find(l=>l.id===n.lane)?.label}))});
  }
  return <main>
    {!!data.blocks.length&&<BlockActions.Provider value={actions}><Blocks blocks={data.blocks}/></BlockActions.Provider>}
    {views.length>1&&<nav>{views.map((v,i)=><button key={i} aria-pressed={page===i} onClick={()=>show(i)}>{v.label}</button>)}</nav>}
    {views[page]&&<Explorer key={page} view={views[page]}/>}
    {!views.length&&!data.blocks.length&&<p>{broken}</p>}
  </main>;
}
// The frame displays data and hands drafts to its host. No outbound navigation.
document.addEventListener('click',e=>{if(e.target.closest?.('a'))e.preventDefault();},true);
const host=document.getElementById('board');
const root=createRoot(host);
window.addEventListener('message',e=>{
  if(e.source!==parent||e.data?.channel!=='sp-draw'||parent===window)return;
  document.documentElement.lang=e.data.lang==='en'?'en':'nl';
  document.documentElement.classList.toggle('dark',e.data.dark===true);
  root.render(<Board spec={e.data.spec}/>);
},{once:true});
new ResizeObserver(()=>say('height',host.offsetHeight)).observe(host);
