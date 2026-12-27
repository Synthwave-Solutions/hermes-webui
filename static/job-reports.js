/* Readable projections of stored scheduler messages. The transcript remains the source. */
(() => {
  'use strict';
  const en = () => document.documentElement.lang.toLowerCase().startsWith('en');
  const words = (nl, english) => en() ? english : nl;

  // Only display fixed explanations. Logs and provider responses stay out of popups.
  function failureReason(info) {
    switch (info?.reason) {
      case 'delivery': return words(
        'De taak is klaar. Het versturen van de uitkomst is mislukt. Controleer waar het bericht naartoe moet en of het daar al staat.',
        'The task finished, but the result could not be delivered. Check the destination and whether the message is already there.');
      case 'review_chat_timeout': return words(
        'Google Chat antwoordde niet op tijd. Daardoor is onzeker of de herinnering is aangekomen. Controleer de chat voordat je iets opnieuw verstuurt.',
        'Google Chat did not reply in time to confirm delivery of the reminder. Check the chat before sending it again.');
      case 'review_chat': return words(
        'Google Chat heeft niet bevestigd dat het bericht is aangekomen. Kijk eerst in de chat om te voorkomen dat je het dubbel verstuurt.',
        'Google Chat did not confirm delivery. Check the conversation before sending the message again.');
      case 'review_change': return words(
        'Buffer heeft niet bevestigd dat de wijziging is opgeslagen. Controleer het bericht in Buffer voordat je het opnieuw aanpast.',
        'Buffer did not confirm that the change was saved. Check the post in Buffer before editing it again.');
      case 'review_pending': return words(
        'Van een eerdere actie ontbreekt de bevestiging. Controleer in Buffer of de post is aangepast en in Google Chat of het bericht al is aangekomen.',
        'An earlier action is still unconfirmed. Check the post in Buffer and the message in Google Chat before trying again.');
      case 'booking_changed': return words(
        'Er is geen afspraak geboekt. De taak kon niet bevestigen dat de behandeling, prijs, duur en formulieren nog kloppen. Controleer de boekingspagina van Motta.',
        'No appointment was booked. The treatment, price, duration or form changed or could not be verified. Check the options at Motta.');
      case 'domain_suspended': return words(
        'De blog is niet gepubliceerd omdat de domeinnaam gaanweuit.nl is geschorst. Laat de beheerder de registratie bij de domeinprovider herstellen.',
        'The blog was not published because the domain gaanweuit.nl is suspended. Ask the administrator to resolve this with the domain provider.');
      case 'projects_paused': return words(
        'Build Engine kon de projecten niet ophalen. De database bij Lovable staat op pauze. Laat de beheerder die weer aanzetten en werk daarna de actiepunten bij.',
        'Build Engine could not load the projects because the Lovable database is paused. Ask the administrator to resume it, then update the action items.');
      case 'cloud_paused': return words(
        'De gegevens zijn niet beschikbaar omdat de database bij Lovable op pauze staat. Laat de projectbeheerder die weer aanzetten.',
        'The data is unavailable because the Lovable database is paused. Ask the project administrator to resume it.');
      case 'database_paused': return words(
        'De database staat op pauze. De taak kan pas bij de gegevens als de beheerder de database weer aanzet.',
        'The database is paused. Ask the administrator to resume it so the task can access the data.');
      case 'inbox_credits': return words(
        'De LinkedIn-inbox kon niet worden gelezen. Er is te weinig tegoed bij Linkup. Vul het tegoed aan om nieuwe berichten te kunnen controleren.',
        'The LinkedIn inbox could not be checked because Linkup has insufficient credit. Top up the account to check new messages.');
      case 'credits': return words(
        'Er is te weinig tegoed om deze taak uit te voeren. Controleer het saldo bij de gekoppelde dienst.',
        'The account has too little credit to run this task. Check the balance with the connected service.');
      case 'missing_folder': return words(
        'De map waarin de taak moet starten ontbreekt. Laat de beheerder controleren of de map is verplaatst of hernoemd.',
        'The folder this task starts in is missing. Ask the administrator to check whether it was moved or renamed.');
      case 'missing_file': return words(
        'De taak kon een bestand of map niet vinden. Controleer of dat nog op de afgesproken plek staat.',
        'The task could not find a file or folder. Check whether it was moved or renamed.');
      case 'sign_in': return words(
        'De gekoppelde dienst accepteert de aanmelding niet meer. Meld je opnieuw aan bij de koppeling.',
        'The connected service no longer accepts the sign-in. Reconnect the account.');
      case 'access': return words(
        'Het account van de taak kreeg geen toegang. Vraag de beheerder om de rechten van dat account te controleren.',
        'The account used by this task was denied access. Ask the administrator to check its permissions.');
      case 'timeout': return words(
        'De taak moest te lang wachten op antwoord. Controleer eerst of de actie al is uitgevoerd voordat je het opnieuw probeert.',
        'The task waited too long for a response. Check whether the action went through before retrying.');
      case 'rate_limit': return words(
        'De dienst kreeg te veel verzoeken kort na elkaar. Wacht even voordat je het opnieuw probeert.',
        'The service received too many requests at once. Wait a little before trying again.');
      case 'address': return words(
        'De server kon het internetadres van de dienst niet vinden. Laat de beheerder het adres en de verbinding controleren.',
        'The server could not find the address of the service. Ask the administrator to check the address and connection.');
      case 'connection': return words(
        'De taak kon de dienst niet bereiken. Controleer of de dienst weer bereikbaar is voordat je het opnieuw probeert.',
        'The task could not reach the service. Check whether the service is back online before trying again.');
      case 'partial_scan': return words(
        'De controle is maar gedeeltelijk uitgevoerd. De voortgang is daarom niet opgeslagen. Laat de controle opnieuw uitvoeren.',
        'The check only finished part of its work, so progress was not saved. Run the check again.');
      case 'invalid_json':
      case 'invalid_format': return words(
        'De taak kon de ontvangen gegevens niet lezen. Laat de beheerder controleren of de bron nog de verwachte gegevens geeft.',
        'The task could not read the data it received. Ask the administrator to check whether the source still returns the expected data.');
      case 'storage_check': return words(
        'De onderhoudstaak kon niet meten hoeveel ruimte tijdelijke bestanden innemen. Laat de beheerder de schijfruimte controleren.',
        'The maintenance task could not measure the storage used by temporary files. Ask the administrator to check disk space.');
      case 'storage': return words(
        'De schijf is vol. De taak kan niets meer opslaan. Laat de beheerder ruimte vrijmaken.',
        'The disk is full and the task cannot save data. Ask the administrator to free up space.');
      case 'service': return words(
        'Een programma dat de taak nodig heeft is gestopt. Laat de beheerder nagaan waarom het programma uitviel.',
        'A program needed by this task stopped. Ask the administrator to check why it stopped.');
      default: return words(
        'De taak kon niet worden afgerond. Er is nog geen uitleg voor deze fout. Laat de beheerder deze poging nakijken.',
        'The task stopped without a clear reason. Ask the administrator to investigate this attempt.');
    }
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

  function successReason(review) {
    if (Number.isInteger(review?.posts) && Number.isInteger(review.channels) && Number.isInteger(review.eligible)) {
      return words(
        `Buffer controleerde ${review.posts} ${review.posts === 1 ? 'bericht' : 'berichten'} op ${review.channels} ${review.channels === 1 ? 'kanaal' : 'kanalen'}. Gepland binnen 24 uur · ${review.eligible}.`,
        `Buffer checked ${review.posts} ${review.posts === 1 ? 'post' : 'posts'} across ${review.channels} ${review.channels === 1 ? 'channel' : 'channels'}. Scheduled within 24 hours · ${review.eligible}.`);
    }
    if (review?.next_inventory) return words(
      'Buffer-controle gelukt. Er staan geen bevestigingen open.',
      'Buffer check completed. There are no outstanding confirmations.');
    return '';
  }

  function runFacts(run, failed) {
    const facts = [];
    const info = failed && run.failure;
    if (Number.isInteger(info?.count)) facts.push(info.count === 1
      ? words('1 onbevestigde actie', '1 unconfirmed action')
      : words(`${info.count} onbevestigde acties`, `${info.count} unconfirmed actions`));
    if (Number.isInteger(info?.streak)) facts.push(words(
      `${info.streak} keer achter elkaar mislukt`, `Failed ${info.streak} times in a row`));
    const inventory = !failed && run.review?.next_inventory;
    const next = new Date(inventory || run.next_run || '');
    if (Number.isFinite(next.getTime())) {
      const label = inventory ? words('Volgende inhoudscontrole', 'Next content check') : (failed ? words('Volgende poging', 'Next attempt') : words('Volgende keer', 'Next run'));
      facts.push(label + ' · ' + next.toLocaleString(en() ? 'en-GB' : 'nl-NL',
        {day:'numeric', month:'short', hour:'2-digit', minute:'2-digit'}));
    }
    return facts;
  }

  // Group only repeated popups within this tab. The task, badges and run history stay visible.
  const alerts = new Map();
  function repeatedAlert(run, now = Date.now()) {
    const key = JSON.stringify([window.__GOV_ME__?.email,
      run.owner_profile || (typeof S !== 'undefined' && S.activeProfile) || 'default', run.job_id]);
    const inventory = run.status === 'ok' && run.review?.next_inventory;
    const cause = inventory ? 'review:' + inventory : run.status === 'error' && run.failure_key;
    if (!cause || !run.job_id) {
      alerts.delete(key);
      return false;
    }
    for (const [id, entry] of alerts) if (now >= entry.until) alerts.delete(id);
    const previous = alerts.get(key);
    if (previous?.cause === cause && (inventory ||
        (run.failure?.streak > 1 && run.failure.streak >= previous.streak))) return true;
    alerts.set(key, {cause, streak:run.failure?.streak || 1, until:now + 3600000});
    return false;
  }

  function statusText(run, fallback) {
    const failed = run.status === 'error';
    const hint = failed ? failureReason(run.failure) : successReason(run.review);
    const message = hint ? [run.name, hint].filter(Boolean).join(' · ') : fallback;
    return [message, ...runFacts(run, failed)].filter(Boolean).join(' · ');
  }

  function result(text, run = {}) {
    const raw = String(text || '').replace(/\r\n/g, '\n').trim();
    let body = raw.replace(/^🗓️ Uitkomst van [^\n]*\n\n/, '')
      .replace(/^[ \t>*\x60_-]{0,6}SCOUT-(?:WEB|LEDGER):[^\n]*(?:\n|$)/gm, '').trim();
    let details = '';
    const deliveryFailed = run.delivery_failed || run.status_detail === 'delivery_failed' || run.failure?.reason === 'delivery' || /^🗓️ [^\n]* is uitgevoerd, maar het versturen naar /.test(body);
    const failed = deliveryFailed || /^🗓️ [^\n]* is mislukt bij de run/.test(body) || (run.status && !['ok','success','completed'].includes(String(run.status).toLowerCase()));
    const summary = !failed && successReason(run.review);
    if (deliveryFailed) {
      details = [failureDetails(run.failure), body].filter(Boolean).join('\n\n');
      body = failureReason({reason:'delivery'});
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
      body = capacity?.[1] || incident || failureReason(run.failure);
    } else if (summary) {
      details = body;
      body = summary;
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
        let outputSummary;
        try { outputSummary = JSON.parse(body).summary; } catch (_) {}
        body = typeof outputSummary === 'string' ? outputSummary.trim() : '';
      }
      if (!body) body = words('De taak is afgerond.', 'The task finished.');
    }
    return {body, details, failed: Boolean(failed), facts:runFacts(run, failed)};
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
