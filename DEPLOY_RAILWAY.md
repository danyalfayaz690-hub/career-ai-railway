# Deploying on Railway (step by step)

This project is two services built from the same repository:

| Service  | Dockerfile path       | Public port | Volume        |
|----------|-----------------------|-------------|---------------|
| backend  | `backend/Dockerfile`  | set by Railway (`PORT`) | `/app/data` |
| frontend | `frontend/Dockerfile` | set by Railway (`PORT`) | none        |

Both services use **Root Directory = empty (repository root)**. The Dockerfile path picks which image to build.

## 1. Create the project

1. Railway → **New Project** → **Deploy from GitHub repo** → select the repository.
2. Railway creates one service. Open it → **Settings → Build**:
   - Root Directory: leave empty (`/`)
   - Dockerfile Path: `backend/Dockerfile`
3. Rename it `backend`.
4. Click **+ New → GitHub Repo** (same repository) to create the second service:
   - Root Directory: leave empty
   - Dockerfile Path: `frontend/Dockerfile`
5. Rename it `frontend`.

## 2. Backend: volume and variables

1. Backend → **Volumes** (or right-click the canvas → Volume) → attach to `backend`, mount path **`/app/data`**.
2. Backend → **Variables**, add:

| Name | Value |
|------|-------|
| `LLM_API_KEY` | your provider key |
| `LLM_BASE_URL` | `https://api.groq.com/openai/v1` |
| `LLM_MODEL` | your model name |
| `STUDENT_JWT_SECRET` | new random value, 32+ characters (do not reuse a local one) |
| `ALLOWED_ORIGINS` | the frontend's public address, e.g. `https://frontend-xyz.up.railway.app` |
| `TRUSTED_PROXY_COUNT` | `1` (required on Railway) |
| `ENABLE_API_DOCS` | `false` |
| `OPEN_REGISTRATION` | `false` (set `true` only after university approval) |
| `LOG_LEVEL` | `INFO` |

Optional: `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `JOOBLE_API_KEY`, `STT_API_KEY`.

Do **not** set `STUDENT_DB_PATH` or `STUDENT_UPLOAD_DIR`; the image already points them at `/app/data`.

3. Backend → **Settings → Networking → Generate Domain**. Note it (for example `backend-xyz.up.railway.app`).
4. Check `https://<backend-domain>/health` returns `{"status":"ok"}`.

## 3. Frontend: variables

1. Frontend → **Settings → Networking → Generate Domain**. This is the address students open.
2. Frontend → **Variables**, add:

| Name | Value |
|------|-------|
| `VITE_API_URL` | the backend's public address, e.g. `https://backend-xyz.up.railway.app` |

The frontend build refuses to start without `VITE_API_URL`. After changing it, redeploy the frontend (it is baked in at build time).

## 4. Load the student roster

Students can only register if their registration number is in the roster. Import it through the backend's **Console**:

1. Upload the roster CSV (header `registration_number,full_name,department`) by pasting it into a file:
   ```
   cat > /app/roster.csv << 'EOF'
   ...paste the CSV here...
   EOF
   ```
2. Import:
   ```
   python import_roster.py /app/roster.csv
   ```
3. Students can now open the frontend and click **Create an account**.

Use the official university list, not sample or test data, once the university has approved hosting.

## 5. Verify

1. Open the frontend address, create an account with a roster number, sign in.
2. Chat, the microphone (Chrome or Edge, or Brave with recording fallback), and Opportunities search.
3. If sign-in fails, check the backend's **Network Logs** (status codes) and **Deploy Logs** (tracebacks).

## Troubleshooting

| Symptom | Cause | Fix |
|---------|-------|-----|
| `unable to open database file` | volume not attached at `/app/data` | attach the volume at `/app/data` and redeploy |
| "Cannot reach the server" | `VITE_API_URL` wrong or frontend not rebuilt | fix the value and redeploy the frontend |
| CORS error in browser console | `ALLOWED_ORIGINS` does not match the frontend's address | set it to the exact `https://` frontend address, redeploy backend |
| Everyone gets "Too many attempts" | `TRUSTED_PROXY_COUNT` is 0 on Railway | set it to `1` and redeploy |
| Build fails: "VITE_API_URL build argument is required" | variable missing on the frontend | add it, then redeploy |

## Local run with Docker

```
cp .env.example .env        # then fill in the values
docker compose up --build
```

Backend: http://localhost:8000/health · Frontend: http://localhost:5173
