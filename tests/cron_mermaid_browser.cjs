// Run from the repository root with node tests/cron_mermaid_browser.cjs
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const fs = require('node:fs');
const assert = require('node:assert/strict');
const ui = fs.readFileSync('static/ui.js','utf8');
const panels = fs.readFileSync('static/panels.js','utf8');
function section(src, from, to) {
  const start = src.indexOf(from), end = src.indexOf(to, start);
  assert(start >= 0 && end > start, from);
  return src.slice(start, end);
}
const diagram = `flowchart LR
  T([four times daily at fifteen past]) --> R
  subgraph Sources
    S1[a website]
    S2[GitHub]
  end
  S1 --> R
  S2 --> R
  subgraph Processing
    R["systemd unit website-supabase-watch.service"]
    P1["Script check.sh"]
    P2["Fetch website and check JS bundle"]
    P3["Pull GitHub repo and check env file"]
    P4["Restore and commit correct env if legacy found"]
  end
  R --> P1 --> P2 --> P3 --> P4
  P4 --> O["run output only"]
  P4 -.-> W1["writes: GitHub repository"]
  P4 -.-> W2["writes: Telegram"]
  P4 -.-> W3["writes: local log file"]`;
(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH});
  try {
    const page = await browser.newPage();
    const origin = 'https://app.test';
    let fail = true;
    await page.route('**/*', route => {
      const url = new URL(route.request().url());
      if (url.origin !== origin) return route.abort();
      if (url.pathname === '/') return route.fulfill({contentType:'text/html; charset=utf-8', body:'<!doctype html><body></body>'});
      if (!/^\/static\/vendor\/mermaid\/[\d.]+\/mermaid.min.js$/.test(url.pathname)) return route.abort();
      if (fail) return route.abort();
      return route.fulfill({path:'.'+url.pathname});
    });
    await page.goto(origin);
    await page.addScriptTag({content:[
      'const t = s => s, esc = s => s.replaceAll("&","&amp;").replaceAll("<","&lt;");',
      section(panels,'function _cronDiagramSource(', '// ── Task sharing'),
      section(panels,'function _cronDiagramCardHtml(', 'function _cronAgentPromptCardHtml('),
      section(ui,'const _MERMAID_VIEWER_MIN_SCALE', 'function _openMermaidLightbox('),
      section(ui,'let _mermaidLoading=', 'function loadDiffInline('),
      section(ui,'function renderMermaidBlocks(', 'let _katexLoading=')
    ].join('\n')});
    const open = () => page.evaluate(diagram => {
      document.body.innerHTML = _cronDiagramCardHtml({id:'job',diagram});
      renderMermaidBlocks(document.body);
    }, diagram);
    await Promise.all([page.waitForEvent('requestfailed',{timeout:3000}), open()]);
    await page.waitForLoadState('networkidle');
    assert.match(await page.locator('.cron-diagram').innerText(), /flowchart LR/);
    fail = false;
    for (const width of [1440,768,390]) {
      await page.setViewportSize({width,height:800});
      await open();
      await page.waitForSelector('.cron-diagram.mermaid-rendered svg .node',{timeout:4000});
      assert.equal(await page.locator('.cron-diagram svg .node').count(),12);
    }
  } finally { await browser.close(); }
})().catch(err => {console.error(err); process.exitCode = 1;});
