# Notifications per scheduled task

Open **Scheduled tasks**, select a task, and click **Notifications → Enabled / Disabled**
in its details. The change saves immediately. The same setting is available when
creating or editing a task.

This controls completion pop-ups in the WebUI for that task. Turning notifications
off does not pause the task, change its schedule, suppress its output delivery,
or clear unread badges. Open the task's results to inspect completed runs.
The setting belongs to the task, so it applies to everyone receiving that task's
completion pop-ups. Existing tasks default to enabled. Normal task edit
permissions still apply; tasks shown as read-only have a disabled control.

While saving, the button is disabled. A failed save shows an error and retains
the last confirmed state. A late response cannot change another selected task
or profile. Refresh the task after a connection failure if the server may have
received the update.

Verification:

- `./scripts/test.sh tests/test_cron_toast_notifications.py tests/test_scheduled_jobs_scope.py tests/test_cron_editor_validation.py`
- `node tests/cron_notifications_browser.cjs`
- `npm run lint:runtime`

The browser fixture uses the actual detail renderer, toggle handler, and
completion poller with an isolated API stub. It exercises task isolation,
keyboard use, save errors, pending writes, late responses, read-only tasks,
muted pop-ups, and retained unread markers at desktop and mobile widths.
It does not send real task notifications or run scheduled jobs.

### SynthPulse on a watch

Open the watch view and tap **Meldingen** to read recent reports delivered to your personal scout and scheduled-task chats. Tap a report to read it, then **Open gesprek** to continue in its chat. **Meldingen** applies the current task and personal pop-up settings to each result. “Only failures” keeps failed runs, and muted jobs stay out of the watch inbox. **Chats** and **Sinds je weg was** show user-started conversations. Scheduled-job chats, scouts and automated runs remain accessible from their reports. **Reageer** opens the editor for that conversation. In **Typ** or **Reageer**, tap **Dicteer** to insert speech at the cursor or replace a selection. Edit the transcription and tap **Verstuur** to send. The separate **Spreek** shortcut sends a spoken command immediately after recording.

After sending from the editor, the watch opens the conversation at the newest message and updates the reply as the agent writes. Scroll up to keep your place while reading earlier messages. **Naar nieuwste** resumes following. **Taken** opens progress for a run started on the watch.

During a watch run, **Aan het werk** shows the agent’s live plan or recent tool operations. Active tasks pulse, finished tasks have a check mark, and reduced-motion devices show static indicators. You can return to the start screen and tap **Volg opdracht** to resume the progress view.

Open the **Meldingsopties** slider icon beside the **Meldingen** heading, then turn on **Polsmeldingen** on a device that supports Web Push and allow browser notifications. The watch receives a generic wakeup after an eligible result is saved. The job and viewer popup settings also apply to the watch. Silent runs do not wake it. The inbox remains available in browsers without background notifications. The server keeps device subscriptions and the installation’s private VAPID key under its private state directory. Operators can provide a contact URI in `HERMES_WEBUI_VAPID_SUBJECT`.

On the watch, the microphone becomes a stop button during recording. A short check-mark animation confirms a newly finished run, and a new report arriving in an open inbox gains a highlighted edge. Live voice uses a slow pulse while listening, moving bars during a spoken reply and still dots when muted. With reduced motion enabled, the labels and shapes convey the same states.

Tap **Overzicht** at the top of the watch home screen. **Sinds je weg was** compares personal conversations with the reading positions on this device. The first visit sets the baseline. **Lees verder** opens the first unread part of the transcript. Use **Volgende berichten** for a longer backlog or **Naar nieuwste** to catch up. When available for a recently watched run, the overview also shows newly completed plan steps.

**Wacht op jou** groups outstanding questions and approval requests by conversation. Tap a suggested answer or **Typ of dicteer** to resume the waiting question. Approval requests open the existing approval screen with its usual controls. An expired question refreshes the list. **Mijn snelopdrachten** stores editable prompts locally for the current account and profile. Create one from the overview for a new conversation or from **···** in a chat to keep that context. Each shortcut can name its calendar, scout or list. The editor opens before transmission.

Choose **Volg deze opdracht** during a run to receive either its result or an attention alert. **Meldingen → Meldingsopties → Gevolgde opdrachten** keeps updates for seven days. Wrist delivery requires **Polsmeldingen**. In a scout report, **Prijsfilter** limits wrist notifications to reports containing an explicit euro amount below the selected ceiling; the full reports stay in the inbox. Existing job and personal popup preferences still apply.

**Meer → Wijzerplaat** provides the optional Wear OS app and account pairing. Install the signed APK on the watch, open this page in the watch browser and choose **Koppel → Open Watch-app**. Confirm the server on the watch and assign **SynthPulse / Wacht op jou** to a short-text slot in the watch-face editor. Tap the count to open the first pending item. Wear OS schedules count updates (requested every five minutes). A dash means unavailable. Pairing is limited to the count, expires with the browser login or after 30 days, and can be revoked here.

Build from `wear/` with Java 17, Android SDK 35 and Gradle 8.9 using `gradle assembleRelease`. Sign the resulting APK with the installation’s Android release key and place it at `STATE_DIR/watch-push/SynthPulse-Watch.apk` for authenticated download. Removing the APK hides the download option. The web functions also work independently of the native app.

### Bot updates in the org chart

In **Bots → Org chart** or **Studio → Organisation → Org chart**, the **Bot updates** cards show reports delivered to your accessible chats. Select a bot or use the bell beside its name. The count covers recent notifications, including up to five scout reports and five scheduled-task results per responsible bot. Both the task's and your personal pop-up preferences apply to **Notifications**. **Findings for you** also shows the scout reports you can read on the Studio home screen, including quietly delivered reports. A document icon beside a bot opens its findings when it has no notifications. **Read update** opens the full report. For a scout report, type in the field below the report to answer it in place, for example to adjust a draft or have it sent. The bot's own conversation opens beside the report with that report attached, and your active bot stays selected. Questions and approval requests appear there under the same permissions as in chat. **Discuss in chat** opens its original conversation with that specific result attached for a follow-up. For an eligible completion without a delivered chat report, **View task** opens its scheduled-task details.

Scheduled updates in a conversation have their own cards. Long reports can be expanded, and failure or script details sit behind a disclosure. On the watch, the same results appear as short, readable messages.
