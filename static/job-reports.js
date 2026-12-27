/* Readable projections of stored scheduler messages. The transcript remains the source. */
(() => {
  'use strict';
  const en = () => document.documentElement.lang.toLowerCase().startsWith('en');
  const words = (nl, english) => en() ? english : nl;

  function result(text, run = {}) {
    const raw = String(text || '').replace(/\r\n/g, '\n').trim();
    let body = raw.replace(/^🗓️ Uitkomst van [^\n]*\n\n/, '')
      .replace(/^[ \t>*\x60_-]{0,6}SCOUT-(?:WEB|LEDGER):[^\n]*(?:\n|$)/gm, '').trim();
    let details = '';
    const deliveryFailed = run.delivery_failed || /^🗓️ [^\n]* is uitgevoerd, maar het versturen naar /.test(body);
    const failed = deliveryFailed || /^🗓️ [^\n]* is mislukt bij de run/.test(body) || (run.status && !['ok','success','completed'].includes(String(run.status).toLowerCase()));
    if (deliveryFailed) {
      details = body;
      body = words('De taak is uitgevoerd. Het versturen van de uitkomst is mislukt.', 'The task ran, but the result could not be delivered.');
    } else if (failed) {
      details = body;
      const capacity = body.match(/^Scheduled task "[^\n]*" could not run\. ([^\n]+)/);
      const gaanwe = String(run.job_id) === '0252330b95c8' && body.includes('[CRON_FAILURE]');
      const blocked = gaanwe && [...body.matchAll(/^- Instagram blokkeert de publicatie van (\d{2}:\d{2})\./gm)].map(match => match[1]);
      let incident = '';
      if (blocked?.length && (body.match(/^- /gm) || []).length === blocked.length) {
        const times = [...new Set(blocked)].sort().join(words(' en ', ' and '));
        incident = words(
          `Instagram houdt de feedpublicatie van ${times} tegen. Controleer de accountstatus van @gaanweuit voordat je opnieuw publiceert.`,
          `Instagram is blocking the feed post scheduled for ${times}. Check the account status of @gaanweuit before publishing again.`
        );
        if (blocked.length > 1) {
          incident = words(
            `Instagram houdt de feedposts van ${times} tegen. Controleer de accountstatus van @gaanweuit voordat je opnieuw publiceert.`,
            `Instagram is blocking the feed posts scheduled for ${times}. Check the account status of @gaanweuit before publishing again.`
          );
        }
      } else if (gaanwe && body.includes('- Instagram heeft een mislukte post') && !/^- (?!Instagram )/m.test(body)) {
        const pending = body.match(/^- Instagram heeft nog geen bevestigde publicatie voor (\d{2}:\d{2})\./m);
        incident = words('Een Instagram-post van @gaanweuit is mislukt.', 'An Instagram post from @gaanweuit failed.');
        if (pending) incident += words(
          ` Voor de post van ${pending[1]} wachtte Buffer tijdens deze controle nog op bevestiging.`,
          ` At the time of this check, Buffer was still awaiting confirmation for the ${pending[1]} post.`
        );
        incident += words(' Controleer de publicatiestatus in Buffer.', ' Check the publishing status in Buffer.');
      }
      body = capacity?.[1] || incident || words('De taak kon niet worden afgerond.', 'The task could not finish.');
    } else if (/^🗓️ [^\n]*maar er is geen uitkomst bewaard\./.test(body)) {
      body = words('De taak is afgerond zonder bewaarde uitkomst.', 'The task finished without a saved result.');
    } else {
      if (/^# Cron Job: /.test(body)) {
        const output = body.match(/^#{1,2} Response[^\n]*\n([\s\S]*)/m) ||
          body.match(/^\*\*Mode:\*\* no_agent \(script\)\s*\n---\s*\n([\s\S]*)/m);
        if (!output) details = body;
        body = output ? output[1].trim() : '';
      }
      if (/^(?:\{|\[\s*[{"]|Traceback \(most recent call last\)|(?:\d{4}-\d\d-\d\d[ T][\d:.+-]+ )?\[?(?:INFO|DEBUG|ERROR|WARN(?:ING)?)\b)/.test(body)) {
        details = body;
        let summary;
        try { summary = JSON.parse(body).summary; } catch (_) {}
        body = typeof summary === 'string' ? summary.trim() : '';
      }
      if (!body) body = words('De taak is afgerond.', 'The task finished.');
    }
    return {body, details, failed: Boolean(failed)};
  }

  function message(msg, session = {}) {
    if (msg?.role !== 'assistant' || typeof msg.content !== 'string') return null;
    const link = session?.cron_job;
    if (msg.cron_context?.job_id) {
      const scout = link?.kind === 'scout' || msg.content.startsWith('Hier deelt Scout ');
      return {title: words(scout ? 'Over deze scout' : 'Over deze taak', scout ? 'About this scout' : 'About this task'),
        body: words('Hier vind je de updates. Je kunt in dit gesprek vragen stellen over een uitkomst.',
          'Updates appear here. Ask a follow-up question about any result in this conversation.'),
        details: msg.content, intro:true};
    }
    const run = msg.cron_delivery;
    if (!run?.job_id) return null;
    const scout = run.kind === 'scout' || (link?.job_id === run.job_id && link.kind === 'scout');
    return {...result(msg.content, run), kind: scout ? 'scout' : 'task',
      title: run.job_name || words(scout ? 'Scoutupdate' : 'Taakupdate', scout ? 'Scout update' : 'Task update')};
  }
  window.SPJobReports = {result, message};
})();
