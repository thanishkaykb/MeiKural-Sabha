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
| `SP_RESEND_API_KEY` | `re_...` |
| `SP_MAIL_FROM` | `MeiKural Sabha <no-reply@yourdomain.in>` (must be on the verified domain) |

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
