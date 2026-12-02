# Health ReportMate integration report

> **Update (Dec 2026):** Health ReportMate now lives inside the portal, as the **My Medical Reports** tab of the
> **Health camps** page (`#hrm`; code in `frontend_src/health_inapp.js`). It keeps the core functions: upload a report
> (PDF, photo or pasted text), plain-language explanation with normal-range bars, family members, trends, and the
> report assistant. The separate `/health` page was removed and now redirects to `/#hrm`; `/health-share` stays.
> If neither `HEALTH_ENCRYPTION_KEY` nor `SP_SECRET` is set, a key is generated once and kept in the database
> (settings `hrm_db_key`), so the module works right after deploy. Setting `HEALTH_ENCRYPTION_KEY` later is still
> recommended; records written with the stored key stay readable.

**Health ReportMate – Your Health, Your Understanding** is the ReportMate medical-report application, rebuilt as a module of MeiKural Sabha. It runs on MeiKural Sabha's FastAPI backend and database, and citizens use their existing MeiKural Sabha sign-in.

## 1. What was integrated

The source was the ReportMate Flask app from `ReportMate.zip`. Its `.env`, `secret.key`, `fernet.key` and `reportmate.db` were deleted on extraction. No key or credential from that file was copied into this repository.

| ReportMate feature | Where it is now |
|---|---|
| Medical NLP engine: lexicons, lab range rules, negation detection, severity levels, radiology impressions, glossary, PII redaction | `backend/health_reportmate/nlp/`. Copied unchanged and still used for every analysis. It was not replaced by a generic chatbot. |
| Upload: PDF, JPG/PNG/WebP, camera photo, pasted text, title, date, family member | `POST /api/hrm/reports`, plus the **Upload Medical Report** page (with a progress bar and in-browser photo shrinking) |
| PDF text extraction, then OCR, then AI vision | `pypdf` first, then `pytesseract` if Tesseract is installed. The Gemini/OpenAI vision model is used only after the citizen consents. |
| 12 languages (English plus 11 Indian), offline packs | `backend/health_reportmate/i18n/` (packs served by `GET /api/hrm/pack/{lang}`). New UI labels are in `frontend_src/health/extra_i18n.js`. |
| Trends by date range and by family member | `GET /api/hrm/trends`, and **Health Trends**. Built only from the citizen's own saved values; there is no demo data. |
| Report-aware assistant with disclaimer | `POST /api/hrm/chat` (`services/chatbot.py`). Rule-based by default. The LLM is used only with consent, and names are redacted first. |
| Family profiles | `hr_members`, and **Family Health Profiles** |
| Doctor visit summary (print / save as PDF) | `GET /api/hrm/summary`, and **Doctor Visit Summary** with print CSS |
| Appointments, medicine reminders, repeat-test reminders, .ics calendar export, WhatsApp/SMS with retry | `services/reminders.py`, `services/notify.py`, and the **Appointments**, **Medicine Reminders** and **Repeat Test Reminders** pages |
| Find a doctor near me (OpenStreetMap) | **Appointments → Find a doctor near me**. Disabled in offline mode. Only the location is sent; nothing from reports. |
| Voice (listen and speak) | Browser speech by default. gTTS/Sarvam online voice only with consent. |
| Encrypted storage | Fernet/AES for every medical field (see §3) |
| PWA | `/health` is in the service-worker shell. Reminder notifications open the right page. There is a manifest shortcut. |

**New for MeiKural Sabha**

- Health Dashboard.
- Health PIN.
- Consent-based sharing with a doctor or a Panchayat health camp (link + PIN, expiry, withdraw, view log).
- Export, and delete-all.
- An activity log.

**Removed from ReportMate on purpose**

- Its own login and registration. MeiKural Sabha's login is used instead.
- The in-app screens for typing Gemini and Twilio keys. Keys now come only from environment variables set by the administrator.
- The "load demo family" button. It would show fake data.
- The "open on phone" QR code. The PWA and MeiKural Sabha's own app page cover this.

## 2. Authentication

- There is no second login. `/health` is a page on the same origin. It uses the existing `sp_session` cookie (HttpOnly, SameSite=Strict) and the existing `X-SP-Request: 1` CSRF header.
- Every `/api/hrm/*` endpoint resolves the user through MeiKural Sabha's `current_user` and then requires `role == "citizen"`. Officials and administrators get **403** on every medical endpoint. Their dashboards never query `hr_*` tables.
- Every query is scoped to `user_id = <signed-in citizen>`, and every id in a request is checked against it (IDOR protection). Another citizen's record id returns **404**, so ids cannot be probed.
- **Optional Health PIN.** The PIN is stored as a scrypt hash. Unlocking sets an HMAC-signed cookie `sp_hrm_unlock` (path `/api/hrm`, 12 hours) that is bound to the current session. Without it the API answers **423**. This protects records even if someone else gets into the MeiKural Sabha account, for example after an administrator resets the password. Five wrong PINs in 15 minutes block further tries.
- The existing auth code was not changed. Another branch is working on login, so this was kept minimal.

## 3. How medical data is protected

- **Encryption at rest.** These fields are Fernet-encrypted before they are written: report title, text, analysis, original file, phone numbers, appointment details, reminder text and share scope. Plain columns hold only what is needed to list and sort: dates, level, kind, MIME type, size, and the family profile's display name, relation, age and gender. These profile fields contain no medical content and are never visible outside the citizen's own account.
- **Key source**, in this order:
  1. `HEALTH_ENCRYPTION_KEY`
  2. a key derived (HKDF) from `SP_SECRET`
  3. a generated key file in the data folder, for local SQLite only

  Old keys go in `HEALTH_ENCRYPTION_OLD_KEYS` for rotation (MultiFernet).
- **Wrong-key protection.** An encrypted check value is stored on first start. If the key later changes, the module refuses to start (with a clear message on `/api/health` and on the page) instead of writing records it could not read back.
- **Uploads.** The type is checked by content (magic bytes), not by extension. The size limit is `HRM_MAX_UPLOAD_MB` (default 10). Text is capped at 60,000 characters. Large photos are shrunk in the browser and re-encoded on the server. Nothing is written to temporary files. The original file is stored encrypted in the database.
- **Consent before external processing.** AI vision, LLM chat, online translation and online voice run only when the citizen has switched on *Allow external AI and translation services* and offline mode is off. Names, phones, Aadhaar numbers, IDs and addresses are redacted before any text leaves the server.
- **Audit log.** `hr_audit` records actions such as `report_added`, `share_opened` and `data_exported`, with a relation or count only. It never holds medical content. The citizen sees it under Privacy. Admins cannot read it through any endpoint.
- **Citizen controls.**
  - Download all data as JSON, including the original files.
  - Delete all health data (type `DELETE` to confirm). This is one transaction with `ON DELETE CASCADE`. There is no silent deletion.
  - Remove a family member, report, reminder or share link.
  - Deleting the MeiKural Sabha account also deletes all of the citizen's health records.
- **Rate limits** apply to uploads, chat (40 per 10 minutes), sharing, send-now, export, unlock and public share opening.
- **Not in public data.** Medical tables are not used by any public dashboard, PAI statistic, Gram Sabha report or admin page.
- **No caching of records.** The service worker never caches `/api/*`. All API responses are sent with `Cache-Control: no-store`.

## 4. Health camps

- Citizens see upcoming Panchayat health camps on the Health Dashboard. **Register** opens the existing MeiKural Sabha camp registration. Registration stays separate and does not need any medical report.
- On the MeiKural Sabha Health camps page, citizens see a Health ReportMate card.
- Under **Health Privacy Settings → Share reports**, a citizen can choose:
  - reports, and/or the doctor visit summary
  - an optional camp in their panchayat
  - a recipient name
  - an expiry from 2 hours to 7 days

  They must tick an explicit consent box. They get a link (`/health-share#token`), a QR code and a 6-digit PIN.
- The token and the PIN are stored only as hashes. Every open and every failed PIN is logged and shown to the citizen. Five wrong PINs revoke the link. The citizen can withdraw a link at any time.
- Officials get no other route to medical data.

## 5. Database design

The tables are created by `backend/health_reportmate/store.py`. They work on SQLite and PostgreSQL through MeiKural Sabha's `db.Conn`.

The module has its own migration version (`settings.hrm_schema_version`). It never bumps MeiKural Sabha's `SCHEMA_VERSION`, because that would reset existing data. On Postgres, migrations run in a transaction under an advisory lock, so parallel serverless starts are safe.

| Table | Purpose | Key columns |
|---|---|---|
| `hr_profiles` | Per-citizen settings | `user_id` PK → `users`, language, offline_mode, ai_consent_at, privacy_ack_at, pin_hash, enc_phone |
| `hr_members` | Family profiles (one `is_self` row per citizen) | `user_id` → `users`, name, relation, age, gender, is_self, enc_phone |
| `hr_reports` | Reports | `user_id`, `member_id` → `hr_members`, report_date, kind, level, enc_title, enc_text, enc_result, enc_file, file_mime, file_size, source |
| `hr_appointments` | Doctor visits | `user_id`, `member_id`, starts_at, status, enc_data |
| `hr_reminders` | Appointment / medicine / test / custom reminders | `user_id`, `member_id`, appointment_id, kind, channel, due_at, repeat, status, attempts, last_error, enc_data |
| `hr_audit` | Activity log without medical content | `user_id`, action, detail, ip, at |
| `hr_shares` | Consent share links | `user_id`, `member_id`, camp_id → `camps`, token_hash (unique), pin_hash, enc_scope, expires_at, revoked_at, failed, views |
| `hr_share_views` | Every share open or failed attempt | `share_id` → `hr_shares`, at, ok, ip |

- All foreign keys use `ON DELETE CASCADE`.
- Indexes:
  - `(user_id, member_id, report_date)`
  - `(user_id, status, due_at)`
  - `(status, due_at)` for the scheduler
  - `token_hash`
  - and others
- Multi-row writes use `store.tx()` (BEGIN/COMMIT/ROLLBACK).

## 6. API endpoints (all under `/api/hrm`, citizen session required unless marked public)

Non-GET requests need the header `X-SP-Request: 1`.

| Method & path | Purpose |
|---|---|
| `GET /status` *(public)* | Module status, languages, configured engines (no secrets) |
| `GET /pack/{lang}` *(public)* | Built-in UI translations (no medical data) |
| `GET /me`, `PUT /me` | Profile, language, offline mode, external-processing consent, privacy acknowledgement |
| `POST /pin`, `/pin/remove`, `/unlock`, `/lock` | Health PIN |
| `GET /dashboard?member_id=` | Counts, items needing attention, latest reports, upcoming appointments, reminder counts |
| `GET/POST /members`, `PUT/DELETE /members/{id}` | Family profiles |
| `GET /samples` | Sample report texts (clearly labelled) for trying the analyser |
| `POST /reports` (multipart: member_id, title, report_date, text, file) | Upload and analyse |
| `GET /reports?member_id=`, `GET /reports/{id}` | History, and a report with its explanation (in the chosen language) |
| `GET /reports/{id}/original` | Original text and the redacted version that external services would see |
| `GET /reports/{id}/file` | Download the original uploaded file |
| `DELETE /reports/{id}` | Delete a report |
| `GET /trends?member_id=&date_from=&date_to=` | Lab value series per test |
| `GET /summary?member_id=` | Doctor visit summary |
| `GET /care/settings`, `PUT /care/phone`, `POST /care/test` | Messaging status, phone numbers (encrypted), test message |
| `GET/POST /appointments`, `PATCH/DELETE /appointments/{id}`, `GET /appointments/{id}/ics` | Appointments, with automatic reminders and calendar file |
| `GET /reminders?member_id=&kind=`, `POST /reminders`, `POST /reminders/{id}/send`, `DELETE /reminders/{id}`, `GET /reminders/due` | Reminders: send now / retry, and due on-screen reminders |
| `POST /chat` | Report-aware assistant (scoped to the citizen's own data, with disclaimer) |
| `POST /translate`, `GET /tts` | Online translation / voice (consent required) |
| `GET /privacy/audit`, `GET /privacy/export`, `POST /privacy/delete` | Activity log, export, delete all (`{"confirm":"DELETE"}`) |
| `GET/POST /shares`, `DELETE /shares/{id}`, `GET /shares/{id}/views` | Consent share links |
| `POST /shared/{token}` *(public, PIN in body)* | Read-only shared view for the chosen doctor or camp |
| `GET /cron/reminders` *(Bearer `CRON_SECRET`)* | Sends due WhatsApp/SMS reminders on serverless hosts |

**Pages**

- `/health` is the module.
- `/health-share` is the public shared view. It is sent with `no-store` and `no-referrer`, and the token stays in the URL fragment.

`/api/health` now also reports `health_reportmate: "ready"` or the problem.

## 7. Environment variables

| Variable | Required | Purpose |
|---|---|---|
| `HEALTH_ENCRYPTION_KEY` | **Recommended in production** (required on Vercel/Postgres if `SP_SECRET` is not set) | Fernet key for medical data. Create one with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Keep it safe: without it, records cannot be read. |
| `HEALTH_ENCRYPTION_OLD_KEYS` | optional | Comma-separated previous keys, used while rotating |
| `SP_SECRET` | already used by MeiKural Sabha | Also used for the Health PIN unlock cookie, and to derive the encryption key if `HEALTH_ENCRYPTION_KEY` is not set |
| `CRON_SECRET` | needed for WhatsApp/SMS reminders on Vercel | Bearer token for `/api/hrm/cron/reminders` |
| `HRM_SCHEDULER` | optional | `1`/`0` forces the background reminder thread on or off (default: on, except on Vercel and under tests) |
| `HRM_MAX_UPLOAD_MB` | optional | Upload limit, default 10 |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | optional | Photo reading and AI chat answers (Google Gemini) |
| `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL`, `OPENAI_VISION_MODEL` | optional | Alternative OpenAI-compatible provider |
| `SARVAM_API_KEY` | optional | Indian-language voice and translation (Sarvam) |
| `MYMEMORY_EMAIL` | optional | Higher free quota for MyMemory translation |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM`, `TWILIO_SANDBOX_CODE`, `TWILIO_SMS_FROM` | optional | WhatsApp/SMS reminders through the portal's Twilio account |
| `SUPERPLANE_WEBHOOK_URL`, `SUPERPLANE_WEBHOOK_SECRET`, `SUPERPLANE_INCLUDE_DETAILS` | optional | ReportMate's event webhook, kept as-is (sends no medical content unless details are explicitly enabled) |

When none of the optional keys are set, the module still works fully offline:

- Analysis uses the built-in NLP.
- Translation uses the built-in packs.
- Voice uses the browser.
- Chat answers are rule-based.
- Reminders appear on screen and through calendar files.

## 8. Install and run locally

```
pip install -r requirements.txt          # or run.bat / sh run.sh
python build_frontend.py                 # only after editing frontend_src/
cd backend && uvicorn main:app --reload  # http://localhost:8000
```

- Sign in as a citizen, then open **Health ReportMate** from the menu, the home page tiles or the Health camps page. You can also go to `/health` directly.
- Optional: install Tesseract OCR (with the `tam`, `hin` and other language packs) to read scanned PDFs without any online service.

## 9. Deployment

- **run.bat / run.sh:** no change. Dependencies come from `requirements.txt`. The reminder scheduler thread starts automatically.
- **Render:** `render.yaml` gains `HEALTH_ENCRYPTION_KEY`. The scheduler thread runs in the web process.
- **Vercel:**
  - Set `HEALTH_ENCRYPTION_KEY` (or keep `SP_SECRET` stable).
  - The CSP in `vercel.json` now allows `media-src blob:` (voice) and `connect-src https://overpass-api.de` (doctor search).
  - Serverless functions have no background thread, so on-screen reminders are checked by the open page every 30 seconds. For WhatsApp/SMS, call `GET /api/hrm/cron/reminders` with `Authorization: Bearer $CRON_SECRET` every 5 to 15 minutes from an external scheduler (for example cron-job.org or GitHub Actions). Vercel Hobby crons run only once a day.
- **PostgreSQL / Neon:** tables are created automatically on first start. The full test suite passes on both SQLite and PostgreSQL 16.
- **PWA:** the service worker cache was bumped to `v3`. `/health` is cached as page shell only, and medical data is never cached.

## 10. Test results

- `python -m pytest -q` on **SQLite**: 42 passed, 1 skipped. The skip is a pre-existing headcount test that needs a sample photo not present here.
- The same run on **PostgreSQL 16**: 42 passed, 1 skipped.
- The 14 new tests are in `tests/test_health_reportmate.py`.
- A headless Chromium walkthrough (Playwright) covered:
  - Opening `/health` with a MeiKural Sabha citizen session.
  - The privacy introduction.
  - Uploading 3 reports.
  - The report explanation, family member creation, trends, assistant answers and doctor summary.
  - Booking an appointment and downloading the `.ics` file.
  - Medicine and repeat-test reminders.
  - Creating a share link with QR and PIN, and opening it in a separate logged-out browser.
  - Setting a Health PIN, locking and unlocking.
  - Switching to Tamil.
  - The mobile layout (no horizontal overflow).
  - Export and delete-all.

  No JavaScript errors.

| Required scenario | Covered by |
|---|---|
| 1–2 Existing citizen login, no second login | `test_existing_citizen_login_opens_health_reportmate`, browser walkthrough |
| 3 PDF upload | `test_pdf_upload_is_read_and_original_file_kept_encrypted` |
| 4 Image upload | `test_image_upload_needs_consent_before_any_external_ai` |
| 5–6 Text analysis, explanations | `test_text_report_analysis_and_encryption_at_rest`, `test_radiology_report_negation_and_critical` |
| 7 Tamil and other languages | `test_language_switch_keeps_data_and_uses_builtin_offline_packs`, browser walkthrough |
| 8–12 Family, history, trends, chatbot, summary | `test_family_profiles_history_trends_and_assistant` |
| 13–14 Appointments, reminders | `test_appointments_reminders_and_calendar_export` |
| 15 Encryption | `test_text_report_analysis_and_encryption_at_rest`, `test_pdf_upload_…` (raw database rows checked) |
| 16–18 Other citizen / official / admin blocked | `test_no_access_for_other_citizens_officials_or_admin` |
| 19 Health camp integration | `test_health_camp_consent_share` |
| 20 Existing MeiKural Sabha functionality | `tests/test_api.py` (unchanged, passing), `test_existing_pages_and_health_pages_are_served` |
| Security extras | `test_csrf_header_and_cron_protection`, `test_health_pin_export_and_delete`, `test_deleting_the_sabha_account_also_deletes_health_records` |

## 11. Known limitations and remaining tasks

- **Vercel 4.5 MB request limit.** Photos are shrunk in the browser. Very large PDFs (> 4.5 MB) can only be uploaded on run.bat/run.sh or Render.
- **Scanned PDFs and photos.** These need Tesseract on the server, or an AI key plus the citizen's consent. Without either, the citizen is asked to paste the text. Nothing is guessed.
- **Translations.** ReportMate's built-in packs and the new navigation labels were machine-assisted and should be reviewed by native speakers. Medical values and names are never translated.
- **WhatsApp.** The Twilio WhatsApp sandbox needs each recipient to send "join …" once and again every 3 days. Production WhatsApp needs an approved Twilio sender and message templates.
- **SMS to Indian numbers** needs DLT registration for reliable delivery.
- **Forgotten Health PIN cannot be recovered.** This is deliberate. The citizen can delete their health data and start again.
- **Administrator password reset.** Without a Health PIN, an administrator who resets a citizen's password could sign in as them. Recommending the PIN to citizens, or adding a re-verification step to admin password resets, is a possible follow-up. It touches auth, which is being changed on another branch.
- **Reminder timezone.** Reminder times are in India Standard Time.
- **Pages.** The module is a separate page (`/health`) rather than a section inside `index.html`. This keeps the existing portal script unchanged and keeps medical code out of official and admin pages.
