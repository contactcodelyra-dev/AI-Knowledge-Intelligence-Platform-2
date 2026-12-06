import ipaddress
import socket
import time
from collections import defaultdict
from typing import Dict, List, Optional
from urllib.parse import urlparse

import httpx
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)
security_scheme = HTTPBearer(auto_error=False)

# In-memory sliding-window rate limiter per IP/user
_rate_limit_store: Dict[str, List[float]] = defaultdict(list)

# Short-lived token verification cache: token -> (AuthenticatedUser, expires_at)
_token_cache: Dict[str, tuple["AuthenticatedUser", float]] = {}
_TOKEN_CACHE_TTL_SECONDS = 60.0


class AuthenticatedUser:
    """Represents a verified user authenticated via Supabase Auth."""

    def __init__(self, user_id: str, email: Optional[str] = None, role: str = "authenticated"):
        self.id = user_id
        self.email = email
        self.role = role


async def verify_supabase_token(token: str, settings: Settings) -> AuthenticatedUser:
    """
    Verify a Supabase access token directly via Supabase Auth (/auth/v1/user)
    with a 60-second in-memory cache so repeated requests don't pay network latency.
    """
    now = time.time()
    cached = _token_cache.get(token)
    if cached and cached[1] > now:
        return cached[0]

    if not settings.SUPABASE_URL or not settings.SUPABASE_ANON_KEY:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="SUPABASE_URL and SUPABASE_ANON_KEY must be configured on the server.",
        )

    auth_url = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/user"
    headers = {
        "apikey": settings.SUPABASE_ANON_KEY,
        "Authorization": f"Bearer {token}",
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(auth_url, headers=headers)
        if resp.status_code != 200:
            _token_cache.pop(token, None)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired authentication credentials.",
            )
        data = resp.json()
        user_id = data.get("id")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid user payload from Supabase Auth.",
            )
        user = AuthenticatedUser(
            user_id=user_id,
            email=data.get("email"),
            role=data.get("role", "authenticated"),
        )
        _token_cache[token] = (user, now + _TOKEN_CACHE_TTL_SECONDS)
        return user
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Supabase Auth verification error", extra={"extra_data": {"error": str(exc)}})
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not verify authentication credentials.",
        )


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    """FastAPI dependency to require and validate a Bearer token via Supabase Auth."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header missing or invalid.",
        )
    return await verify_supabase_token(credentials.credentials, settings)


async def rate_limiter(request: Request, settings: Settings = Depends(get_settings)) -> None:
    """Simple per-client sliding window rate limiter."""
    client_ip = request.client.host if request.client else "unknown"
    now = time.time()
    window_start = now - 60.0
    timestamps = _rate_limit_store[client_ip]
    _rate_limit_store[client_ip] = [ts for ts in timestamps if ts > window_start]
    if len(_rate_limit_store[client_ip]) >= settings.RATE_LIMIT_PER_MINUTE:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again shortly.",
        )
    _rate_limit_store[client_ip].append(now)


def validate_url_ssrf(url: str) -> str:
    """
    Validate a URL to prevent Server-Side Request Forgery (SSRF).
    Blocks localhost, private IP ranges, link-local / cloud metadata IPs, and non-HTTP(S) schemes.
    """
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only http and https URLs are permitted.")
    hostname = parsed.hostname
    if not hostname:
        raise ValueError("URL must include a valid hostname.")

    lowered = hostname.lower()
    blocked_hosts = {"localhost", "127.0.0.1", "0.0.0.0", "::1", "metadata.google.internal"}
    if lowered in blocked_hosts or lowered.endswith(".local") or lowered.endswith(".internal"):
        raise ValueError("Access to internal or localhost addresses is forbidden.")

    try:
        addr_info = socket.getaddrinfo(hostname, None)
    except socket.gaierror as exc:
        raise ValueError(f"Could not resolve hostname '{hostname}': {exc}") from exc

    for info in addr_info:
        ip_str = info[4][0]
        ip_obj = ipaddress.ip_address(ip_str)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise ValueError(f"Resolved IP address {ip_str} is restricted.")

    return url.strip()
