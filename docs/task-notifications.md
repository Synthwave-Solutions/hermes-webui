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

Open the watch view and tap **Meldingen** to read recent reports delivered to your personal scout and scheduled-task chats. Tap a report to read it, then **Open gesprek** to continue in its chat. **Chats** lets you search conversation titles and load earlier messages. **Reageer** opens the editor for that conversation. In **Typ** or **Reageer**, tap **Dicteer** to insert speech at the cursor or replace a selection. Edit the transcription and tap **Verstuur** to send. The separate **Spreek** shortcut sends a spoken command immediately after recording.

After sending from the editor, the watch opens the conversation at the newest message and updates the reply as the agent writes. Scroll up to keep your place while reading earlier messages. **Naar nieuwste** resumes following. **Taken** opens progress for a run started on the watch.

During a watch run, **Aan het werk** shows the agent’s live plan or recent tool operations. Active tasks pulse, finished tasks have a check mark, and reduced-motion devices show static indicators. You can return to the start screen and tap **Volg opdracht** to resume the progress view.

Turn on **Polsmeldingen** on a device that supports Web Push and allow browser notifications. The watch receives a generic wakeup after an eligible result is saved. The job and viewer popup settings also apply to the watch. Silent runs do not wake it. The inbox remains available in browsers without background notifications. The server keeps device subscriptions and the installation’s private VAPID key under its private state directory. Operators can provide a contact URI in `HERMES_WEBUI_VAPID_SUBJECT`.

On the watch, the microphone becomes a stop button during recording. A short check-mark animation confirms a newly finished run, and a new report arriving in an open inbox gains a highlighted edge. Live voice uses a slow pulse while listening, moving bars during a spoken reply and still dots when muted. With reduced motion enabled, the labels and shapes convey the same states.
