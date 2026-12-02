# MeiKural Sabha – Citizen-Verified Gram Sabha & Panchayat Portal

Web portal and installable phone app (PWA) for **PAI Theme 8 – Panchayat with Good Governance**, Tamil Nadu.
Team: Thanishka Yogesh, Nithish Kumar S, Kartikeyan.

| Part | What it is |
|---|---|
| Backend | Python FastAPI – `backend/main.py` (entry point `app.py` / `backend.main:app`) |
| Database | PostgreSQL when `DATABASE_URL` or `POSTGRES_URL` is set (Neon on Vercel), otherwise SQLite in `data/` |
| PAI data | Official Panchayat Advancement Index scores for all **12,525 Tamil Nadu village panchayats** (37 districts, 388 blocks), PAI 2.0 (2023-24) and PAI 1.0 (2022-23) – `backend/data/pai_33.json.gz` |
| Headcount | YOLO11s person detector (ONNX, CPU) – `backend/models/person_detector.onnx` |
| Frontend | One page `public/index.html`, built from `frontend_src/` by `python build_frontend.py` |
| Languages | Full: English, தமிழ், हिन्दी, اردو (right-to-left). Core screens: తెలుగు, ಕನ್ನಡ, മലയാളം, বাংলা, मराठी |

## Two sign-ins

* **Citizen** – create an account with mobile number and choose your own village panchayat. Check in at meetings, see resolutions, budget and works, raise and track grievances, register your family for health camps, women's section.
* **Panchayat officials** – accounts are created only by the administrator, tied to one panchayat. Officials schedule meetings, run the meeting desk (room code, assisted check-in, photo headcount, minutes), record resolutions and budget, handle grievances, create health camps and make verification calls. An official cannot sign in through the citizen tab and vice versa.

Attendance check-in (no account needed): room code → name as per Aadhaar → last 4 digits of Aadhaar → phone number and whose phone it is. Only the last 4 digits are stored. Officials call a sample the next day and mark each person attended / not attended.

---

## 1. Run on your laptop

Needs Python 3.10+. **Windows:** double-click `run.bat`. **Mac/Linux:** `sh run.sh`. Then open http://localhost:8000.

First start creates the **administrator** (mobile `9000000001`). Set your own password first:

```
set SP_ADMIN_PASSWORD=YourStrongPassword1      (Windows)
export SP_ADMIN_PASSWORD=YourStrongPassword1   (Mac/Linux)
```

If you don't set it, a password is generated, printed in the terminal and saved in `data/FIRST_ADMIN_LOGIN.txt`; you must change it at first sign-in.

Create an official: sign in as admin (Panchayat officials tab) → **Administration** → Add official (name, mobile, designation, panchayat, temporary password). The official changes the password at first sign-in.

## 2. Deploy on Vercel (free)

1. Upload **all files of this folder** to the root of the GitHub repo (replace the old ones). Keep `backend/models/person_detector.onnx` (19 MB) and `backend/data/pai_33.json.gz`.
2. Vercel → project → **Storage → Create Database → Neon (Postgres)** → connect to the project. This adds `DATABASE_URL`.
3. Vercel → **Settings → Environment Variables**:
   * `SP_ADMIN_PASSWORD` – administrator password (required on Vercel, there is no terminal to read a generated one)
   * `SP_SECRET` – any long random text (keeps room codes and check-in tokens valid across instances)
   * optional `SP_ADMIN_MOBILE`
4. **Deployments → Redeploy** the latest commit (not an old one). Framework preset: FastAPI or Other; leave build/output settings empty.
5. Open `https://<your-project>.vercel.app/api/health` – it should show `"db":"postgres"` and `"headcount_model"`.

An existing database upgrades itself on first start: earlier sample meetings/records are removed, accounts are kept, PAI data is loaded (first start takes ~20 seconds).

Photos are resized in the browser before upload because Vercel accepts at most 4.5 MB per request.

## 2a. Accounts and email (optional)

Citizens can sign in with mobile number **or** email, confirm their email, reset a forgotten password by email, change password/email, see and sign out other devices, change their village panchayat (history kept), and delete their account. Email features need an email provider; until it is set, the site works as before and says the feature is not set up. Exact steps: [docs/SETUP_ACCOUNTS.md](docs/SETUP_ACCOUNTS.md).

## Health ReportMate (citizen health module)

Citizens open **Health ReportMate – Your Health, Your Understanding** from the menu, the home tiles or the Health camps page. It is at `/health` and uses the same sign-in.

* What it does: upload lab or scan reports (PDF, photo or text) and get them explained in simple words in 12 languages. It also covers family profiles, trends, an assistant, a doctor visit summary, appointments, medicine and repeat-test reminders, and consent-based sharing with a doctor or health camp.
* Privacy: records are encrypted and visible only to the citizen. Officials and administrators cannot open them.
* Set `HEALTH_ENCRYPTION_KEY` in production (Vercel/Render). Generate it with:
  ```
  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
  ```
  Keep it safe: records cannot be read without it.
* Optional keys enable online features, which citizens must consent to:
  * `GEMINI_API_KEY` (photo reading, AI answers)
  * `SARVAM_API_KEY` (voice/translation)
  * `TWILIO_*` (WhatsApp/SMS reminders)
  * `CRON_SECRET` (reminder cron on Vercel)

  Without them everything still works offline.

See **INTEGRATION_REPORT.md** for the database design, API, environment variables, deployment notes and limitations.

## 3. Install on phones

Open the https link on the phone → **Download App** (or scan the QR on the Mobile app page) → Install / Add to Home screen.

## 4. Data sources and refresh

* PAI scores: pai.gov.in (Ministry of Panchayati Raj), public GP-wise report. To refresh:
  ```
  python tools/fetch_pai.py 33   # 33 = Tamil Nadu; downloads block by block into data/pai/cache_33
  python tools/bundle_pai.py 33  # writes backend/data/pai_33.json.gz
  ```
  Restart the server; changed files are reloaded automatically.
* Village details (head / Special Officer, secretary, contacts, population, wards, LGD code) are not published in one public dataset, so the panchayat's own official fills them in under Panchayat & PAI. Until then the page says "Not yet provided by the Panchayat" – nothing is invented.
* Quorum follows the Tamil Nadu Panchayats (Grama Sabha quorum) rules by population; one-third must be women. 7 clear days' notice is checked.
* Women's section links only to official scheme sites (KMUT, Pudhumai Penn, PMMVY, Lakhpati Didi, Mission Shakti) and helplines 181 / 112.

## 5. Security

Passwords hashed with scrypt; sessions in HttpOnly SameSite=Strict cookies (only a hash stored); CSRF header check; lockout after 5 wrong passwords; rate limits; room codes rotate every 15 minutes; Aadhaar stored as last 4 digits only; faces blurred in stored photos; resolutions kept in a SHA-256 hash chain so any later edit is detected and shown with its reason; uploaded files checked by content (PDF, Word, JPEG, PNG; max 4 MB).

## 6. Tests

```
pip install pytest httpx
python -m pytest -q tests
```

## Notes

* Verification calls are placed by the official from their own phone (tap-to-call list). Automatic calling would need a paid telephony provider.
* The person detector is Ultralytics YOLO11s (AGPL-3.0). `tools/build_model.py` rebuilds it.
* Independent citizen platform – not affiliated with the Government of India or the Government of Tamil Nadu.
