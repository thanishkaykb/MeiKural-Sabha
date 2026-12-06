# Setting up account emails

Everything below is optional. Without these settings the site keeps working exactly as before (mobile number + password);
email features say plainly that email is not set up. Nothing is faked.

Set all values in **Vercel → your project → Settings → Environment Variables** (Production), then **Redeploy**.
Never put these values in the code or the frontend.

## 1. Public address

| Variable | Value |
|---|---|
| `SP_PUBLIC_URL` | `https://shabapramaan-gules.vercel.app` (or your custom domain, no trailing slash) |

Links in emails are built from this, never from the request's Host header.
(If it is missing, Vercel's `VERCEL_PROJECT_PRODUCTION_URL` is used.)

## 2. Email (verification, password reset, security notices)

Pick one provider.

### Option A: Resend (simplest)
1. Create an account at https://resend.com, add and verify your sending domain (DNS records), or use their test domain for trials.
2. Create an API key (sending access).
3. Set:

| Variable | Example |
|---|---|
| `RESEND_API_KEY` (or `SP_RESEND_API_KEY`) | `re_...` |
| `SP_MAIL_FROM` (or `MAIL_FROM`) | `MeiKural Sabha <notices@yourdomain.in>` (must be on the verified domain) |

Every email goes out from that one `SP_MAIL_FROM` address. Without it, Resend's shared test sender
`onboarding@resend.dev` is used, and Resend then only delivers to the email you signed up to Resend with.
Environment variables only reach the site after a new deployment: Vercel → Deployments → ⋯ → Redeploy.
Then open Administration → System status and press "Send a test email"; it shows Resend's own reason if it refuses.
Using a Gmail account instead (no domain needed, about 500 emails a day): Option B with `smtp.gmail.com`, port `465`,
your Gmail address as user and a Google "App password" as password.

### Option B: any SMTP server (Gmail/Workspace app password, Zoho, Brevo, Amazon SES SMTP...)

| Variable | Example |
|---|---|
| `SP_SMTP_HOST` | `smtp-relay.brevo.com` |
| `SP_SMTP_PORT` | `587` (STARTTLS) or `465` (SSL) |
| `SP_SMTP_USER` | your SMTP login |
| `SP_SMTP_PASSWORD` | your SMTP password / app password |
| `SP_MAIL_FROM` | `MeiKural Sabha <no-reply@yourdomain.in>` |

Check: open `https://<site>/api/auth/config`; it should show `"email": true`.

What turns on once email works:
* New citizens who give an email get a confirmation link (valid 48 h) and must open it before using services. They can resend it (3 per hour).
* "Forgot password?" sends a single-use reset link valid for 30 minutes. The reply is the same whether or not the email has an account.
* A reset or password change signs out other devices and sends a notice.
* Changing email sends a link to the new address; the change happens only after it is opened, and the old address is told.
* Accounts created before this update (mobile only) keep working; they can add an email in Account settings.

## SMS notices (Fast2SMS)

"Notify villagers" can also send an SMS to every registered mobile number of the village panchayat
(the administrator can also pick a whole block or district).

1. Sign up at https://www.fast2sms.com and recharge (minimum ₹100).
2. Open **Dev API** → copy your API key. Turn on Quick SMS API access if asked.
3. In Vercel → Project → Settings → Environment Variables add `FAST2SMS_API_KEY` = your key.
4. Redeploy. Admin → System status shows "SMS: ready".

Without DLT the site uses Fast2SMS "Quick SMS": the sender shows as a random number, Fast2SMS may
review messages, and each SMS costs more. For a branded sender (for example "MKSABH") register on a DLT
portal, get a sender ID and an approved template, then also add `FAST2SMS_SENDER_ID` and
`FAST2SMS_TEMPLATE_ID`.
