# SuryaSentinel

AI-driven early-warning system that fuses Soft X-ray (SoLEXS) and Hard X-ray
(HEL1OS) flux data from Aditya-L1 to forecast solar flare onset, intensity
class (A–X), and peak time hours in advance. This repo contains the
portfolio landing page and a minimal backend so early-access sign-ups are
stored in a real database.

## Structure

```
suryasentinel/
├── index.html          # Static landing page (no build step, just open it)
├── .gitignore
└── backend/
    ├── main.py          # FastAPI + SQLite waitlist API, email notifications
    ├── requirements.txt
    ├── Dockerfile
    └── .env.example     # copy to .env and fill in your own values
```

## Run the site

Open `index.html` directly in a browser, or serve it:

```bash
python -m http.server 5500
```

Then visit `http://localhost:5500`.

The form saves every entry to the browser's `localStorage` immediately —
it works even with no backend running. If this backend happens to be
running locally, submissions also sync to `backend/suryasentinel.db`
automatically, and you can view all entries at
`http://localhost:8000/api/waitlist`.

## Run the backend (stores entries + emails you on every submission)

```bash
cd backend
cp .env.example .env      # then edit .env with your own values — this file is git-ignored
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Fill in `.env` (never committed, never shipped to the browser):

- `EMAIL_TO` — where you want notification emails to land
- `SMTP_USER` / `SMTP_PASS` — a sending account (for Gmail, use an
  [app password](https://myaccount.google.com/apppasswords), not your real password)
- `ADMIN_KEY` — a long random string required to view `/api/waitlist`
- `ALLOWED_ORIGINS` — the exact origin(s) your site is served from

None of these values live in any file that gets committed to git —
only `.env.example` (placeholders) is tracked.

### Run with Docker instead

```bash
cd backend
docker build -t suryasentinel-api .
docker run -p 8000:8000 --env-file .env suryasentinel-api
```

## Security notes

- All personal contact/account details are kept out of the frontend
  entirely — nothing recoverable via "View Source" or DevTools.
- CORS is restricted to the exact origins you configure, not `*`.
- The admin listing endpoint requires an `X-Admin-Key` header matching
  your `.env` value.
- Submissions are rate-limited (5/hour/IP) and pass through a honeypot
  field to filter basic bots.
- Inputs are validated server-side (Pydantic) with parameterized SQL —
  no string-built queries, no injection surface.

## Notes

- The hero visual, flux ticker, and dashboard preview are simulated with
  canvas animation for the portfolio piece — swap in the real Aditya-L1
  telemetry feed and trained model once available.
- CORS is open (`*`) for local development; lock this down before any
  public deployment.

## Roadmap (from the project brief)

- Ingest SoLEXS/HEL1OS flux from ISSDC, benchmark against GOES XRS
- Feature pipeline: flux ratios, rate-of-change, smoothing (NumPy/SciPy/SunPy)
- Hybrid CNN-LSTM + Transformer model in PyTorch, tuned with Optuna
- FastAPI inference service, Dockerized
- Real-time confidence-scored alert dashboard (React/Streamlit + Plotly)
