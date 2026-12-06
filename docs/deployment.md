# Production Deployment Guide

## 1. Supabase (Database, Auth, Storage)
- Run `supabase/migrations/001_initial_schema.sql` in the Supabase SQL Editor.
- Ensure `knowledge-documents` bucket is private.

## 2. Backend on Render
- Root Directory: `backend`
- Build Command: `pip install -r requirements.txt`
- Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Health Check Path: `/health`

## 3. Frontend on Vercel
- Root Directory: `frontend`
- Framework Preset: Next.js
- Set `NEXT_PUBLIC_API_URL` to your Render backend URL.

## Free-Tier Limitations
- **Render Free**: Spins down after 15 minutes of inactivity (first request takes ~30–50s); ephemeral disk (all persistent files must go to Supabase Storage).
- **Supabase Free**: 500 MB database, 1 GB file storage, pauses after 7 days of inactivity.
