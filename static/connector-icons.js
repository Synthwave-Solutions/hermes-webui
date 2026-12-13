/* Local connector marks shared by the picker and tool activity. Only this
   registry supplies image paths. Tool metadata never becomes a URL. */
(function(root){
  'use strict';
  const apps = new Map([
    ['airtable', 'Airtable'],
    ['asana', 'Asana'],
    ['attio', 'Attio'],
    ['azure', 'Azure'],
    ['better-trading-agents', 'Better Trading Agents', 'png'],
    ['blender', 'Blender'],
    ['calendly', 'Calendly'],
    ['chrome', 'Chrome'],
    ['clickup', 'ClickUp'],
    ['confluence', 'Confluence'],
    ['designcraft', 'DesignCraft', 'png'],
    ['discord', 'Discord'],
    ['docker', 'Docker'],
    ['dropbox', 'Dropbox'],
    ['effectcraft', 'EffectCraft', 'png'],
    ['facebook', 'Facebook'],
    ['figma', 'Figma'],
    ['filmcraft', 'FilmCraft', 'png'],
    ['fireflies', 'Fireflies'],
    ['git', 'Git'],
    ['github', 'GitHub'],
    ['google', 'Google'],
    ['google-ads', 'Google Ads'],
    ['google-analytics', 'Google Analytics'],
    ['google-calendar', 'Google Calendar'],
    ['google-chat', 'Google Chat'],
    ['google-contacts', 'Google Contacts'],
    ['google-docs', 'Google Docs'],
    ['google-drive', 'Google Drive'],
    ['google-forms', 'Google Forms'],
    ['google-mail', 'Gmail'],
    ['google-maps', 'Google Maps'],
    ['google-meet', 'Google Meet'],
    ['google-search-console', 'Google Search Console'],
    ['google-sheet', 'Google Sheets'],
    ['google-slides', 'Google Slides'],
    ['google-tasks', 'Google Tasks'],
    ['googlecloud', 'Google Cloud'],
    ['hubspot', 'HubSpot'],
    ['instagram', 'Instagram'],
    ['jira', 'Jira'],
    ['kubernetes', 'Kubernetes'],
    ['lemlist', 'Lemlist'],
    ['lightcraft', 'LightCraft', 'png'],
    ['linear', 'Linear'],
    ['linkedin', 'LinkedIn'],
    ['mailchimp', 'Mailchimp'],
    ['microsoft', 'Microsoft'],
    ['microsoft-excel', 'Excel'],
    ['microsoft-power-bi', 'Power BI'],
    ['microsoft-powerpoint', 'PowerPoint'],
    ['microsoft-teams', 'Microsoft Teams'],
    ['microsoft-word', 'Word'],
    ['microsoftsqlserver', 'SQL Server'],
    ['n8n', 'n8n'],
    ['nodejs', 'Node.js'],
    ['notion', 'Notion'],
    ['npm', 'npm'],
    ['omniroute', 'OmniRoute'],
    ['one-drive', 'OneDrive'],
    ['openai', 'OpenAI'],
    ['outlook', 'Outlook'],
    ['pdfcraft', 'PdfCraft', 'png'],
    ['photocraft', 'PhotoCraft', 'png'],
    ['playwright', 'Playwright'],
    ['postgresql', 'PostgreSQL'],
    ['pytest', 'pytest'],
    ['python', 'Python'],
    ['salesforce', 'Salesforce'],
    ['sharepoint-online', 'SharePoint'],
    ['slack', 'Slack'],
    ['soundcraft', 'SoundCraft', 'png'],
    ['sqlite', 'SQLite'],
    ['ssh', 'SSH'],
    ['stripe', 'Stripe'],
    ['synthwave', 'Synthwave', 'png'],
    ['telegram', 'Telegram'],
    ['terraform', 'Terraform'],
    ['tmux', 'tmux'],
    ['trello', 'Trello'],
    ['twenty-crm', 'Twenty'],
    ['vectorcraft', 'VectorCraft', 'png'],
    ['whatsapp-business', 'WhatsApp'],
    ['youtube', 'YouTube'],
    ['zoom', 'Zoom'],
  ].map(([key, name, ext='svg']) => [key, Object.freeze({
    key, name, src: key==='synthwave' ? 'static/synthwave-symbol.png' : 'static/connector-brands/'+key+'.'+ext
  })]));

  // Product names are shared across interfaces, while each switch addresses one source/key.
  const aliases = {
    gh:'github', 'github-pat':'github', ntn:'notion', 'notion-werk':'notion',
    az:'azure', azctx:'azure', 'azure-sandbox':'azure', chromium:'chrome', 'chromium-browser':'chrome',
    'n8n-cloud':'n8n', 'n8n-manager':'n8n', n8nac:'n8n', 'obsidian-fs':'obsidian',
    gcloud:'googlecloud', gcloudctx:'googlecloud', 'gcloud-reauth':'googlecloud', bq:'googlecloud', gsutil:'googlecloud',
    gws:'google', 'gws-hermes':'google', gchat:'google-chat', 'gdrive-dwd':'google-drive',
    kubectl:'kubernetes', 'linkedin-carousel':'linkedin', sqlcmd:'microsoftsqlserver', node:'nodejs', npx:'npm',
    psql:'postgresql', 'pg-dump':'postgresql', 'py.test':'pytest', python3:'python', 'python3.11':'python', pip3:'python',
    sqlite3:'sqlite', scp:'ssh', 'attio-api':'attio', 'mailchimp-api-key':'mailchimp',
    gmail:'google-mail', googlemail:'google-mail', 'google-gmail':'google-mail', 'gws-gmail':'google-mail',
    googlecalendar:'google-calendar', gcal:'google-calendar', 'gws-calendar':'google-calendar',
    googledrive:'google-drive', gdrive:'google-drive', googledocs:'google-docs', googleslides:'google-slides',
    'google-sheets':'google-sheet', googlesheets:'google-sheet', googlemeet:'google-meet', googletasks:'google-tasks',
    googlecontacts:'google-contacts', googlechat:'google-chat', googleads:'google-ads', googleanalytics:'google-analytics',
    'microsoft-outlook':'outlook', microsoftteams:'microsoft-teams', 'ms-teams':'microsoft-teams',
    onedrive:'one-drive', 'microsoft-onedrive':'one-drive', sharepoint:'sharepoint-online', 'microsoft-sharepoint':'sharepoint-online',
    'one-drive-personal':'one-drive', whatsapp:'whatsapp-business', twenty:'twenty-crm',
    gptimg:'openai', 'synthpulse-office':'synthwave',
    'synthwave-docx':'synthwave', 'synthwave-pptx':'synthwave', 'synthwave-dashboard':'synthwave',
  };
  function brandKey(value) {
    if(typeof value !== 'string') return '';
    const slug = value.toLowerCase().replace(/^(custom|toolset):/, '').replace(/_/g, '-').replace(/-(mcp|cli)$/, '');
    return Object.hasOwn(aliases,slug) ? aliases[slug] : slug;
  }
  const get = key => apps.get(brandKey(key));
  const darkMarks = new Set(['attio','github','mailchimp','notion','openai','tmux','twenty-crm']);

  // Match a service at the start of a tool ID, longest name first.
  // Never infer an app from a search term, a file, or the result text.
  function actionApp(id) {
    if(typeof id !== 'string' || !/^[a-z0-9_.-]{1,180}$/i.test(id)) return;
    const words = id.toLowerCase().split(/[_.-]+/).slice(0,4);
    while(words.length) {
      const hit = get(words.join('-'));
      if(hit) return hit;
      words.pop();
    }
  }

  function commandApp(command) {
    if(typeof command !== 'string') return;
    // The local Workspace wrapper places the account before the service.
    const match = command.trimStart().match(/^(?:[\w~./-]+\/)?(gws-hermes|gws|gmail|gdrive-dwd|gcal|gh|az|gcloud|gchat|ntn)(?=\s|$)/);
    if(!match) return;
    const binary = match[1];
    if(binary !== 'gws-hermes' && binary !== 'gws') return get(binary);
    const service = command.trimStart().slice(match[0].length).match(/^\s+(?:--as(?:=|\s+)\S+\s+)?([a-z]+)(?=\s|$)/)?.[1];
    return service ? get('google-'+service) : undefined;
  }

  function forTool(tc) {
    if(!tc) return;
    const args = tc.args || {};
    const name = tc.name === 'tool_call' ? args.name : tc.name;
    if(typeof name !== 'string') return;
    const explicit = get(tc.connector) || (name==='tool_call' ? get(args.connector) : undefined);
    if(explicit) return explicit;
    if(['terminal','shell','bash'].includes(name)) return commandApp(args.command || args.cmd || tc.command || tc.raw_command);
    const id = name.toLowerCase();
    const mcp = id.match(/^mcp(?:__(.+?)__|\.([^.]+)\.)(.+)$/);
    let action = id.replace(/^mcp_(?:codex_apps_|composio_)?/,'');
    if(mcp) {
      const server = (mcp[1] || mcp[2]).replace(/^claude_ai_/,'');
      action = mcp[3];
      if(!['codex_apps','composio','google_workspace','gws','nango'].includes(server)) return get(server);
      if(server==='google_workspace' || server==='gws') return actionApp('google_'+action) || actionApp(action);
    }
    if(action === 'composio_multi_execute_tool' && Array.isArray(args.tools)) {
      // A multi-app batch must not be attributed to just the first service.
      const first = actionApp(args.tools[0]?.tool_slug);
      return first && args.tools.every(tool => actionApp(tool?.tool_slug) === first) ? first : undefined;
    }
    if(action === 'composio_execute_tool') return actionApp(args.tool_slug);
    return actionApp(action);
  }

  function image(app, text) {
    const img = document.createElement('img');
    img.className = 'step-app-icon';
    if(darkMarks.has(app.key)) img.classList.add('step-app-dark-mark');
    img.alt = text?.includes(app.name) ? '' : app.name;
    img.title = app.name;
    img.width = img.height = 18;
    img.src = app.src;
    return img;
  }

  // A missing file must never turn a status indicator into a broken image.
  root.document?.addEventListener('error', event => {
    if(event.target?.classList?.contains('step-app-icon')) event.target.remove();
  }, true);

  const api = Object.freeze({brandKey, get, forTool, image, all: () => Array.from(apps.values())});
  root.SynthPulseConnectorIcons = api;
  if(typeof module !== 'undefined' && module.exports) module.exports = api;
})(globalThis);
