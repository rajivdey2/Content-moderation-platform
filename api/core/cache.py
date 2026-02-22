import redis
import json
import hashlib
from typing import Optional, Any
from api.core.config import settings
import logging

logger = logging.getLogger(__name__)

class CacheManager:
    """Redis cache manager with LRU eviction"""
    
    def __init__(self):
        self.redis_client = redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            max_connections=50
        )
        self.ttl = settings.CACHE_TTL_SECONDS
        self.prefix = "moderation:"
    
    def _generate_key(self, content: str, content_type: str) -> str:
        """Generate cache key from content hash"""
        content_hash = hashlib.sha256(content.encode()).hexdigest()
        return f"{self.prefix}{content_type}:{content_hash}"
    
    def get(self, content: str, content_type: str) -> Optional[dict]:
        """Get cached moderation result"""
        try:
            key = self._generate_key(content, content_type)
            cached = self.redis_client.get(key)
            
            if cached:
                logger.info(f"Cache HIT for key: {key[:50]}...")
                return json.loads(cached)
            
            logger.debug(f"Cache MISS for key: {key[:50]}...")
            return None
            
        except Exception as e:
            logger.error(f"Cache get error: {e}")
            return None
    
    def set(self, content: str, content_type: str, result: dict) -> bool:
        """Cache moderation result"""
        try:
            key = self._generate_key(content, content_type)
            serialized = json.dumps(result)
            
            self.redis_client.setex(
                key,
                self.ttl,
                serialized
            )
            
            logger.debug(f"Cache SET for key: {key[:50]}...")
            return True
            
        except Exception as e:
            logger.error(f"Cache set error: {e}")
            return False
    
    def invalidate(self, content: str, content_type: str) -> bool:
        """Invalidate cache entry"""
        try:
            key = self._generate_key(content, content_type)
            self.redis_client.delete(key)
            logger.info(f"Cache INVALIDATED for key: {key[:50]}...")
            return True
        except Exception as e:
            logger.error(f"Cache invalidate error: {e}")
            return False
    
    def get_stats(self) -> dict:
        """Get cache statistics"""
        try:
            info = self.redis_client.info('stats')
            keys = self.redis_client.dbsize()
            
            return {
                "total_keys": keys,
                "hits": info.get('keyspace_hits', 0),
                "misses": info.get('keyspace_misses', 0),
                "hit_rate": self._calculate_hit_rate(
                    info.get('keyspace_hits', 0),
                    info.get('keyspace_misses', 0)
                ),
                "memory_used": info.get('used_memory_human', 'N/A'),
                "connected_clients": info.get('connected_clients', 0)
            }
        except Exception as e:
            logger.error(f"Cache stats error: {e}")
            return {}
    
    def _calculate_hit_rate(self, hits: int, misses: int) -> float:
        """Calculate cache hit rate"""
        total = hits + misses
        return round((hits / total * 100) if total > 0 else 0, 2)
    
    def flush_all(self) -> bool:
        """Flush all cache (admin only)"""
        try:
            pattern = f"{self.prefix}*"
            cursor = 0
            deleted = 0
            
            while True:
                cursor, keys = self.redis_client.scan(
                    cursor, 
                    match=pattern, 
                    count=100
                )
                
                if keys:
                    deleted += self.redis_client.delete(*keys)
                
                if cursor == 0:
                    break
            
            logger.warning(f"Cache FLUSHED: {deleted} keys deleted")
            return True
            
        except Exception as e:
            logger.error(f"Cache flush error: {e}")
            return False
    
    def health_check(self) -> bool:
        """Check if Redis is healthy"""
        try:
            self.redis_client.ping()
            return True
        except Exception as e:
            logger.error(f"Redis health check failed: {e}")
            return False

# Global cache instance
cache = CacheManager()