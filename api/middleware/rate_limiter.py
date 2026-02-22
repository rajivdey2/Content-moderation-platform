import redis
import time
from fastapi import Request, HTTPException
from api.core.config import settings
import logging

logger = logging.getLogger(__name__)

class RateLimiter:
    """Token bucket rate limiter with Redis"""
    
    def __init__(self):
        self.redis_client = redis.from_url(
            settings.REDIS_URL,
            decode_responses=True
        )
        self.rate_per_minute = settings.RATE_LIMIT_PER_MINUTE
        self.rate_per_hour = settings.RATE_LIMIT_PER_HOUR
        self.burst_limit = settings.BURST_LIMIT
    
    def _get_identifier(self, request: Request) -> str:
        """Get unique identifier for rate limiting (API key or IP)"""
        # Try API key first
        api_key = request.headers.get(settings.API_KEY_NAME)
        if api_key:
            return f"api_key:{api_key}"
        
        # Fallback to IP address
        forwarded_for = request.headers.get("X-Forwarded-For")
        if forwarded_for:
            ip = forwarded_for.split(",")[0].strip()
        else:
            ip = request.client.host if request.client else "unknown"
        
        return f"ip:{ip}"
    
    async def check_rate_limit(self, request: Request) -> bool:
        """
        Check if request is within rate limits
        Uses sliding window algorithm
        """
        identifier = self._get_identifier(request)
        
        # Check minute limit
        minute_key = f"rate_limit:minute:{identifier}"
        minute_count = await self._increment_counter(minute_key, 60)
        
        if minute_count > self.rate_per_minute:
            logger.warning(f"Rate limit exceeded (minute): {identifier}")
            raise HTTPException(
                status_code=429,
                detail={
                    "error": "Rate limit exceeded",
                    "limit": self.rate_per_minute,
                    "window": "minute",
                    "retry_after": await self._get_ttl(minute_key)
                }
            )
        
        # Check hour limit
        hour_key = f"rate_limit:hour:{identifier}"
        hour_count = await self._increment_counter(hour_key, 3600)
        
        if hour_count > self.rate_per_hour:
            logger.warning(f"Rate limit exceeded (hour): {identifier}")
            raise HTTPException(
                status_code=429,
                detail={
                    "error": "Rate limit exceeded",
                    "limit": self.rate_per_hour,
                    "window": "hour",
                    "retry_after": await self._get_ttl(hour_key)
                }
            )
        
        # Check burst limit (requests in last second)
        burst_key = f"rate_limit:burst:{identifier}"
        burst_count = await self._increment_counter(burst_key, 1)
        
        if burst_count > self.burst_limit:
            logger.warning(f"Burst limit exceeded: {identifier}")
            raise HTTPException(
                status_code=429,
                detail={
                    "error": "Too many requests in a short time",
                    "limit": self.burst_limit,
                    "window": "second",
                    "retry_after": 1
                }
            )
        
        # Add rate limit headers to response
        request.state.rate_limit_headers = {
            "X-RateLimit-Limit-Minute": str(self.rate_per_minute),
            "X-RateLimit-Remaining-Minute": str(self.rate_per_minute - minute_count),
            "X-RateLimit-Limit-Hour": str(self.rate_per_hour),
            "X-RateLimit-Remaining-Hour": str(self.rate_per_hour - hour_count),
        }
        
        return True
    
    async def _increment_counter(self, key: str, ttl: int) -> int:
        """Increment counter with TTL"""
        try:
            pipe = self.redis_client.pipeline()
            pipe.incr(key)
            pipe.expire(key, ttl)
            result = pipe.execute()
            return result[0]
        except Exception as e:
            logger.error(f"Rate limit counter error: {e}")
            return 0  # Fail open
    
    async def _get_ttl(self, key: str) -> int:
        """Get time to live for key"""
        try:
            return self.redis_client.ttl(key)
        except Exception as e:
            logger.error(f"TTL lookup error: {e}")
            return 60  # Default
    
    async def get_usage(self, api_key: str) -> dict:
        """Get current usage for an API key"""
        try:
            identifier = f"api_key:{api_key}"
            
            minute_key = f"rate_limit:minute:{identifier}"
            hour_key = f"rate_limit:hour:{identifier}"
            
            minute_count = int(self.redis_client.get(minute_key) or 0)
            hour_count = int(self.redis_client.get(hour_key) or 0)
            
            return {
                "minute": {
                    "used": minute_count,
                    "limit": self.rate_per_minute,
                    "remaining": max(0, self.rate_per_minute - minute_count),
                    "reset_in": self.redis_client.ttl(minute_key)
                },
                "hour": {
                    "used": hour_count,
                    "limit": self.rate_per_hour,
                    "remaining": max(0, self.rate_per_hour - hour_count),
                    "reset_in": self.redis_client.ttl(hour_key)
                }
            }
        except Exception as e:
            logger.error(f"Usage lookup error: {e}")
            return {}
    
    def reset_limits(self, identifier: str) -> bool:
        """Reset rate limits for identifier (admin only)"""
        try:
            patterns = [
                f"rate_limit:minute:{identifier}",
                f"rate_limit:hour:{identifier}",
                f"rate_limit:burst:{identifier}"
            ]
            
            for pattern in patterns:
                self.redis_client.delete(pattern)
            
            logger.info(f"Rate limits reset for: {identifier}")
            return True
            
        except Exception as e:
            logger.error(f"Reset limits error: {e}")
            return False

# Global rate limiter instance
rate_limiter = RateLimiter()