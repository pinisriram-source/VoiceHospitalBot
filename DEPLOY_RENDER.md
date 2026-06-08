# Deploy VoiceHospitalBot API on Render (Free Tier)

## 1. Push to GitHub

```bash
git init
git add backend.py database.py Dockerfile render.yaml pyproject.toml .dockerignore
git commit -m "Add Render free-tier deployment"
git remote add origin https://github.com/YOUR_USERNAME/VoiceHospitalBot.git
git push -u origin main
```

## 2. Create services on Render

1. Go to [render.com](https://render.com) and sign in with GitHub.
2. Click **New** → **Blueprint**.
3. Select your `VoiceHospitalBot` repo.
4. Render reads `render.yaml` and creates:
   - **voicehospitalbot-api** (web service, free)
   - **voicehospitalbot-db** (PostgreSQL, free)
5. Click **Apply** and wait for the first deploy to finish (5–10 minutes).

## 3. Verify the API

Your URL will look like:

`https://voicehospitalbot-api.onrender.com`

Test in a browser or terminal:

```bash
curl https://voicehospitalbot-api.onrender.com/health
```

Expected: `{"status":"ok"}`

API docs: `https://voicehospitalbot-api.onrender.com/docs`

## 4. Keep the free service awake (important for Vapi)

Free Render services **sleep after ~15 minutes** with no traffic. Vapi calls may fail or time out while waking up.

Use a free cron job to ping `/health` every **14 minutes**:

1. Go to [cron-job.org](https://cron-job.org) (free account).
2. Create a cron job:
   - **URL:** `https://voicehospitalbot-api.onrender.com/health`
   - **Schedule:** every 14 minutes (`*/14 * * * *`)
   - **Method:** GET
3. Save and enable the job.

This reduces sleep but is not 100% guaranteed. Upgrade to Starter ($7/mo) if you need always-on reliability.

## 5. Update Vapi

Replace your ngrok URL with the Render URL in each Vapi tool:

| Tool | Method | URL |
|------|--------|-----|
| get_available_doctors | POST | `https://voicehospitalbot-api.onrender.com/get_available_doctors/` |
| book_doctor_appointment | POST | `https://voicehospitalbot-api.onrender.com/book_doctor_appointment/` |
| schedule_appointment | POST | `https://voicehospitalbot-api.onrender.com/schedule_appointment/` |
| cancel_appointment | POST | `https://voicehospitalbot-api.onrender.com/cancel_appointment/` |

After first deploy, click **Insert Sample Slots** from your local Streamlit app (point base URL to Render) to seed doctor availability, or call `POST /seed_doctor_availability/` once.

## 6. Local Streamlit testing against Render

In `dummy_frontend.py`, set base URL to:

`https://voicehospitalbot-api.onrender.com`

## Notes

- **Free Postgres** on Render expires after 90 days (renew or export data before then).
- **Redeploys** reset nothing if `DATABASE_URL` points to Postgres (data persists).
- Keep **Streamlit local**; only the FastAPI backend needs Render for Vapi.
