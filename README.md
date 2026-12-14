# CivicBridge — Societal Challenges Crowdsourcing & Collaboration Platform

A full-stack academic project with three separately deployable services:
1. **Frontend** — responsive HTML/CSS/JavaScript public website.
2. **Backend** — Python FastAPI REST API, JWT authentication, MongoDB Atlas.
3. **Admin** — separate HTML/CSS/JavaScript administration website.

## Features

- Registration and login with bcrypt password hashing and JWT sessions.
- Submit, search and filter societal challenges.
- Categories, urgency and lifecycle status.
- Support/un-support votes (one vote per user per challenge).
- Discussion comments and proposed solutions.
- AI problem analysis using Gemini when configured, otherwise a rule-based fallback.
- Live platform analytics.
- Admin-only users/challenges management, status changes and report deletion.
- Shared backend/database for public and admin services.

## 1. Requirements

- Python 3.10+
- MongoDB Atlas account
- GitHub account
- Render account
- Optional Gemini API key

## 2. Configure MongoDB Atlas

1. Create a free MongoDB Atlas cluster.
2. Create a database user and password.
3. In Network Access, allow the Render service to connect. For a quick academic demo, `0.0.0.0/0` allows connections from any IP; use a strong database password and restrict access again when possible.
4. Copy the Python driver connection string. Replace `<password>` with your database user's password.
5. Database name: `civicbridge`.

## 3. Run backend locally

Open a terminal in this folder:

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
pip install -r requirements.txt
```

Set environment variables before starting. Windows PowerShell example:

```powershell
$env:MONGO_URI="mongodb+srv://USER:PASSWORD@YOURCLUSTER.mongodb.net/?retryWrites=true&w=majority"
$env:JWT_SECRET="use-a-long-random-secret-value"
$env:DB_NAME="civicbridge"
uvicorn main:app --reload
```

API docs: http://127.0.0.1:8000/docs  
Health: http://127.0.0.1:8000/api/health

## 4. Connect frontend locally

Edit `frontend/config.js`:

```js
window.CIVICBRIDGE_API = "http://127.0.0.1:8000";
```

Run a local static server from the project root:

```bash
python -m http.server 5500
```

Open http://127.0.0.1:5500/frontend/

## 5. Provision the first admin account

For security, public registration cannot create an admin. Register a normal user through the website first. Then, in MongoDB Atlas Data Explorer, open `civicbridge.users`, locate that user by email and change:

```json
{ "role": "admin" }
```

Do not expose admin credentials or share the database connection string. Log into the separate Admin website with this account.

## 6. Deploy three services on Render

### A. Backend — Web Service
- New → Web Service → connect your GitHub repository.
- Root Directory: `backend`
- Build Command: `pip install -r requirements.txt`
- Start Command: `uvicorn main:app --host 0.0.0.0 --port $PORT`
- Add environment variables:
  - `MONGO_URI` = your Atlas connection string
  - `JWT_SECRET` = a long random secret
  - `DB_NAME` = `civicbridge`
  - `FRONTEND_ORIGIN` = `*` for initial testing (replace with both exact static-site origins after deployment, comma-separated)
  - `GEMINI_API_KEY` = optional Gemini key
- Deploy. Verify `https://YOUR-BACKEND.onrender.com/api/health` returns healthy.

### B. Frontend — Static Site
- New → Static Site → same repository.
- Root Directory: `frontend`
- Build Command: leave blank.
- Publish Directory: `.`
- After deployment, edit `frontend/config.js` in GitHub to use the actual backend URL and redeploy the static site.

### C. Admin — Static Site
- New → Static Site → same repository.
- Root Directory: `admin`
- Build Command: leave blank.
- Publish Directory: `.`

**Important:** After the frontend and admin URLs exist, set backend `FRONTEND_ORIGIN` to the exact two origins, separated by commas, then redeploy the backend. Example: `https://civicbridge.onrender.com,https://civicbridge-admin.onrender.com`.

## 7. Gemini AI

Set `GEMINI_API_KEY` in backend environment variables. If no key is present, the AI endpoint still works with the built-in rule-based fallback. The API key must only exist on the backend, never in browser JavaScript.

## 8. API route overview

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/register` | Create account |
| POST | `/api/auth/login` | Login |
| GET | `/api/auth/me` | Current user |
| GET/POST | `/api/challenges` | List / create |
| GET | `/api/challenges/{id}` | Challenge + discussion |
| POST | `/api/challenges/{id}/vote` | Toggle support |
| POST | `/api/challenges/{id}/comments` | Add comment / solution |
| GET | `/api/analytics` | Platform analytics |
| POST | `/api/ai/analyze` | AI / fallback analysis |
| GET | `/api/admin/overview` | Admin statistics |
| GET | `/api/admin/users` | User management view |
| GET | `/api/admin/challenges` | Challenge management view |
| PATCH | `/api/admin/challenges/{id}/status` | Change status |
| DELETE | `/api/admin/challenges/{id}` | Remove challenge |

## 9. Demo checklist

- [ ] Backend health check reports MongoDB connected.
- [ ] Register a student account.
- [ ] Log in and submit a challenge.
- [ ] Search/filter the challenge.
- [ ] Support it and add a comment / proposed solution.
- [ ] Run AI analysis with and without a Gemini key.
- [ ] Verify analytics change.
- [ ] Promote a separate account to admin in Atlas.
- [ ] Sign in on the admin website.
- [ ] Change challenge status and verify it on the public site.
- [ ] Delete a test challenge and verify related comments/votes are removed.

## Academic project note

This package contains functional source code, not pre-created live deployments. You must connect your own MongoDB Atlas, GitHub and Render accounts and complete the deployment steps. Render free services may sleep when inactive, so the first request after inactivity can take longer.
