# IPCMS+ — Phase 3 (Complete)

**AI-Powered Healthcare · Smart Monitoring · Better Care**

This is the complete build of the Integrated Patient Care Management
System across all three phases:

- **Phase 1** — project structure, MySQL connection, role-based auth
  (Patient / Doctor / Administrator), the glassmorphism landing page.
- **Phase 2** — every dashboard wired to real, database-backed logic:
  doctor & specialty management, appointment booking with conflict-safe
  slot scheduling, cardiac health records with Plotly trend graphs, and
  role-scoped analytics.
- **Phase 3** (this build) — the **SmartCare AI** / **Doctor Insight AI**
  chat assistants (Groq), an ML cardiac risk-screening model, downloadable
  PDF health reports, a full visibility/contrast pass across the entire
  app, and an accessibility large-text mode for low-vision and senior users.

---

## 🩹 The visibility bugs you reported — what was actually wrong

You were right that text was disappearing across the app, and it came
down to two separate root causes, both now fixed:

**1. The app had no dark-theme config, so it was silently running on
Streamlit's default *light* theme.** Custom CSS only overrode the
elements it explicitly targeted (buttons, a few input types); every
native widget it *didn't* touch — dropdown menus, calendar popovers,
number/time inputs, alerts, expanders — fell back to light-theme colors
(dark text) sitting on your dark gradient background. That's the
"doctor details in black text" bug in your screenshot.
→ **Fixed by `.streamlit/config.toml`**, which sets `base = "dark"` so
every native element starts from a dark-appropriate palette.

**2. Every "card" in the app was built by opening a `<div>` in one
`st.markdown()` call and closing it in another, with the real inputs/
buttons/text rendered by separate calls in between.** Streamlit renders
each `st.markdown()`/`st.write()` call as its own sibling element in the
page — a div opened in one call **does not** actually wrap content from
later calls. So those cards rendered as an empty styled box, followed by
completely unstyled, low-contrast floating text right below it (exactly
what your screenshot shows under "Latest Vitals" / "Upcoming
Appointments"). This is also why the login email field looked
white-on-white: the "card" wrapper wasn't really applying a background
to the input at all.
→ **Fixed by rebuilding every multi-widget card with `st.container(border=True)`**,
Streamlit's real nestable container, across `dashboard/admin.py`,
`dashboard/doctor.py`, `dashboard/patient.py`, and `views/auth.py`.

On top of those two structural fixes, `assets/css/style.css` now:
- Forces a **dark input background + near-white text** (`#1A2740` / `#FFFFFF`)
  on every input type — text, number, date, time, textarea, select — including
  an autofill override so Chrome/Safari autofill can't repaint it white,
  and an explicit rule for select/date **popover menus**, which render in a
  browser-level portal outside the normal component tree and need their own rule.
- Raises the base font size app-wide (`17px` root, bigger still with Large
  Text Mode) and increases label/tab/button/alert font sizes and weights.
- Adds a real **Large Text Mode** toggle in the sidebar for low-vision and
  senior users (see Accessibility below).

If you still see any stale styling after pulling this build, hard-refresh
the browser tab (Ctrl/Cmd+Shift+R) — browsers aggressively cache CSS.

---

## ✅ Phase 3 features

### 🤖 AI Assistants (Groq-powered)
- **SmartCare AI** (Patient dashboard) — a plain-language chat assistant
  grounded in *that patient's own* vitals history, trend direction, and
  upcoming appointments. Never diagnoses or prescribes; tells the patient
  to book an appointment for anything decision-worthy; leads with an
  emergency-care message if symptoms sound urgent; and adapts its tone
  for children/teens and senior citizens based on the patient's age.
- **Doctor Insight AI** (Doctor dashboard) — a clinical decision-support
  chat, grounded in a doctor-selected patient's vitals + the ML risk
  score. Uses clinical language, cites the actual numbers from context,
  and frames suggestions as decision support, never as instructions.
- Both assistants persist conversation history per user (`chat_messages`
  table) and have a "Clear Conversation" button.
- If `GROQ_API_KEY` isn't set, both tabs show a clear setup notice
  instead of silently failing — see **Groq Setup** below.

### 🧠 ML Cardiac Risk Screening
- `machine_learning/risk_model.py` trains a scikit-learn Logistic
  Regression pipeline at process start on a synthetic dataset derived
  from clinical normal ranges (heart rate, BP, troponin, ejection
  fraction, cardiac output, SpO₂, age) — a standard, honest approach for
  a student project since no real patient dataset is wired in.
- Every prediction returns a **Low / Moderate / High** badge, a 0–100
  score, and the specific out-of-range factors driving it.
- Shown on Patient "My Health", Doctor "Patient Records", and Admin
  "Medical Records" — always next to a plain-language disclaimer that
  it's a decision-support demo, not a diagnostic tool.

### 📄 PDF Health Reports
- `services/report_service.py` (fpdf2) generates a branded PDF with
  patient info, the ML risk assessment, and the full vitals history
  table — downloadable from Patient/Doctor/Admin with one click.

### ♿ Accessibility
- **Large Text Mode** toggle in the sidebar (all roles) scales up text
  app-wide — aimed at low-vision users and senior citizens.
- SmartCare AI automatically simplifies its language for patients under
  18 and adds extra clarity/pacing for patients 65+, based on date of
  birth already on file — no extra setup needed.
- High-contrast input styling (see above) benefits everyone, but
  especially anyone with low vision.

### 📊 More attractive analytics
- Every chart now uses a consistent bright accent palette, rounded bars,
  a donut-style status chart, and dark-theme-matched gridlines/fonts —
  see `graphs/analytics_charts.py` and `graphs/health_charts.py`.
- Cards, chat bubbles, and buttons have subtle hover/enter animations
  (`assets/css/style.css`) so the dashboards feel alive, not static.

---

## 🔑 Groq Setup (required for the AI Assistants)

The chat assistants use [Groq](https://groq.com)'s free, fast LLM API
(OpenAI-compatible). Everything else in the app works without this —
only the SmartCare AI / Doctor Insight AI tabs need it.

1. Go to **https://console.groq.com** and create a free account.
2. Go to **https://console.groq.com/keys** → click **"Create API Key"**
   → copy the key (starts with `gsk_...`).
3. Open your `.env` file (copy `.env.example` to `.env` first if you
   haven't) and paste it in:
   ```env
   GROQ_API_KEY=gsk_your_real_key_here
   GROQ_MODEL=llama-3.3-70b-versatile
   ```
4. Restart the app (`streamlit run app.py`). The AI tabs will now show
   a live chat box instead of the setup notice.

You can swap `GROQ_MODEL` for any other model in your Groq account
(e.g. a smaller/faster one) without touching any code.

---

## Folder Structure

```
IPCMS+/
├── app.py                        # Entry point & router (streamlit run app.py)
├── requirements.txt
├── .env.example
├── .streamlit/
│   └── config.toml               # Phase 3: dark theme (root cause fix)
├── config/
│   └── settings.py               # Reads .env: DB_CONFIG / APP_CONFIG / AI_CONFIG
├── database/
│   ├── db.py                     # Engine, session factory, init_database()
│   └── models.py                  # SQLAlchemy models (incl. chat_messages)
├── authentication/
│   ├── security.py               # bcrypt hash/verify
│   ├── validators.py             # email & password rules
│   └── auth_service.py           # register_user, authenticate_user, create_doctor_account
├── views/
│   ├── landing.py                 # Public landing page
│   └── auth.py                    # Login + Register (now real containers)
├── dashboard/
│   ├── common.py                   # Shared sidebar/header + Large Text Mode toggle
│   ├── admin.py
│   ├── doctor.py
│   └── patient.py
├── utils/
│   ├── ui.py                      # CSS loader, risk badge, chat renderer, accessibility
│   └── session.py                  # st.session_state helpers (routing/auth state)
├── services/                      # All business logic (no UI code)
│   ├── specialty_service.py
│   ├── doctor_service.py           # CRUD, search, availability slots
│   ├── appointment_service.py      # booking, status changes, analytics queries
│   ├── health_record_service.py    # vitals CRUD + trend data
│   ├── patient_service.py
│   ├── chat_service.py             # Phase 3: AI chat history persistence
│   └── report_service.py           # Phase 3: PDF report generation
├── graphs/                        # Plotly figures
│   ├── health_charts.py            # patient vitals trend line/grid
│   └── analytics_charts.py         # admin/doctor analytics charts
├── ai/                             # Phase 3: AI Assistant
│   ├── groq_client.py              # Cached Groq API wrapper
│   ├── prompts.py                  # System prompts (patient / doctor personas)
│   └── health_assistant.py         # Builds grounded context, orchestrates replies
├── machine_learning/               # Phase 3: ML risk screening
│   └── risk_model.py               # scikit-learn pipeline + synthetic training data
├── assets/css/style.css            # Glassmorphism theme + full contrast/animation pass
```

> **Note on `views/` vs `pages/`:** Streamlit auto-turns any folder
> literally named `pages/` into its own built-in multi-page navigation
> sidebar. Since we're doing custom session-based routing (so login/
> register/dashboards feel like one seamless app, not separate
> Streamlit pages), this folder is named `views/` instead to avoid that
> conflict.

---

## Setup & Run

### 1. Create a virtual environment
```bash
python3 -m venv venv

# macOS / Linux
source venv/bin/activate

# Windows
venv\Scripts\activate
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Set up MySQL
Make sure MySQL is running, then create the database:
```sql
CREATE DATABASE IF NOT EXISTS patient_care_db;
```
The app calls `create_all()` on startup, which safely creates any
missing tables (including the new `chat_messages` table Phase 3 uses).

### 4. Configure environment variables
```bash
cp .env.example .env
```
Edit `.env` with your real MySQL credentials, a default admin
email/password, and (optionally, for the AI tabs) your `GROQ_API_KEY`
— see **Groq Setup** above.

### 5. Run the app
```bash
streamlit run app.py
```
Open the URL Streamlit prints (usually `http://localhost:8501`).

### 6. Log in as Administrator
Use the `DEFAULT_ADMIN_EMAIL` / `DEFAULT_ADMIN_PASSWORD` from your
`.env` file on the **Administrator** login tab — this account is
created automatically the first time the app starts. From there,
create Specialties, then Doctors (Doctors tab → Create Doctor), then
add availability slots so patients can book appointments.

---

## Troubleshooting

- **"Could not connect to MySQL"** — double-check `DB_HOST`, `DB_PORT`,
  `DB_USER`, `DB_PASSWORD` in `.env`, and confirm MySQL is running and
  reachable on that host/port.
- **"Access denied for user"** — your MySQL user needs `SELECT`,
  `INSERT`, `UPDATE`, `CREATE` privileges on `patient_care_db`.
- **Typed text or dropdown text looks invisible** — this should now be
  fixed everywhere (see the section above). If you still see it after
  pulling this build, hard-refresh the browser (Ctrl/Cmd+Shift+R) to
  clear cached CSS, and confirm `.streamlit/config.toml` made it into
  your project folder (it's easy to miss since it's a hidden folder).
- **AI Assistant tab shows a setup notice instead of a chat box** — you
  haven't added `GROQ_API_KEY` to `.env` yet, or the app hasn't been
  restarted since you added it. See **Groq Setup** above.
- **PDF report button errors out** — make sure `fpdf2` installed
  correctly (`pip show fpdf2`); it's a pure-Python package with no
  system dependencies, so this is almost always a missed
  `pip install -r requirements.txt`.

## What's NOT included (explicitly out of scope)

- Email notifications / SMTP (placeholders exist in `.env.example` for
  a future phase)
- Google Login (placeholder exists in `.env.example`)
- Billing/insurance, video consultations

If you want any of these next, just ask.

---

## 💊 Feature Expansion — E-Prescription, Pharmacy, Calendar & Analytics

This build adds a full prescription/pharmacy module and real calendars
on top of the existing app **without changing any existing feature,
theme, chatbot, or authentication** — everything below is additive.

### New files
```
database/migration_prescriptions.sql   # optional manual SQL (auto-run too)
database/medicine_seed_data.py         # 531-row generic medicine catalogue
services/medicine_service.py           # pharmacy CRUD + stock management
services/prescription_service.py       # e-prescription create/list/analytics
services/prescription_pdf_service.py   # Feature 11: prescription PDF + QR
utils/calendar_ui.py                   # Feature 6: Month/Week/Day calendar
```

### Modified files
```
database/models.py     -- + Medicine, Prescription, PrescriptionItem tables
database/db.py         -- + one-time medicine catalogue seed on startup
dashboard/common.py    -- + Pharmacy/Prescription nav items, IPCMS+ branding
dashboard/patient.py   -- + Pharmacy tab (My Prescriptions / Browse Pharmacy),
                           + Calendar sub-tab under Appointments
dashboard/doctor.py    -- + Prescription tab (New / Latest), + Calendar
                           sub-tab, + prescription analytics
dashboard/admin.py     -- + Pharmacy tab (inventory/add/stock), + Prescriptions
                           tab (doctor/date-wise), + Hospital Calendar,
                           + pharmacy/prescription analytics + low-stock table
graphs/analytics_charts.py -- + prescription & pharmacy chart functions
config/settings.py, app.py, README.md -- SmartCare AI+ renamed to IPCMS+
requirements.txt       -- + qrcode, Pillow (for the prescription PDF QR code)
```
The existing chatbot keeps its own name **"SmartCare AI"** in the nav —
only the product/site branding was renamed, per your instructions.

### Database changes
Three new tables: `medicines`, `prescriptions`, `prescription_items`
(see `database/migration_prescriptions.sql`). They're also created
automatically by `init_database()` on first run, same as every other
table — no manual migration is required. The medicine catalogue
(531 SKUs across 16 categories, generated from ~180 real Indian
generic drugs × common strengths × manufacturer SKUs) is seeded once,
automatically, the first time the `medicines` table is empty.

### New Python packages
```
qrcode==7.4.2
Pillow==10.4.0
```
Already added to `requirements.txt` — just re-run:
```bash
pip install -r requirements.txt
```

### How to use the new features
1. **Doctor → Prescription → New Prescription**: search/select a
   patient, add a diagnosis, search medicines from the 531-item
   catalogue, set dosage/frequency/duration/quantity/timing
   (Morning/Afternoon/Night, Before/After Food, After Dinner, Before
   Sleep), click *Add Medication* as many times as needed, then
   *Issue Prescription*. Stock is drawn down automatically.
2. **Doctor → Prescription → Latest Prescriptions**: search, open,
   edit diagnosis/advice/notes, cancel, or download the PDF.
3. **Patient → Pharmacy → My Prescriptions**: see every prescription
   issued to you with medicine cards and a one-click PDF download.
   **Browse Pharmacy** lets you search/filter the full catalogue.
4. **Admin → Pharmacy**: full CRUD on medicines, stock adjustments,
   and a low-stock dashboard. **Admin → Prescriptions**: every
   prescription system-wide, filterable by doctor and date range.
5. **Calendar**: a Month/Week/Day calendar with colour-coded status
   is now a tab inside *Appointments* in all three portals (Patient,
   Doctor, and Admin's "Hospital Calendar").
6. **Analytics**: Doctor and Admin Analytics tabs now include
   prescriptions-per-day, most-prescribed medicines, stock-by-category,
   and top-doctors-by-prescriptions charts.

### Verifying it boots cleanly
```bash
pip install -r requirements.txt
streamlit run app.py
```
On first run you'll see a one-time log line
`Seeded medicines into the pharmacy catalogue.` — after that the seed
is a no-op. Every existing page (chatbot, vitals, appointments,
analytics, auth) is unchanged and continues to work exactly as before.

---

## 🚀 Milestone 3 — AI Chatbot Upgrade, Unified Reports, Voice & OCR

Everything below is **additive**, on top of everything above — no
existing UI, animation, gradient, or feature was changed or removed.

### New files
```
services/document_service.py       # PDF/image text extraction (upload feature)
services/medicine_service.py       # + brand_name/expiry_date, image upload, expiring-soon query
ai/voice_service.py                 # Speech-to-text (Groq Whisper) + text-to-speech (gTTS), 3 languages
ai/prescription_flow.py             # In-chat doctor "Prescription Assistant" (confirm-before-save)
utils/report_renderer.py            # Unified HTML report engine (prescription + health reports)
utils/chat_extras.py                # Shared upload/mic/language controls for all 3 chat tabs
database/migration_milestone3.sql   # Adds medicines.brand_name + medicines.expiry_date
```

### Modified files
```
database/models.py         -- Medicine: + brand_name, expiry_date
ai/tool_functions.py       -- + 6 patient tools, + 4 doctor tools, + 7 admin pharmacy CRUD tools
ai/prompts.py               -- extended all 3 role prompts with prescription/pharmacy/privacy rules
dashboard/patient.py        -- chat tab: upload/mic/language/TTS + health & prescription report widgets
dashboard/doctor.py         -- chat tab: same controls + in-chat Prescription Assistant wiring
dashboard/admin.py          -- chat tab: mic/language only (no upload, by design, see Privacy below);
                                Pharmacy tab: brand name, expiry date, real image upload, expiring-soon panel
services/report_service.py -- + generate_patient_health_report() (HTML+PDF bundle)
services/prescription_pdf_service.py -- + generate_prescription_html()
requirements.txt           -- + pdfplumber, pytesseract, gTTS
```

### 1. Prescription-aware & pharmacy-aware chatbot
Every role's chatbot now has real tools reading (and, for doctors/admins, writing) live
prescription/pharmacy data — never invented by the LLM:
- **Patient**: "what's my latest prescription", "explain my prescription", "is X medicine available",
  "generate my health report" — all answered from MySQL via `ai/tool_functions.py`.
- **Doctor**: read-only pharmacy search, viewing a patient's own prescriptions, and — the
  biggest addition — saying *"create a prescription for Reshma"* opens the in-chat
  **Prescription Assistant** (`ai/prescription_flow.py`), a deterministic Streamlit form.
  The LLM can open this form but can **never** write a prescription to MySQL itself; only
  the doctor's own "Confirm & Save" click does that — exactly the same safety pattern the
  existing appointment-booking chat flow already used.
- **Admin**: full pharmacy CRUD via chat (`create_medicine_tool`, `update_medicine_stock_tool`,
  `deactivate_medicine_tool`), with deactivation requiring an explicit two-step confirmation.
  **By design, the admin's tool set has no function capable of reading an individual
  patient's prescription or report content** — this is enforced structurally (the function
  simply doesn't exist in `build_admin_tools`), not just by prompt instruction.

### 2. Unified HTML + PDF report engine
`utils/report_renderer.py` is the single source for both the Prescription report and the
Patient Health report (with heart-rate/SpO₂/ejection-fraction trend charts, rendered with
matplotlib and embedded directly in the HTML — no data is ever fabricated; a chart simply
doesn't render if there are fewer than 2 recorded data points). Every "Preview" button in
the app renders this HTML through `st.components.v1.html(...)`, so the user always sees a
real formatted report — never raw HTML source.

### 3. Upload + OCR + PDF analysis (chatbot)
Every chat tab except Admin's (see Privacy above) has a **📎 Upload Report** control
supporting PDF/PNG/JPG. Uploaded text is extracted (`services/document_service.py`, via
`pdfplumber` for PDFs and `pytesseract` OCR for images) and kept as **temporary
conversation context** — it's folded into the next few prompts sent to the LLM, but is
never written to any database table, and the extraction itself never invents text it
couldn't actually read.

**⚠️ One real setup step for OCR (Windows):** `pytesseract` is a thin Python wrapper — it
needs the actual **Tesseract OCR engine** installed separately (it isn't a pip package).
Download it from https://github.com/UB-Mannheim/tesseract/wiki, install it, and either add
it to your PATH or set `pytesseract.pytesseract.tesseract_cmd` to its `.exe` path. Without
this step, **PDF uploads still work fully**; only image OCR shows a friendly
"OCR isn't set up yet" message instead of crashing.

### 4. Voice input & output, 3 languages
Every chat tab has a 🎤 mic (`st.audio_input`, native to modern Streamlit) and a language
selector (English / தமிழ் / हिन्दी). Speech-to-text reuses your **existing Groq API key**
(Groq hosts an OpenAI-compatible Whisper endpoint, so no second AI provider or key is
needed). Text-to-speech uses `gTTS`, which needs outbound internet access at speak-time —
same as the chatbot's existing Groq calls already require. Only the latest assistant reply
gets a "🔊 Play response" button, which is what naturally prevents overlapping audio.

### 5. Pharmacy: images, brand name, expiry date
The `medicines` table gained `brand_name` and `expiry_date` (see
`database/migration_milestone3.sql` — also auto-applied by `init_database()` for a fresh
database; run the `.sql` by hand once if you have an *existing* `medicines` table that
predates this migration). Medicine photos are saved to `assets/uploads/medicines/` on disk
and only the relative path is stored in MySQL — never a BLOB — and are visible (read-only)
in the Doctor's medicine search and the Patient's Browse Pharmacy cards.

### Verifying Milestone 3 works
```bash
pip install -r requirements.txt
# Windows only, for image OCR: install Tesseract from the link above
streamlit run app.py
```
Try, in any chat: *"what's my latest prescription"* (patient), *"create a prescription for
[patient name]"* (doctor), *"show low-stock medicines"* (admin) — then try the 🎤 and 📎
buttons. Everything from Milestone 1 and 2 continues to work exactly as before.

---

## Milestone 4 — SMTP doctor provisioning, chatbot reliability, pharmacy UI

Milestone 4 is an **enhancement phase**: nothing above was rebuilt or redesigned. The
glassmorphism UI, navigation, dashboards, auth flow, and every Milestone 1–3 feature are
untouched except where a specific fix is called out below.

### What changed, in one line each
1. **SMTP doctor account provisioning** — Admin → Doctors → Create Doctor now emails the
   new doctor's login credentials automatically.
2. **Chatbot medication answers are no longer restricted to the hospital catalogue** — an
   uploaded medicine photo/label is explained using general medical knowledge when it isn't
   in the pharmacy database, in a structured Markdown table, instead of refusing or listing
   unrelated hospital medicines.
3. **OCR path fixed for non-Windows machines** — the Tesseract binary path was hard-coded to
   a single Windows install location; it now reads `TESSERACT_PATH` from `.env`, falls back
   to whatever's on the system `PATH`, and only then falls back to the old Windows default.
4. **Uploaded chat files persist** — an uploaded image/PDF used to vanish from the
   conversation on the next rerun. It's now saved to disk and shown inline in that exact
   chat bubble forever, across reruns, refreshes, and re-logins.
5. **Pharmacy inventory tab got filters + pagination** — stock/status filters, sorting, and
   15-per-page pagination replace the old "render up to 150 full edit-forms at once" screen.
6. **Chat replies can match the selected voice language** — Tamil/Hindi selections now ask
   the model to reply in that language, not just transcribe speech into it.

### 1. SMTP Setup (Part 1 of the brief)
The **Admin is still the only role that can create a doctor account** — nothing changed
about who can provision doctors, or the fact that the account is created in MySQL first.
What's new is the automatic welcome email sent right after.

**One-time setup:**
1. Create a **real, dedicated Gmail account** for sending — e.g. `noreply.ipcms@gmail.com`.
   (You cannot send from `no-reply@gmail.com` — that address doesn't exist.)
2. On that Gmail account, go to **Google Account → Security** and turn on **2-Step
   Verification** (required before Google will issue an App Password).
3. Go to **Google Account → Security → App passwords**, create one for "Mail", and copy the
   16-character password it gives you.
4. In your project's `.env` (copy from `.env.example` if you haven't already), set:
   ```
   SMTP_HOST=smtp.gmail.com
   SMTP_PORT=587
   SMTP_USERNAME=noreply.ipcms@gmail.com
   SMTP_PASSWORD=<the 16-character App Password from step 3 — NOT your Gmail login password>
   SMTP_FROM_NAME=IPCMS+ No Reply
   APP_LOGIN_URL=http://localhost:8501
   ```
5. Restart Streamlit (`streamlit run app.py`) so the new `.env` values are picked up.
6. **Test it:** Admin Dashboard → Doctors → Create Doctor tab → fill in the doctor's real,
   checkable email address as **Doctor Official Email** (this field is also their login
   username) → Create Doctor Account. You'll see two separate, clearly-labelled results:
   - ✅ *Doctor account created* (this always reflects MySQL, independent of email)
   - 📧 *Credentials email sent to ...* — or ⚠️ a plain-English reason it failed (e.g. bad
     App Password), so a failed email is never mistaken for a failed account, or vice versa.

No SMTP credentials are ever hard-coded, logged, or shown in the UI — they're read once
from `.env` via `config/settings.py`'s `SMTP_CONFIG` and used only inside
`services/email_service.py`. If SMTP isn't configured yet, doctor creation still works
exactly as before; you'll just get a warning that credentials need to be shared manually.

### 2. OCR setup (Part 4 of the brief)
Tesseract still needs to be installed as a **system binary** (not a pip package) — that
hasn't changed. What's fixed is *how the app finds it*:
- If `TESSERACT_PATH` is set in `.env`, that exact path is used (any OS).
- Otherwise, if `tesseract` is already on your system `PATH` (the normal case after
  `sudo apt install tesseract-ocr` on Linux or `brew install tesseract` on macOS), it's used
  automatically — no `.env` change needed.
- Otherwise, the app falls back to the old Windows default
  (`C:\Program Files\Tesseract-OCR\tesseract.exe`) so existing Windows setups keep working.

**Test it:** upload a medicine strip/box photo (even one *not* in your pharmacy catalogue,
e.g. a rare prescription drug) in any chat and ask "explain this medication" — you should
get a structured `### Medication Overview` table, not a refusal or a list of unrelated
hospital medicines. If the photo is too blurry to read, the assistant will say so plainly
and ask for a clearer one instead of guessing a medicine name.

### 3. Chat upload persistence (Part 3 of the brief)
Uploaded chat files (image/PDF) are now saved under `assets/uploads/chat/<user_id>/` and
the message they were attached to records `attachment_name` / `attachment_path` /
`attachment_type` in `chat_messages` (see `database/migration_milestone4.sql` — also
auto-applied by `init_database()` on next app start, same idempotent pattern as the
Milestone 3 `medicines` migration). Reopen the chat tab, refresh the page, or log back in
later — the attached image/file still shows inline exactly where it was sent.

### 4. Pharmacy inventory UI (Part 9 of the brief)
Admin → Pharmacy → Medicine Inventory now has **Search + Category + Stock + Status filters**,
a **Sort by** dropdown, and **pagination (15 per page)** — instead of building a full
edit-form for every medicine in the catalogue on every rerun. Doctor/Patient pharmacy views
were already read-only and are unchanged (Admin keeps full CRUD; Doctor/Patient stay
read-only — see `services/medicine_service.py`, unchanged).

### Files changed / added in Milestone 4
| File | Change |
|---|---|
| `services/email_service.py` | **New.** SMTP send (smtplib + EmailMessage), HTML + plain-text email, never raises. |
| `config/settings.py` | **New** `SMTPConfig` / `SMTP_CONFIG` (reads `SMTP_*` + `APP_LOGIN_URL` from `.env`). |
| `dashboard/admin.py` | Create Doctor form: relabelled email field, calls `send_doctor_credentials_email()` after account creation, shows two separate outcomes. Pharmacy Inventory tab: filters + sort + pagination. |
| `services/document_service.py` | OCR Tesseract path now configurable via `TESSERACT_PATH`, falls back to system `PATH`, then old Windows default. |
| `ai/prompts.py` | Patient/Doctor prompts: medication answers no longer gated on the hospital catalogue; added the `MEDICATION RESPONSE FORMAT` (Markdown table) instructions from Part 5 of the brief. |
| `utils/chat_extras.py` | `augmented_message()` tells the model uploaded text may be OCR'd and to identify+explain any medicine; new `apply_response_language()`; upload now also saves the file to disk and returns attachment metadata. |
| `database/models.py` | `ChatMessage` gained `attachment_name` / `attachment_path` / `attachment_type`. |
| `database/db.py` | New idempotent `_ensure_milestone4_columns()` auto-migration. |
| `database/migration_milestone4.sql` | **New.** Manual-run equivalent of the auto-migration above. |
| `services/chat_service.py` | `save_message()`/`get_history()` carry attachment fields through. |
| `utils/ui.py` | New `render_chat_attachment()`; `render_chat_history()` shows it per message. |
| `assets/css/style.css` | New `.chat-attachment-chip` style. |
| `dashboard/patient.py`, `dashboard/doctor.py`, `dashboard/admin.py` | Chat tabs pass `user_id` to the uploader, save/display attachments, apply response-language instruction. |
| `.env.example` | New `SMTP_*`, `APP_LOGIN_URL`, `TESSERACT_PATH` entries. |

### Known limitations
- Sending the temporary password in plain text inside the email (per the brief's example
  email) means anyone with access to the doctor's inbox can see it — the brief's own
  "Security Improvements (Recommended)" section flags this and suggests a one-time
  activation link instead; that's a good next iteration but out of scope for this pass
  since existing password-hashing (`authentication/security.py`, bcrypt, already in place
  and untouched) already covers MySQL-at-rest storage.
- `gTTS` (text-to-speech) and Groq Whisper (speech-to-text) both require outbound internet
  access at request time — unchanged from Milestone 3, not something Milestone 4 touched.
- The chatbot's general (non-hospital) medication knowledge is only as good as the
  underlying LLM's training data — it is explicitly instructed to say so when it isn't
  confident rather than invent details, per Part 17 of the brief (medical safety), but it
  is not a substitute for pharmacist/doctor verification.

