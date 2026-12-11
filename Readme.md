# VazarBot

Discord `!` prefix bot that sends scheduled reminders, appointment alerts, instant popups, and live timers to **VazarApp**, and syncs medical appointments (`!doctor` / `!paramedic`) to a specific **Google Calendar**.

---

## Setup on a New Computer

1. **Clone & install dependencies:**
   ```bash
   git clone https://github.com/Liamsa1212/vazarbot.git
   cd vazarbot
   pip install -r requirements.txt
   ```
2. **Create `.env` from `.env.example`:**
   - Windows PowerShell:
     ```powershell
     Copy-Item .env.example .env
     ```
   - Edit `.env` and fill in `DISCORD_TOKEN` (and `GOOGLE_CALENDAR_ID` if using Google Calendar):
     ```env
     DISCORD_TOKEN=your_discord_bot_token
     VAZARAPP_URL=http://127.0.0.1:5000

     # Google Calendar Sync
     GOOGLE_CALENDAR_ENABLED=true
     GOOGLE_CALENDAR_CREDENTIALS=service_account.json
     GOOGLE_CALENDAR_ID=c_example123456789@group.calendar.google.com
     GOOGLE_CALENDAR_EVENT_MINUTES=30
     ```
3. **Start VazarApp** (in the `vazarapp` folder) and then start **VazarBot**:
   ```bash
   python main.py
   ```

---

## Google Calendar Setup (Choosing One Specific Calendar)

If you have multiple Google Calendars, pick the exact calendar you want appointments synced to:

1. **Create a Service Account key (`service_account.json`):**
   - Open [Google Cloud Console](https://console.cloud.google.com/) → create/select a project.
   - Go to **APIs & Services → Library**, search **Google Calendar API**, and click **Enable**.
   - Go to **APIs & Services → Credentials → Create Credentials → Service Account** → create it.
   - Open that service account → **Keys** tab → **Add Key → Create new key → JSON** → save the downloaded file as `vazarbot/service_account.json`.
   - Open `service_account.json` and copy the `"client_email"` value (example: `vazarbot@my-project.iam.gserviceaccount.com`).

2. **Share only the specific target calendar with that email:**
   - Open [Google Calendar](https://calendar.google.com/).
   - On the left under **My calendars**, hover over the **specific calendar** you want to use → click **⋮ → Settings and sharing**.
   - Under **Share with specific people or groups** → **Add people and groups** → paste the `client_email` → set permission to **Make changes to events** → **Send**.

3. **Copy that specific calendar's ID:**
   - Still in that calendar's **Settings and sharing** page, scroll down to **Integrate calendar**.
   - Copy the **Calendar ID**:
     - For your main calendar, it looks like `yourname@gmail.com`.
     - For a secondary/dedicated calendar (recommended when you have many calendars), it looks like `c_9f8a7b6c5d4e3f2a1b@group.calendar.google.com`.
   - Put that value in `.env` as `GOOGLE_CALENDAR_ID=...` (or change it live in Discord with `!calendar id <calendar_id>`).

4. **Test it from Discord:**
   - Run `!calendar` to verify `Status: 🟢 Ready`.
   - Run `!calendar test` to create a 5-minute test event (`TEST-41 בתור לרופא`) on that exact calendar.

---

## Commands (Default Prefix: `!`)

Multi-word titles, popup messages, and patient names do **not** require quotes. All times default to Israel time (`Asia/Jerusalem`).

### Appointments (Syncs to Google Calendar + VazarApp Alert)
- `!doctor 41 at 15:30` → Desktop alert + Google Calendar event **`41 בתור לרופא`** (alias: `!doc`)
- `!paramedic 41 at 15:30` → Desktop alert + Google Calendar event **`41 בתור לחובש`** (aliases: `!medic`, `!para`)
- `!doctor Alex Rivera in 20m`
- `!doctor Pat in Room 2 at 2:30pm`
- `!appointment dentist Maya tomorrow at 11:00` → Syncs **`Maya בתור לdentist`** (alias: `!appt`)

### Notifications
- `!notify in 10m Standup meeting` (aliases: `!notification`, `!remind`, `!reminder`)
- `!notify in 10 minutes Standup meeting`
- `!notify in 1h 30m Deploy backend`
- `!notify at 2:30pm Daily Sync` / `!notify at 14:30 Daily Sync`
- `!notify tomorrow at 09:00 Weekly review`
- `!jobs` — List pending notifications with IDs (aliases: `!list`, `!reminders`, `!scheduled`)
- `!cancel <job_id>` — Cancel a scheduled alert and remove its linked Google Calendar event (aliases: `!unschedule`, `!rm`)
- `!cancel all` *(Administrator)* — Clear all jobs and linked Google Calendar events

### Alerts & Timers
- `!popup Server restart in 2 minutes!` (aliases: `!alert`, `!pop`)
- `!popup warning Take a stretch break` (`info`, `warning`, `urgent`)
- `!timer 25m Deep work` (aliases: `!countdown`, `!t`)
- `!timers` — List open desktop countdown timers (alias: `!activetimers`)
- `!stoptimer <timer_id>` — Close an active timer remotely (aliases: `!canceltimer`, `!closetimer`)

### Settings & Help
- `!help` / `!help <command>` — Interactive embed help with usage & examples (aliases: `!h`, `!commands`)
- `!calendar` — Show Google Calendar sync status (`status`, `test`, `on`, `off`, `id <id>`, `duration <mins>`)
- `!config` — Show current settings and live VazarApp status (aliases: `!settings`, `!status`)
- `!prefix <new_prefix>` — Change and persist the bot prefix (Administrator)
- `!unknown <on | off>` — Toggle hints on unknown commands (Administrator)
- `!ping` — Check Discord & VazarApp latency
