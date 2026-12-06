# START HERE: Beginner-Friendly Step-by-Step Running Guide (Windows 10 / 11)

Welcome! This guide walks you through running the **Enterprise-Grade AI Knowledge Intelligence Platform** from scratch on **Windows 10 or Windows 11**, even if you are new to Supabase, FastAPI, Next.js, or cloud deployment.

---

## STEP 1: Software Installation

Install these tools on your Windows computer:
1. **Python 3.11+**: Download from https://www.python.org/downloads/ (Check **"Add Python to PATH"** during installation).
2. **Node.js 20+ LTS**: Download from https://nodejs.org/.
3. **Git**: Download from https://git-scm.com/download/win.
4. **VS Code**: Download from https://code.visualstudio.com/.
5. **Docker Desktop** *(Optional)*: Download from https://www.docker.com/products/docker-desktop/.

Open **PowerShell** and verify your installations:
```powershell
python --version
node --version
npm --version
git --version
```

---

## STEP 2: Download / Open Project

If cloning from GitHub:
```powershell
git clone <your-repository-url>
cd enterprise-ai-knowledge-platform
```
Or open the project folder directly in VS Code.

---

## STEP 3: Supabase Setup (Database, pgvector, Auth & Storage)

1. Go to https://supabase.com and create a free account.
2. Click **New Project**, choose a name and a strong database password, and wait ~2 minutes for provisioning.
3. Go to **Project Settings -> API** and copy:
   - **Project URL** (`SUPABASE_URL`)
   - **anon public** key (`SUPABASE_ANON_KEY`)
   - **service_role** key (`SUPABASE_SERVICE_ROLE_KEY`) — *Keep this secret! Backend only.*
4. Go to **Project Settings -> Database -> Connection string -> URI** and copy your PostgreSQL connection string (`DATABASE_URL`). Replace `postgresql://` with `postgresql+asyncpg://` for the backend.
5. Go to **SQL Editor** in Supabase, click **New Query**, paste the entire contents of `supabase/migrations/001_initial_schema.sql`, and click **Run**.
   - This enables `pgvector`, creates all 10 tables, sets up HNSW & GIN indexes, enables Row Level Security (RLS), and creates the `knowledge-documents` Storage bucket.

---

## STEP 4: Google Gemini API Setup

1. Open Google AI Studio: https://aistudio.google.com/
2. Sign in with your Google account and click **Get API Key -> Create API key**.
3. Copy your `GEMINI_API_KEY`.
4. Recommended model: `gemini-2.5-flash`.

---

## STEP 5: Backend Setup (Windows PowerShell)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
```
> **Note on PowerShell Execution Policy**: If you see *"running scripts is disabled on this system"*, run:
> ```powershell
> Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
> ```
> Then run `.venv\Scripts\Activate.ps1` again.

Install Python dependencies:
```powershell
pip install -r requirements.txt
```

Create `backend\.env` by copying `.env.example` and filling in your **Supabase** and **Gemini** keys:
```env
SUPABASE_URL=https://your-project-id.supabase.co
SUPABASE_ANON_KEY=your-anon-key
SUPABASE_SERVICE_ROLE_KEY=your-service-role-key
SUPABASE_STORAGE_BUCKET=knowledge-documents
DATABASE_URL=postgresql+asyncpg://postgres:your-password@db.your-project-id.supabase.co:5432/postgres

GEMINI_API_KEY=your-gemini-api-key
GEMINI_MODEL=gemini-2.5-flash
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
EMBEDDING_DIMENSION=384
RERANKER_ENABLED=true
RERANKER_MODEL=BAAI/bge-reranker-base
CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
```

---

## STEP 6: Verify Database Initialization

In Supabase **Table Editor**, confirm these tables exist:
`profiles`, `knowledge_bases`, `documents`, `document_chunks`, `conversations`, `messages`, `evaluation_datasets`, `evaluation_runs`, `user_settings`, `query_analytics`.
In **Storage**, confirm the `knowledge-documents` bucket exists.

---

## STEP 7: Start the Backend

From the `backend` folder (with `.venv` activated):
```powershell
uvicorn app.main:app --reload --port 8000
```
Open your browser to:
- Health Check: http://localhost:8000/health
- Interactive API Docs (Swagger): http://localhost:8000/docs

---

## STEP 8: Frontend Setup

Open a **second PowerShell terminal**:
```powershell
cd frontend
npm install
```

Create `frontend\.env.local`:
```env
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_SUPABASE_URL=https://your-project-id.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=your-anon-key
```
> **Security**: NEVER put `SUPABASE_SERVICE_ROLE_KEY` or `GEMINI_API_KEY` in `frontend/.env.local`.

---

## STEP 9: Start the Frontend

```powershell
npm run dev
```
Open http://localhost:3000 in your browser.

---

## STEP 10: End-to-End Test Scenario

1. Click **Get Started** and register a user.
2. Sign in at `/login`.
3. Go to **Knowledge Bases -> Create Knowledge Base** (e.g., "Engineering Docs").
4. Open the knowledge base and upload a PDF document.
5. Wait a few seconds until the status changes from `processing` to `indexed`.
6. Go to **AI Chat**, select your knowledge base, and ask a question about the PDF.
7. Verify the answer and click the citation badge (e.g., `[1] filename.pdf · p.2`) to view the exact source passage.
8. Ask a follow-up question to test conversational memory.
9. Go to **RAGAS Evaluation**, create a small dataset, and run `agentic_rag` vs `hybrid_rerank`.
10. Delete a document and verify its chunks are removed.

---

## STEP 11: Docker Setup (Optional)

Ensure Docker Desktop is running, then from the project root:
```powershell
docker compose up --build
```
- Frontend: http://localhost:3000
- Backend: http://localhost:8000/docs

---

## STEP 12: GitHub Setup

```powershell
git init
git add .
git commit -m "Initial commit: Enterprise AI Knowledge Intelligence Platform"
git branch -M main
git remote add origin https://github.com/<your-username>/enterprise-ai-knowledge-platform.git
git push -u origin main
```
Ensure `.gitignore` is present so `.env` and `.env.local` are never pushed.

---

## STEP 13: Deploy Frontend to Vercel

1. Go to https://vercel.com and import your GitHub repository.
2. Set **Root Directory** to `frontend`.
3. Add Environment Variables:
   - `NEXT_PUBLIC_API_URL` = `https://your-render-backend.onrender.com`
   - `NEXT_PUBLIC_SUPABASE_URL`
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY`
4. Click **Deploy**.

---

## STEP 14: Deploy Backend to Render

1. Go to https://render.com and create a **New Web Service** connected to your GitHub repo.
2. Set **Root Directory** to `backend`.
3. **Build Command**: `pip install -r requirements.txt`
4. **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
5. Add all backend environment variables (`SUPABASE_*`, `DATABASE_URL`, `GEMINI_API_KEY`, `CORS_ORIGINS=https://your-vercel-app.vercel.app`).
6. Deploy and verify `https://your-render-backend.onrender.com/health`.

> **Free-Tier Limitations**: Render free tier sleeps after 15 minutes of inactivity and has an ephemeral filesystem. All documents and embeddings are stored in Supabase Storage and PostgreSQL so no data is lost on restart.

---

## STEP 15: Connect Production Services

```text
Vercel (Next.js) ---> Render (FastAPI) ---> Supabase (PostgreSQL + pgvector + Storage + Auth)
                                        \--> Google Gemini API
```
Verify by registering a user on your Vercel URL, uploading a document, and chatting.

---

## STEP 16: Troubleshooting

| Issue | Cause | Fix |
| :--- | :--- | :--- |
| `python` not recognized | Python not in Windows PATH | Reinstall Python and check "Add Python to PATH" |
| `.venv\Scripts\Activate.ps1` blocked | PowerShell execution policy | Run `Set-ExecutionPolicy RemoteSigned -Scope CurrentUser` |
| `JWT validation failed` (401) | Wrong `SUPABASE_JWT_SECRET` | Copy JWT Secret from Supabase -> Settings -> API |
| `CORS error` in browser | Frontend URL missing in `CORS_ORIGINS` | Add `http://localhost:3000` (or Vercel URL) to `backend/.env` |
| `GEMINI_API_KEY is not configured` | Missing key in `backend/.env` | Add valid key from Google AI Studio and restart Uvicorn |
| `vector` type does not exist | `001_initial_schema.sql` not run | Run migration SQL in Supabase SQL Editor |
| Embedding dimension mismatch | Changed `EMBEDDING_MODEL` without updating table | Keep `BAAI/bge-small-en-v1.5` (384 dims) or alter `vector(N)` |
