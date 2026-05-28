from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from src.api.endpoints import router as api_router
from starlette.middleware.base import BaseHTTPMiddleware
import os

app = FastAPI(title="AI Trading System API", version="6.0 - ML Training")

# Public routes — accessible from anywhere (read-only dashboard)
PUBLIC_PATHS = {"/", "/api/dashboard", "/api/decision-log", "/openapi.json", "/docs", "/redoc"}

class PublicAccessGuard(BaseHTTPMiddleware):
    """Only allow public read-only access. Block all POST/PUT/DELETE from external IPs."""
    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        method = request.method
        client_ip = request.client.host if request.client else ""

        is_local = client_ip in ("127.0.0.1", "::1", "localhost")
        is_public_path = path in PUBLIC_PATHS or path.startswith("/api/stock/")
        is_safe_method = method in ("GET", "HEAD", "OPTIONS")

        # Allow everything from localhost
        if is_local:
            return await call_next(request)

        # Allow public paths with safe methods
        if is_public_path and is_safe_method:
            return await call_next(request)

        # Block everything else from external IPs
        if not is_safe_method:
            return JSONResponse(
                status_code=403,
                content={"error": "External write access denied"}
            )

        # Block non-public GET paths from external
        if not is_public_path:
            return JSONResponse(
                status_code=403,
                content={"error": "Access denied — use the dashboard at /"}
            )

        return await call_next(request)

app.add_middleware(PublicAccessGuard)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api")

@app.get("/", response_class=HTMLResponse)
def dashboard():
    """Serve the live trading dashboard."""
    html_path = os.path.join(os.path.dirname(__file__), "dashboard.html")
    try:
        with open(html_path) as f:
            return f.read()
    except FileNotFoundError:
        return "<h1>Dashboard not found</h1>"

@app.on_event("startup")
async def startup_event():
    print("\n" + "="*50)
    print("API Started — public dashboard on /")
    print("="*50 + "\n")

@app.on_event("shutdown")
async def shutdown_event():
    print("API shutting down.")
