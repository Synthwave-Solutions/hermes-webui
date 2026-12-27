/* Readable projections of stored scheduler messages. The transcript remains the source. */
(() => {
  'use strict';
  const en = () => document.documentElement.lang.toLowerCase().startsWith('en');
  const words = (nl, english) => en() ? english : nl;

  // Only display fixed explanations. Logs and provider responses stay out of popups.
  function failureReason(info) {
    switch (info?.reason) {
      case 'review_pending': return words(
        'Buffer mist een bevestiging van een eerdere controle. Controleer de publicatiestatus in Buffer en de bijbehorende melding in Google Chat voordat je iets opnieuw verstuurt.',
        'Buffer is missing confirmation for an earlier check. Check the post status in Buffer and the related Google Chat message before resending anything.');
      case 'missing_file': return words('Een bestand of map ontbreekt. Controleer het scriptpad en de werkmap van de taak.', 'A file or folder is missing. Check the script path and working directory.');
      case 'access': return words('Toegang geweigerd. Controleer het gekoppelde account en de toegangsrechten.', 'Access was denied. Check the connected account and its permissions.');
      case 'timeout': return words('De wachttijd is verstreken. Controleer eerst of de actie al is uitgevoerd.', 'The operation timed out. Check whether it already completed before retrying.');
      case 'rate_limit': return words('De dienst heeft de aanvraaglimiet bereikt. Wacht tot de limiet is hersteld.', 'The service reached its request limit. Wait for the limit to reset.');
      case 'connection': return words('Verbinding met de dienst mislukt. Controleer of de dienst bereikbaar is.', 'The connection failed. Check whether the service is reachable.');
      case 'invalid_json': return words('Het antwoord was leeg of ongeldig. Controleer de gegevensbron van de taak.', 'The response was empty or invalid. Check the task’s data source.');
      case 'database_paused': return words('De database is gepauzeerd. Controleer de projectstatus bij de aanbieder.', 'The database is paused. Check the project status with the provider.');
      case 'storage': return words('De opslagruimte is vol. Laat de beheerder schijfruimte vrijmaken.', 'Storage is full. Ask an administrator to free up disk space.');
      case 'service': return words('Een achtergrondservice is mislukt. Controleer het servicelog voor deze uitvoering.', 'A background service failed. Check its service log for this run.');
      case 'exit':
        if (Number.isInteger(info.exit)) return words(
          `Het script stopte met foutcode ${info.exit}. Bekijk de uitvoer van deze run in Geplande taken.`,
          `The script stopped with exit code ${info.exit}. Check this run’s output in Scheduled tasks.`);
    }
    return '';
  }

  function failureDetails(info) {
    const lines = [];
    if (Number.isInteger(info?.count)) lines.push(words('Onbevestigde acties', 'Unconfirmed actions') + ' · ' + info.count);
    if (Number.isInteger(info?.exit)) lines.push(words('Foutcode', 'Exit code') + ' · ' + info.exit);
    if (Number.isInteger(info?.streak)) lines.push(words('Mislukte runs op rij', 'Consecutive failed runs') + ' · ' + info.streak);
    if (info?.only_failures) lines.push(words(
      'Je krijgt voor deze taak alleen pop-ups bij fouten.',
      'This task only shows you popups for failures.'));
    return lines.join('\n');
  }

  // Group only repeated popups within this tab. The task, badges and run history stay visible.
  const alerts = new Map();
  function repeatedAlert(run, now = Date.now()) {
    const key = JSON.stringify([window.__GOV_ME__?.email,
      run.owner_profile || (typeof S !== 'undefined' && S.activeProfile) || 'default', run.job_id]);
    if (run.status !== 'error' || !run.failure_key || !run.job_id) {
      alerts.delete(key);
      return false;
    }
    for (const [id, entry] of alerts) if (now >= entry.until) alerts.delete(id);
    const previous = alerts.get(key);
    if (previous?.cause === run.failure_key && run.failure?.streak > 1
        && run.failure.streak >= previous.streak) return true;
    alerts.set(key, {cause:run.failure_key, streak:run.failure?.streak || 1, until:now + 3600000});
    return false;
  }

  function statusText(run, fallback) {
    if (run.status !== 'error' || !run.failure) return fallback;
    const hint = run.failure.reason === 'delivery'
      ? words('De taak is uitgevoerd, maar het afleveren is mislukt. Controleer de bestemming.', 'The task ran but delivery failed. Check the destination.')
      : failureReason(run.failure);
    return hint ? run.name + ' · ' + hint : fallback;
  }

  function result(text, run = {}) {
    const raw = String(text || '').replace(/\r\n/g, '\n').trim();
    let body = raw.replace(/^🗓️ Uitkomst van [^\n]*\n\n/, '')
      .replace(/^[ \t>*\x60_-]{0,6}SCOUT-(?:WEB|LEDGER):[^\n]*(?:\n|$)/gm, '').trim();
    let details = '';
    const deliveryFailed = run.delivery_failed || run.status_detail === 'delivery_failed' || run.failure?.reason === 'delivery' || /^🗓️ [^\n]* is uitgevoerd, maar het versturen naar /.test(body);
    const failed = deliveryFailed || /^🗓️ [^\n]* is mislukt bij de run/.test(body) || (run.status && !['ok','success','completed'].includes(String(run.status).toLowerCase()));
    if (deliveryFailed) {
      details = [failureDetails(run.failure), body].filter(Boolean).join('\n\n');
      body = words('De taak is uitgevoerd. Het versturen van de uitkomst is mislukt. Controleer de bestemming voordat je opnieuw verstuurt.', 'The task ran, but the result could not be delivered. Check the destination before resending.');
    } else if (failed) {
      details = [failureDetails(run.failure), body].filter(Boolean).join('\n\n');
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
      body = capacity?.[1] || incident || failureReason(run.failure) || words(
        'De taak kon niet worden afgerond. Er is geen specifieke oorzaak beschikbaar in deze melding. Bekijk de uitvoer in Geplande taken.',
        'The task could not finish. This notification has no specific cause. Check the run output in Scheduled tasks.');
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
  window.SPJobReports = {result, message, statusText, repeatedAlert};
})();
