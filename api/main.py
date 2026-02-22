from fastapi import FastAPI, Request, Depends, HTTPException, status, Security
from fastapi.security import APIKeyHeader
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.middleware.gzip import GZipMiddleware
import time
import uuid
from datetime import datetime
import logging

from api.core.config import settings
from api.core.cache import cache
from api.middleware.rate_limiter import rate_limiter
from api.models.schemas import (
    TextModerationRequest,
    ModerationResponse,
    ModerationResult,
    HealthCheck,
    SystemStats,
    ContentType,
    ModerationScore
)
from ml.text_moderator import get_text_moderator

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# API Key Security Scheme for Swagger UI
api_key_header = APIKeyHeader(name=settings.API_KEY_NAME, auto_error=False)

# Create FastAPI app
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Scalable Content Moderation Platform with ML",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Add middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_HOSTS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(GZipMiddleware, minimum_size=1000)

# Global state
app.state.start_time = time.time()
app.state.request_count = 0

# Security: API Key validation
async def verify_api_key(api_key: str = Security(api_key_header)):
    """Verify API key from header"""
    
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key required. Include 'X-API-Key' header."
        )
    
    # Get valid API keys as list
    valid_keys = settings.get_api_keys()
    
    if api_key not in valid_keys:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid API key"
        )
    
    return api_key

# Middleware: Request tracking
@app.middleware("http")
async def track_requests(request: Request, call_next):
    """Track request metrics"""
    start_time = time.time()
    request_id = str(uuid.uuid4())
    
    # Add request ID to state
    request.state.request_id = request_id
    
    # Increment counter
    app.state.request_count += 1
    
    # Process request
    response = await call_next(request)
    
    # Calculate processing time
    process_time = (time.time() - start_time) * 1000
    
    # Add headers
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time-Ms"] = str(round(process_time, 2))
    
    # Add rate limit headers if available
    if hasattr(request.state, 'rate_limit_headers'):
        for key, value in request.state.rate_limit_headers.items():
            response.headers[key] = value
    
    logger.info(
        f"Request {request_id} | {request.method} {request.url.path} | "
        f"Status: {response.status_code} | Time: {process_time:.2f}ms"
    )
    
    return response

# Routes
@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "running",
        "docs": "/docs",
        "health": "/health"
    }

@app.get("/health", response_model=HealthCheck)
@app.head("/health")
async def health_check():
    """Health check endpoint"""
    start_time = time.time()
    
    components = {
        "api": True,
        "cache": cache.health_check(),
        "ml_model": get_text_moderator().health_check()
    }
    
    latency = (time.time() - start_time) * 1000
    
    return HealthCheck(
        status="healthy" if all(components.values()) else "degraded",
        version=settings.APP_VERSION,
        environment=settings.ENVIRONMENT,
        timestamp=datetime.now(),
        components=components,
        latency_ms=round(latency, 2)
    )

@app.post("/api/v1/moderate/text", response_model=ModerationResponse)
async def moderate_text(
    request: Request,
    data: TextModerationRequest,
    api_key: str = Depends(verify_api_key)
):
    """
    Moderate text content
    
    Supports:
    - Synchronous processing (default)
    - Asynchronous processing (with webhook)
    - Result caching
    """
    start_time = time.time()
    
    # Check rate limits
    await rate_limiter.check_rate_limit(request)
    
    # Generate request ID
    request_id = request.state.request_id
    
    try:
        # Check cache first
        cached_result = cache.get(data.content, "text")
        
        if cached_result:
            logger.info(f"Cache HIT for request {request_id}")
            return ModerationResponse(
                success=True,
                result=ModerationResult(**cached_result),
                cached=True
            )
        
        # Process with ML model
        moderator = get_text_moderator()
        ml_result = moderator.moderate(data.content)
        
        # Calculate processing time
        processing_time = (time.time() - start_time) * 1000
        
        # Build response
        moderation_result = ModerationResult(
            request_id=request_id,
            content_type=ContentType.TEXT,
            action=ml_result['action'],
            severity=ml_result['severity'],
            scores=[
                ModerationScore(**score) 
                for score in ml_result['scores']
            ],
            explanation=_generate_explanation(ml_result),
            processing_time_ms=round(processing_time, 2),
            flagged_categories=ml_result['flagged_categories'],
            confidence=ml_result['confidence'],
            metadata={
                "user_id": data.user_id,
                "context": data.context
            },
            timestamp=datetime.now()
        )
        
        # Cache result
        cache.set(
            data.content,
            "text",
            moderation_result.model_dump()
        )
        
        logger.info(
            f"Text moderation completed | Request: {request_id} | "
            f"Action: {ml_result['action']} | Time: {processing_time:.2f}ms"
        )
        
        return ModerationResponse(
            success=True,
            result=moderation_result,
            cached=False
        )
        
    except Exception as e:
        logger.error(f"Moderation error for request {request_id}: {e}")
        return ModerationResponse(
            success=False,
            error=str(e)
        )

@app.get("/api/v1/stats", response_model=SystemStats)
async def get_stats(api_key: str = Depends(verify_api_key)):
    """Get system statistics (admin only)"""
    
    cache_stats = cache.get_stats()
    uptime = time.time() - app.state.start_time
    
    return SystemStats(
        total_requests=app.state.request_count,
        requests_per_minute=round(app.state.request_count / (uptime / 60), 2),
        cache_hit_rate=cache_stats.get('hit_rate', 0),
        average_latency_ms=0.0,  # TODO: Calculate from metrics
        active_workers=1,  # TODO: Get from worker pool
        queue_size=0,  # TODO: Get from Celery
        uptime_seconds=int(uptime),
        error_rate=0.0  # TODO: Calculate from metrics
    )

@app.post("/api/v1/cache/flush")
async def flush_cache(api_key: str = Depends(verify_api_key)):
    """Flush cache (admin only)"""
    success = cache.flush_all()
    
    return {
        "success": success,
        "message": "Cache flushed successfully" if success else "Cache flush failed"
    }

def _generate_explanation(ml_result: dict) -> str:
    """Generate human-readable explanation"""
    flagged = ml_result['flagged_categories']
    action = ml_result['action']
    confidence = ml_result['confidence']
    
    if action == "approve":
        return f"Content appears safe with {confidence:.1%} confidence. No policy violations detected."
    
    elif action == "flag":
        return f"Content flagged for potential issues: {', '.join(flagged)}. Manual review recommended."
    
    elif action == "review":
        return f"Content requires review due to: {', '.join(flagged)}. Confidence: {confidence:.1%}."
    
    else:  # reject
        return f"Content violates policies: {', '.join(flagged)}. Automatic rejection with {confidence:.1%} confidence."

# Startup event
@app.on_event("startup")
async def startup_event():
    """Initialize services on startup"""
    logger.info(f"🚀 Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    logger.info(f"Environment: {settings.ENVIRONMENT}")
    
    # Warm up ML models
    logger.info("Loading ML models...")
    get_text_moderator()
    
    # Check cache connection
    if cache.health_check():
        logger.info("✓ Cache connected")
    else:
        logger.warning("⚠️  Cache not available")
    
    logger.info("✓ Application started successfully")

# Shutdown event
@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown"""
    logger.info("Shutting down application...")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "api.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        workers=settings.MAX_WORKERS
    )