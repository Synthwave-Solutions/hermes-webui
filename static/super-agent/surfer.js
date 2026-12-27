/* Transparent sprite sheets rendered from the ORIGIN rig. Decode only the
   visible scene and use a single small 2D surface, even on mobile. */
(() => {
  const base = new URL('.', document.currentScript.src);
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const size = 6;
  const width = 462, height = 220;

  class SuperAgentSurfer extends HTMLElement {
    connectedCallback() {
      const poster = new Image();
      poster.alt = '';
      poster.onload = () => this.setAttribute('ready', '');
      poster.onerror = () => this.remove();
      poster.src = new URL('rest.webp', base);
      this.canvas = document.createElement('canvas');
      this.cruise = this.hasAttribute('cruise');
      this.canvas.width = this.cruise ? 588 : width;
      this.canvas.height = this.cruise ? 280 : height;
      this.replay = document.createElement('button');
      this.replay.type = 'button';
      this.replay.disabled = true;
      this.replay.onclick = () => {
        if (!this.cruise) return this.play();
        this.paused = !this.paused;
        this.surf();
      };
      this.replay.onpointermove = event => {
        if (event.pointerType !== 'mouse') return;
        // The highlight follows the board between its two tips.
        const x = 30 + 42 * event.offsetX / this.replay.clientWidth;
        this.replay.style.setProperty('--glint', x + '%');
      };
      this.replaceChildren(poster, this.canvas);
      if (!this.hasAttribute('worker')) this.append(this.replay);

      this.observer = new IntersectionObserver(entries => {
        const entry = entries[entries.length - 1];
        this.visible = entry.isIntersecting;
        if (!entry.boundingClientRect.width) this.played = false;
        this.sync();
      });
      this.observer.observe(this);
      reduce.addEventListener('change', this.sync);
      document.addEventListener('visibilitychange', this.sync);
    }

    disconnectedCallback() {
      this.observer.disconnect();
      reduce.removeEventListener('change', this.sync);
      document.removeEventListener('visibilitychange', this.sync);
      this.stop();
      this.sheet = null;
    }

    sync = () => {
      if (!this.visible || document.hidden || reduce.matches || navigator.connection?.saveData) {
        this.stop();
        this.replay.disabled = true;
        this.sheet = null;
        return;
      }
      if (this.sheet) return;
      const sheet = this.sheet = new Image();
      const filename = this.cruise ? 'swell.webp' : this.hasAttribute('welcome') ? 'welcome.webp' : 'carve.webp';
      sheet.src = new URL(filename, base);
      sheet.decode().then(() => {
        if (sheet !== this.sheet || !this.isConnected ||
            sheet.naturalWidth !== this.canvas.width * (this.cruise ? 8 : size) ||
            sheet.naturalHeight !== this.canvas.height * (this.cruise ? 12 : size)) return;
        this.replay.disabled = false;
        if (this.cruise) return this.surf();
        this.replay.title = document.documentElement.lang.startsWith('nl')
          ? 'Speel de Super Agent-animatie opnieuw af' : 'Replay Super Agent animation';
        this.replay.setAttribute('aria-label', this.replay.title);
        if (!this.played) this.play();
      }).catch(() => { /* Keep the still when the animation is unavailable. */ });
    };

    stop() {
      cancelAnimationFrame(this.frame);
      this.removeAttribute('playing');
      this.canvas.style.removeProperty('transform');
    }

    // The board, body and wake are a periodic 96-frame Three.js render.
    // The slower vertical swell follows the display refresh rate independently.
    surf() {
      cancelAnimationFrame(this.frame);
      const nl = document.documentElement.lang.startsWith('nl');
      this.replay.title = this.paused
        ? (nl ? 'Verder surfen' : 'Resume surfing')
        : (nl ? 'Surfer pauzeren' : 'Pause surfing');
      this.replay.setAttribute('aria-label', this.replay.title);
      const ctx = this.canvas.getContext('2d');
      if (!ctx || !this.sheet) return;
      const { width: w, height: h } = this.canvas;
      const amplitude = this.hasAttribute('solo') ? 14 : 7;
      let previous, drawn = -1;
      const tick = now => {
        const elapsed = previous === undefined ? 0 : Math.max(0, Math.min(80, now - previous));
        previous = now;
        this.time = ((this.time || 0) + elapsed) % 3600;
        const angle = 2 * Math.PI * this.time / 3600;
        const y = amplitude * (Math.cos(angle) - .16 * Math.sin(2 * angle));
        this.canvas.style.transform = 'translate3d(' + (2.3 * Math.sin(angle)) + '%, ' + y + '%, 0)';
        const i = Math.floor(this.time / 3600 * 96);
        if (drawn !== i) {
          ctx.clearRect(0, 0, w, h);
          ctx.drawImage(this.sheet, (i % 8) * w, Math.floor(i / 8) * h, w, h, 0, 0, w, h);
          drawn = i;
        }
        if (!this.paused) this.frame = requestAnimationFrame(tick);
      };
      this.setAttribute('playing', '');
      tick(performance.now());
    }

    play() {
      if (this.replay.disabled) {
        this.played = false;
        return;
      }
      this.stop();
      const ctx = this.canvas.getContext('2d');
      if (!ctx || !this.sheet) return;
      this.played = true;
      const duration = this.hasAttribute('welcome') ? 1550 : 1210;
      let start;
      const tick = now => {
        if (start === undefined) {
          this.setAttribute('playing', '');
          start = now;
        }
        const t = Math.max(0, (now - start) / duration);
        if (t >= 1) return this.stop();
        const i = Math.floor(t * size * size);
        ctx.clearRect(0, 0, width, height);
        ctx.drawImage(this.sheet, (i % size) * width, Math.floor(i / size) * height,
          width, height, 0, 0, width, height);
        // A thin oval wake opens out from the board, then dissolves.
        const p = Math.max(0, (t - .31) / .69);
        if (p) {
          ctx.beginPath();
          ctx.ellipse(231, 173, 85 + 132 * p, 4 + 27 * p, -.035, 0, Math.PI * 2);
          ctx.strokeStyle = 'rgba(27, 180, 255, ' + .6 * Math.sin(Math.PI * p) * (1 - p) + ')';
          ctx.lineWidth = 2 - p;
          ctx.stroke();
          // A pinpoint of reflected light travels along the near lip of the wake.
          const angle = Math.PI * (.94 - .9 * p);
          const x = 231 + (85 + 132 * p) * Math.cos(angle);
          const y = 173 + (4 + 27 * p) * Math.sin(angle) - .035 * (x - 231);
          const light = ctx.createRadialGradient(x, y, 0, x, y, 23);
          light.addColorStop(0, 'white');
          light.addColorStop(.14, '#8eeaff');
          light.addColorStop(1, 'rgba(0,160,255,0)');
          ctx.save();
          ctx.globalAlpha = Math.sin(Math.PI * p);
          ctx.translate(0, y * .44);
          ctx.scale(1, .56);
          ctx.fillStyle = light;
          ctx.fillRect(x - 23, y - 23, 46, 46);
          ctx.restore();
        }
        this.frame = requestAnimationFrame(tick);
      };
      this.frame = requestAnimationFrame(tick);
    }
  }

  customElements.define('sp-surfer', SuperAgentSurfer);
})();

/* A compact illustration for two to four concurrent helpers. Keep it outside
   the frequently rebuilt dock so status ticks do not replay the entrance. */
(() => {
  class TeamWave extends HTMLElement {
    clear() {
      clearTimeout(this.timer);
      this.replaceChildren();
      this.hidden = true;
      delete this.dataset.phase;
    }

    disconnectedCallback() { this.clear(); }

    sync(dock) {
      if (dock.hidden) return this.clear();
      const cards = new Map(Array.from(dock.querySelectorAll('.sp-subagent-card'),
        row => [row.dataset.workerId, row]));
      const running = [...cards.keys()].filter(id => cards.get(id).dataset.state === 'running');
      const current = [...this.children].map(node => node.dataset.workerId);
      const ids = [...new Set([...current, ...running])];
      if (ids.length < 2 || ids.length > 4 || ids.some(id => !cards.has(id))) {
        this.clear();
        return;
      }

      if (ids.length !== current.length) {
        this.clear();
        this.dataset.phase = 'split';
        ids.forEach((id, index) => {
          const button = document.createElement('button');
          button.type = 'button';
          button.dataset.workerId = id;
          button.style.setProperty('--shift', ((ids.length - 1) / 2 - index) * 100 + '%');
          button.innerHTML = '<sp-surfer worker aria-hidden="true"></sp-surfer><span></span>';
          button.onclick = () => {
            const row = [...dock.querySelectorAll('.sp-subagent-card')].find(item => item.dataset.workerId === id);
            row?.querySelector('.sp-subagent-head')?.click();
          };
          this.append(button);
        });
      }
      for (const button of this.children) {
        const card = cards.get(button.dataset.workerId);
        const title = card.querySelector('.sp-subagent-who').textContent;
        const state = card.dataset.state;
        button.dataset.state = state;
        button.lastElementChild.textContent = title;
        button.setAttribute('aria-expanded', card.querySelector('.sp-subagent-head').getAttribute('aria-expanded'));
        button.title = [title, card.querySelector('.sp-subagent-task').textContent,
          card.querySelector('.sp-subagent-status')?.textContent].filter(Boolean).join(' · ');
      }

      const finished = ids.every(id => cards.get(id).dataset.state === 'done');
      if (finished && this.dataset.phase !== 'return') {
        if (this.hidden || !this.offsetWidth || matchMedia('(prefers-reduced-motion: reduce)').matches) {
          this.clear();
          return;
        }
        this.dataset.phase = 'return';
        this.timer = setTimeout(() => this.clear(), 1350);
      } else if (!finished) {
        clearTimeout(this.timer);
        this.dataset.phase = 'split';
        this.hidden = dock.querySelector('.sp-subagent-list').hidden;
      }
    }
  }

  customElements.define('sp-team-wave', TeamWave);
})();
