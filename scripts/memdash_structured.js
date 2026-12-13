// Current personal data only. Older banks keep their existing dashboard.
const memoryNames = {facts:'Facts', timelines:'Summaries', instructions:'Instructions', kg:'KG', preferences:'Preferences'};
const memoryKinds = {profile:'Personal profile', project:'Projects', workflow:'Working agreements', relation:'Business relationships'};
const memoryReasons = {invalid:'Invalid proposal', unsafe:'Sensitive content', low_confidence:'Low confidence',
  evidence:'Insufficient evidence', temporary:'No lasting instruction', protected:'User correction or deletion', older:'Newer information retained'};
let personalProjection = false;
let structuredVersion = 0;
const pageVersions = new Map();

function structuredOverview(stats) {
  const overview = $('#memoriaOverview');
  const counts = $('#memoriaCounts');
  const review = $('#memoriaSessions');
  const details = $('#memoriaTableCounts');
  const audit = stats.audit || {};
  function row(label, n) {
    return '<div class="break-row"><span>'+esc(label)+'</span><strong>'+Number(n || 0).toLocaleString()+'</strong></div>';
  }
  $('#memoria .section-head span').textContent = 'Current knowledge from this memory bank';
  $('#memoriaFacts .section-head span').textContent = 'Profiles, projects, working agreements and business relationships';
  $('#memoriaTimelines .section-head span').textContent = 'Conversation summaries by date';
  $('#memoriaInstructions .section-head span').textContent = 'Standing requests within your permissions';
  $('[data-panel="memoriaTimelines"]').textContent = 'Summaries';
  $('#memoriaTimelines h2').textContent = 'Summaries';
  $('#memoriaTimelinesQuery').placeholder = 'Search summaries…';
  counts.previousElementSibling.textContent = 'Facts by category';
  counts.innerHTML = Object.entries(memoryKinds).map(([k,v])=>row(v,stats.categories?.[k])).join('');
  review.previousElementSibling.textContent = 'Consolidation since upgrade';
  review.innerHTML = row('Messages reviewed',audit.processed)+row('Topics added or updated',audit.accepted)
    +row('Messages without an update',audit.without_update);
  const reasons = Object.entries(memoryReasons).filter(([k])=>audit[k]);
  details.className = 'breakdown-card glass';
  details.innerHTML = '<div class="breakdown-title">Rejected proposals</div>'
    + (reasons.map(([k,label])=>row(label,audit[k])).join('') || '<span class="muted">No rejected proposals</span>')
    + '<p class="muted">A message can yield several proposals or none. Counts include repeat reviews.</p>';
  review.parentElement.parentElement.append(details);
  $('#memoriaCards').innerHTML = Object.entries(memoryNames).map(([tab,label])=>
    '<button type="button" class="card" data-open="'+tab+'"><span class="num">'+Number(stats.tables['memoria_'+tab]?.count||0).toLocaleString()
    +'</span><span class="label">'+esc(label)+'</span></button>').join('');
  for(const button of $$('#memoriaCards button')){
    const tab = button.dataset.open;
    button.onclick = ()=> $('[data-panel="memoria'+tab[0].toUpperCase()+tab.slice(1)+'"]').click();
  }
  const active = overview.parentElement.querySelector('.subpanel.active');
  if (active && active!==overview) fetchStructured(active.id);
}

async function fetchStructured(panel,offset=0){
  const tab = panel.slice(7).toLowerCase();
  if (!Object.hasOwn(memoryNames,tab)) return;
  const version = (pageVersions.get(panel)||0)+1;
  pageVersions.set(panel,version);
  const query = $('#'+panel+'Query').value.trim();
  const count = $('#'+panel+'Count');
  const list = $('#'+panel+(tab==='kg'?'Rows':'List'));
  const queryVersion = structuredVersion;
  const container = $('#'+panel);
  container.querySelector('.review-more')?.remove();
  count.textContent='Loading…';
  if(!offset) list.replaceChildren();
  try{
    const r = await api('/api/memoria/'+tab+'?q='+encodeURIComponent(query)+'&limit=100&offset='+offset);
    if(pageVersions.get(panel)!==version || queryVersion!==structuredVersion) return;
    const items=r.items || [];
    const next=offset+items.length;
    count.textContent=next+' / '+r.total;
    const renderer=memoriaRenderer('/'+tab);
    const html=items.map(item=>{
      if(tab==='kg') return '<tr><td>'+esc(item.subject)+'</td><td>'+esc(item.predicate)+'</td><td>'+esc(item.object)+'</td><td>'+Number(item.confidence).toFixed(2)+'</td></tr>';
      if(tab==='preferences') return '<div class="item"><div class="content">'+esc(item.preference)+'</div></div>';
      if(tab==='facts') return renderer({...item,fact_type:memoryKinds[item.fact_type]||item.fact_type});
      return renderer(item);
    }).join('');
    list.insertAdjacentHTML('beforeend',html);
    if(!next) count.textContent='No entries found.';
    if(items.length && next<r.total){
      const more=document.createElement('button');
      more.className='review-more';
      more.textContent='Show more';
      more.onclick=()=>fetchStructured(panel,next);
      container.append(more);
    }
  } catch(e) {
    if(pageVersions.get(panel)===version) count.textContent='Could not load. Search again to retry.';
  }
}
