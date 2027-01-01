/* One shared WebGL stage for the current speaker in the turn and bot strip. */
(() => {
  'use strict';
  const engineUrl = new URL('vendor/orbling/engine.js?v=1', document.currentScript.src).href;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const mounted = new Map();
  let engine, loading, timer, owner, stream, phase;

  function appearance(src) {
    if (!src?.startsWith('/api/profile/avatar?')) return null;
    const params = new URL(src, location.origin).searchParams;
    const match = /^(chrome|clay|ghost|ice|jelly|nova|pixel|plush|yarn)-(cube|round|pyramid)$/.exec(params.get('form'));
    if (!match || params.get('v') !== 'orbling2') return null;
    return {kind:match[1], shape:match[2], hue:Number(params.get('hue')) * 360 / 256};
  }

  function mount(img, look) {
    const {kind, shape, hue} = look;
    const root = document.createElement('span');
    root.className = 'orbling sp-orbling';
    root.dataset.kind = kind;
    root.setAttribute('aria-hidden','true');
    root.innerHTML = '<span class="orbling-clock"></span><span class="orbling-fx"><span class="orbling-moon"></span>' +
      '<svg class="orbling-q" viewBox="0 0 100 140"><path class="orbling-q-hook" pathLength="1" stroke="var(--blue)" d="M24 40 C24 18 40 6 58 6 C78 6 92 20 92 38 C92 56 78 64 68 72 C61 78 58 84 58 96"/><circle class="orbling-q-dot" cx="58" cy="122" r="10"/></svg></span>' +
      '<canvas class="orbling-canvas" width="1" height="1"></canvas>';
    const canvas = root.querySelector('canvas');
    const size = 28, px = Math.round(size / engine.FRAME);
    root.dataset.small = 'true';
    root.style.fontSize = size+'px';
    canvas.style.width = canvas.style.height = px+'px';
    const tint = engine.tintAt(hue, 1.16);
    for (const [key,color] of Object.entries({'dot-top':'#6b9aeb','dot-low':'#5b8ae0',blue:'#4c80de','blue-deep':'#1a429f'}))
      root.style.setProperty('--'+key,engine.tintHex(color,tint));
    img.after(root);
    const puppet = engine.mountCanvas(canvas, kind, px, engine.formOf(kind,shape));
    puppet.paint(tint,document.documentElement.classList.contains('dark'));
    let step = 0;
    function play() {
      const {intro,loop} = engine.MOODS[root.dataset.mood];
      const act = intro && !step ? intro : loop[(step - (intro ? 1 : 0)) % loop.length];
      if (root.dataset.act === act) return;
      root.dataset.act = act;
      puppet.play(act);
      // Reset the animation clock on transitions, as in Orbling's keyed clock.
      const clock = document.createElement('span');
      clock.className = 'orbling-clock';
      clock.onanimationiteration = () => { step++; play(); };
      root.firstElementChild.replaceWith(clock);
    }
    return {
      root,
      update(mood) {
        if (root.dataset.mood !== mood) {
          root.dataset.mood = mood;
          step = 0;
          play();
        }
        // Keep the PNG visible until the shader has actually drawn.
        if (canvas.width > 1 && !root.hasAttribute('data-ready')) root.setAttribute('data-ready','');
      },
      stop() { puppet.stop(); root.remove(); }
    };
  }

  function clear() {
    for (const view of mounted.values()) view.stop();
    mounted.clear();
  }

  function sync() {
    // A renderer or GPU failure must never interrupt the chat stream.
    try { refresh(); }
    catch (error) {
      clearInterval(timer);
      timer = null;
      clear();
      console.warn('Orbling unavailable', error);
    }
  }

  function refresh() {
    if (!S.busy || !S.session || document.hidden || reduced.matches) {
      clear();
      clearInterval(timer);
      timer = null;
      if (!S.busy) owner = stream = phase = null;
      return;
    }
    const sid = S.session.session_id;
    if (owner !== sid || stream !== S.activeStreamId) {
      owner = sid;
      stream = S.activeStreamId;
      phase = 'thinking';
    }
    timer ||= setInterval(sync, 200);
    const turn = document.getElementById('liveAssistantTurn');
    const face = turn?.querySelector('.sp-chat-face img');
    const id = window.groupRouting?.workingState?.(sid)?.bot ||
      (face && new URL(face.src).searchParams.get('profile')) || S.session.profile || S.activeProfile || 'default';
    const src = window.groupRouting?.botInfo?.(id)?.avatar_url ?? face?.getAttribute('src');
    const look = appearance(src);
    const images = [];
    if (look) {
      if (face && (!turn.dataset.sessionId || turn.dataset.sessionId === sid) &&
          new URL(face.src).searchParams.get('profile') === id) images.push(face);
      const roster = document.getElementById('chatBotRosterItems');
      if (roster && !roster.hidden) {
        const photo = roster.querySelector('button[data-bot="'+CSS.escape(id)+'"] > img');
        if (photo) images.push(photo);
      }
    }
    for (const [img, view] of mounted) {
      if (!images.includes(img) || !view.root.isConnected || view.root.dataset.src !== src) {
        view.stop();
        mounted.delete(img);
      }
    }
    if (!images.length) return;
    if (!engine) {
      loading ||= import(engineUrl).then(module => { engine = module; sync(); })
        .catch(() => clear());
      return;
    }
    const mood = phase !== 'asking' && S.toolCalls?.some(call => call.done === false) ? 'working' : phase;
    for (const img of images) {
      if (!mounted.has(img)) {
        const view = mount(img, look);
        view.root.dataset.src = src;
        mounted.set(img, view);
      }
      mounted.get(img).update(mood);
    }
  }

  window.SPOrbling = {
    sync,
    signal(sid, streamId, mood) {
      if (!S.busy || S.session?.session_id !== sid || S.activeStreamId !== streamId) return;
      if (owner === sid && stream === streamId && phase === mood && timer) return;
      owner = sid;
      stream = streamId;
      phase = mood;
      sync();
    }
  };
  document.addEventListener('visibilitychange', sync);
  reduced.addEventListener('change', sync);
  window.addEventListener('synpulse:bot-catalog', sync);
  window.addEventListener('pagehide', clear);
})();
