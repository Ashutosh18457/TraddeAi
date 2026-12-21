from fastapi import Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import analyse, analytics, auth, behaviour, brokers, global_markets, intelligence, journal, ml, options, privacy, quant, reports, risk
from app.core.config import settings
from app.core.rate_limit import rate_limit_dependency, rate_limiter

settings.validate_production_secrets()

app = FastAPI(
    title="TradeKavach AI API",
    version="0.1.0",
    description=(
        "Independent Trading Risk Intelligence Platform API. "
        "Provides deterministic TrueProfit cost accounting, TradingMirror AI behaviour analytics, "
        "RiskKavach rule monitoring, OptionLens quantitative modeling, and TradeReport AI exports. Non-advisory only."
    ),
    docs_url="/docs" if settings.app_env != "production" else None,
    redoc_url="/redoc" if settings.app_env != "production" else None,
)


@app.exception_handler(Exception)
async def safe_global_exception_handler(request: Request, exc: Exception):
    """Never expose raw stack traces or database internals to API clients."""
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An unexpected internal error occurred."},
    )


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
    if settings.app_env.lower() == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


# Register CORS after security headers so it wraps all responses (including preflight OPTIONS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)


@app.get("/health", tags=["System"])
@app.get("/api/v1/health", tags=["System"])
def health_check():
    return {
        "status": "ok",
        "service": "TradeKavach AI",
        "env": settings.app_env,
        "redis": "connected" if rate_limiter._redis is not None else "memory_fallback",
    }


api_deps = [Depends(rate_limit_dependency)]
app.include_router(auth.router, prefix=settings.api_prefix, dependencies=api_deps)
app.include_router(analyse.router, prefix=settings.api_prefix, dependencies=api_deps)
app.include_router(global_markets.router, prefix=settings.api_prefix, dependencies=api_deps)
app.include_router(analytics.router, prefix=settings.api_prefix, dependencies=api_deps)
app.include_router(behaviour.router, prefix=settings.api_prefix, dependencies=api_deps)
app.include_router(risk.router, prefix=settings.api_prefix, dependencies=api_deps)
app.include_router(options.router, prefix=settings.api_prefix, dependencies=api_deps)
app.include_router(journal.router, prefix=settings.api_prefix, dependencies=api_deps)
app.include_router(reports.router, prefix=settings.api_prefix, dependencies=api_deps)
app.include_router(quant.router, prefix=settings.api_prefix, dependencies=api_deps)
app.include_router(ml.router, prefix=settings.api_prefix, dependencies=api_deps)
app.include_router(intelligence.router, prefix=settings.api_prefix, dependencies=api_deps)
app.include_router(brokers.router, prefix=settings.api_prefix, dependencies=api_deps)
app.include_router(privacy.router, prefix=settings.api_prefix, dependencies=api_deps)
