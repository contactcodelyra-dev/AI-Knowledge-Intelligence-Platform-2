# Security & Data Privacy

- **Authentication**: Every API route (except `/health`) requires a valid Supabase JWT verified via `SUPABASE_JWT_SECRET`.
- **Data Isolation**: Enforced at both the FastAPI service layer (`user_id` ownership checks) and PostgreSQL RLS policies.
- **File Upload Hardening**: Extension allowlist, MIME type validation, and configurable size limit (`MAX_UPLOAD_SIZE_MB=25`).
- **SSRF Protection**: `validate_url_ssrf()` blocks non-HTTP(S) schemes, localhost, private IPv4/IPv6 ranges, link-local / cloud metadata IPs (`169.254.169.254`), and unverified redirects.
- **Prompt Injection Defense**: System prompts explicitly instruct Gemini to treat retrieved document passages as untrusted data.
- **Cloud LLM Privacy Notice**: When `LLM_PROVIDER=gemini`, retrieved context passages and user queries are transmitted to Google Gemini API.
