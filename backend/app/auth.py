"""Optional shared-password gate for a deployed demo (DEMO_PASSWORD).

Why: every run spends real API quota, so a public URL must not let strangers start runs. One shared
password, a signed cookie, no user accounts — the smallest thing that protects a demo deployment.
Unset DEMO_PASSWORD (local dev) and the gate is off. /api/health stays open for platform health checks.
"""

from __future__ import annotations

import hashlib
import hmac
from html import escape
from urllib.parse import parse_qs

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from .config import get_settings

COOKIE = "hookline_auth"
OPEN_PATHS = {"/login", "/api/health"}

router = APIRouter()


def _token(password: str) -> str:
    return hmac.new(password.encode(), b"hookline-demo-v1", hashlib.sha256).hexdigest()


def is_authorised(request: Request) -> bool:
    password = get_settings().demo_password
    if not password or request.url.path in OPEN_PATHS:
        return True
    return hmac.compare_digest(request.cookies.get(COOKIE, ""), _token(password))


async def gate(request: Request, call_next) -> Response:
    if is_authorised(request):
        return await call_next(request)
    if request.url.path.startswith("/api/"):
        return JSONResponse({"detail": "Password required"}, status_code=401)
    return RedirectResponse("/login", status_code=303)


def _page(error: str = "") -> HTMLResponse:
    msg = f'<p style="color:#be123c;margin:0 0 12px">{escape(error)}</p>' if error else ""
    return HTMLResponse(
        f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Hookline · sign in</title></head>
<body style="font-family:system-ui,sans-serif;background:#fafaf9;display:grid;place-items:center;height:100vh;margin:0">
<form method="post" action="/login" style="background:#fff;border:1px solid #e7e5e4;border-radius:12px;padding:28px;width:300px">
<h1 style="font-size:18px;margin:0 0 4px">Hookline</h1>
<p style="color:#78716c;font-size:13px;margin:0 0 16px">Demo access. Every run does live research.</p>
{msg}<input type="password" name="password" placeholder="Password" autofocus
 style="width:100%;box-sizing:border-box;padding:9px 12px;border:1px solid #d6d3d1;border-radius:8px;font-size:14px">
<button style="margin-top:12px;width:100%;padding:9px;border:0;border-radius:8px;background:#1c1917;color:#fff;font-size:14px">
Sign in</button></form></body></html>""",
        status_code=401 if error else 200,
    )


@router.get("/login", include_in_schema=False)
def login_page() -> HTMLResponse:
    return _page()


@router.post("/login", include_in_schema=False)
async def login(request: Request) -> Response:
    password = get_settings().demo_password
    if not password:
        return RedirectResponse("/", status_code=303)
    supplied = parse_qs((await request.body()).decode()).get("password", [""])[0]
    if not hmac.compare_digest(supplied.encode(), password.encode()):
        return _page("Wrong password.")
    resp = RedirectResponse("/", status_code=303)
    secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    resp.set_cookie(
        COOKIE, _token(password), httponly=True, samesite="lax", secure=secure, max_age=14 * 86400
    )
    return resp
