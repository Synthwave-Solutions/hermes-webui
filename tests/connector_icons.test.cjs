const assert = require('node:assert/strict');
const {test} = require('node:test');
const fs = require('node:fs');
const icons = require('../static/connector-icons.js');
const friendly = require('../static/tool-friendly.js');

test('local connector assets have fixed paths and consistent picker aliases', () => {
  for (const app of icons.all()) {
    assert.match(app.src, /^static\/(connector-brands\/[a-z0-9-]+\.(svg|png)|synthwave-symbol\.png)$/);
    assert.ok(fs.statSync(app.src).size > 0);
    assert.equal(icons.get(app.key), app);
  }
  assert.equal(icons.get('gmail'), icons.get('google-mail'));
  assert.equal(icons.get('custom:google_calendar_mcp'), icons.get('googlecalendar'));
  assert.equal(icons.get('toolset:gh'), icons.get('github'));
  assert.equal(icons.get('https://example.test/x'), undefined);
});

test('native tools, hosted actions and Workspace commands identify the app', () => {
  for (const [tc, name] of [
    [{name:'mcp__claude_ai_Gmail__search_threads'},'Gmail'],
    [{name:'mcp__codex_apps__google_calendar_list_events'},'Google Calendar'],
    [{name:'mcp.google_drive.list'},'Google Drive'],
    [{name:'mcp__composio__GOOGLESHEETS_GET_VALUES'},'Google Sheets'],
    [{name:'mcp__slack__search_messages'},'Slack'],
    [{name:'mcp_github_list_repos'},'GitHub'],
    [{name:'tool_call',args:{name:'GMAIL_FETCH_EMAILS'}},'Gmail'],
    [{name:'terminal',args:{command:'gmail --as demo@example.test search tomorrow'}},'Gmail'],
    [{name:'terminal',command:'/bin/gws-hermes --as demo@example.test calendar +agenda'},'Google Calendar'],
    [{name:'terminal',command:'gws drive files list'},'Google Drive'],
    [{name:'terminal',command:'gdrive-dwd --as demo@example.test get file'},'Google Drive'],
    [{name:'list_messages',connector:'outlook'},'Outlook'],
  ]) assert.equal(icons.forTool(tc)?.name,name);
  const batch=tools=>icons.forTool({name:'mcp__composio__COMPOSIO_MULTI_EXECUTE_TOOL',args:{tools:tools.map(tool_slug=>({tool_slug}))}});
  assert.equal(batch(['GMAIL_LIST_THREADS','GMAIL_FETCH_EMAILS'])?.name,'Gmail');
  assert.equal(batch(['GMAIL_LIST_THREADS','GOOGLECALENDAR_EVENTS_LIST']),undefined);
});

test('an incidental mention, generic operation or unknown service gets no brand', () => {
  for(const tc of [
    {name:'web_search',args:{query:'Gmail and Outlook'}},
    {name:'read_file',args:{path:'google-calendar.svg'}},
    {name:'terminal',command:'echo gmail search'},
    {name:'mcp__unknown__gmail_search'},
    {name:'list_calendar_events'}, {name:'check_mail'}, {name:'notgmail_list'},
    {name:'gmail.invalid/script'}, {name:'constructor'}, {name:'__proto__'}
  ]) assert.equal(icons.forTool(tc),undefined);
  friendly.setLanguage('nl');
  const search={name:'mcp__claude_ai_Gmail__search_threads',args:{query:'hidden text'},done:false};
  assert.equal(friendly.describe(search).title,'Zoeken in Gmail');
  assert.equal(friendly.describe({...search,done:true}).title,'Gmail doorzocht');
  assert.equal(friendly.describe({...search,is_error:true}).title,'Zoeken in Gmail mislukt');
});
