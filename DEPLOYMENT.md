# Vercel deployment and paid services

Vercel detects the Django project from `manage.py` and `requirements.txt`. The Vercel build script runs database migrations from `scripts/vercel_migrate.py`.

## Environment variables

Keep all secrets in Vercel Project Settings → Environment Variables. Do not commit `.env` or paste credentials into chat.

Required base settings:

- `SECRET_KEY`, `DEBUG=False`, `DATABASE_URL`, `DATABASE_URL_UNPOOLED`, and `CLOUDINARY_URL`.
- `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` for the Vercel domain and any custom domain.
- Email SMTP variables to deliver account and assignment notices.
- `SITE_URL=https://heartconnect-global.bg5.net` so canonical links and the sitemap use your public domain.
- `GOOGLE_SITE_VERIFICATION` is optional until you verify the site with Google Search Console. Set it to the verification token from Google's HTML tag (the `content` value only).

## Google Search visibility

The public homepage includes a page title, description, canonical URL, social sharing metadata, and optional Search Console verification tag. The app also serves `/robots.txt` and `/sitemap.xml`; the sitemap lists public landing and signup pages, while robots.txt excludes account and payment paths.

1. In [Google Search Console](https://search.google.com/search-console), add a **URL prefix** property for `https://heartconnect-global.bg5.net/`.
2. Choose **HTML file** verification and download the file Google provides. This project serves the supplied file at `/googlef66272eb13f33e10.html` with the matching verification content.
3. Redeploy the latest production deployment so that file is served from the public site. Then return to Search Console and click **Verify**. The `GOOGLE_SITE_VERIFICATION` environment variable is for the alternative HTML-tag method; it is not needed for this file method.
4. In Search Console, open **Sitemaps**, submit `sitemap.xml`, and check the status later. You can also use **URL inspection** for the homepage and request indexing.

You can confirm the public endpoints directly at `https://heartconnect-global.bg5.net/robots.txt` and `https://heartconnect-global.bg5.net/sitemap.xml`. Google decides whether and when to index pages; submitting a sitemap does not guarantee inclusion or a particular ranking.

Earner M-Pesa joining fee through PayHero:

- `PAYHERO_USERNAME`, `PAYHERO_PASSWORD`, and `PAYHERO_CHANNEL_ID` from PayHero API credentials and the registered payment channel.
- Set `PROVIDER_JOINING_FEE_KES` to the KES amount you choose for the $3.99 fee; update this value when your conversion rate changes.
- Configure `https://heartconnect-global.bg5.net/payments/payhero/callback/` in PayHero if required. The app also sends the callback URL with each STK request.
- Set `PAYOUT_USD_KES_RATE` to the USD-to-KES rate the team will use for M-Pesa and Airtel payouts. The app freezes the rate and rounded KES amount into each payout record when a booking is assigned. PayPal payouts remain in USD.

Foreign customer checkout:

- `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET`. Configure a Stripe webhook at `/payments/stripe/webhook/` for `checkout.session.completed` and `checkout.session.async_payment_succeeded`.
- `PAYPAL_CLIENT_ID`, `PAYPAL_CLIENT_SECRET`, and `PAYPAL_ENV`. Use `sandbox` while testing and `live` for the production API.
- The app marks Stripe payments paid only after a signature-verified webhook. PayPal payments are captured and verified server-side after the payer returns.

## Service operations

- Customers pay the $8.50 joining fee, then pay separately for each booking.
- Earner rates are $3–$5 per chat hour and $15–$25 per two-hour Kiswahili lesson. The current setup pays the same amount to the earner as the customer’s service price.
- A paid booking appears in Django Admin. Changing it to **Assigned** creates a payout record using the earner’s chosen method and destination. Admin staff must send the payout and mark the record **Paid** with its transfer reference; M-Pesa, Airtel Money, and PayPal payouts are not sent automatically by this app yet.
- For a lesson, staff add the Google Meet (or other voice/video) URL in the booking before assigning it. The app stores and shares the link; it does not create meetings through the Google API.
- Bookings and chat schedules use East Africa Time.

## Admin operations and tasks

- Open `/admin/` and sign in with a Django staff or superuser account. The admin manages earners, customers, payments, bookings, payouts, chat reports, and internal operations tasks.
- Open **Operations tasks** to create tasks, set priority/status/due date, assign a staff member, and optionally link an earner or booking. Newly created tasks record who added them and when they were completed.
- The first migration that adds operations tasks also creates starter tasks for application review, payment reconciliation, booking assignments, payouts, safety reports, and signup/payment checks.
- To create the first production admin, temporarily add `BOOTSTRAP_ADMIN_USERNAME`, `BOOTSTRAP_ADMIN_EMAIL`, and `BOOTSTRAP_ADMIN_PASSWORD` as Production environment variables in Vercel, then redeploy. The build creates the superuser after migrations and does not print the password. Once the deployment succeeds, remove those three variables; the account remains in the database. Use a unique username and a strong password, and do not send the password in chat.

## Persistent files and data

Uploaded profile photos use the private Cloudinary storage backend. Set `CLOUDINARY_URL` before accepting registrations. Vercel filesystems are ephemeral; use Neon PostgreSQL for application data and do not use SQLite in production.
