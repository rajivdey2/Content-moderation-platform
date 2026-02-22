from workers.celery_app import celery_app
from ml.text_moderator import get_text_moderator
from api.core.cache import cache
from api.core.config import settings
import requests
import logging
import time
from typing import Dict, List
import json

logger = logging.getLogger(__name__)

@celery_app.task(bind=True, name='workers.tasks.moderate_text_async')
def moderate_text_async(self, content: str, request_id: str, user_id: str = None):
    """
    Asynchronously moderate text content
    
    Args:
        content: Text to moderate
        request_id: Unique request identifier
        user_id: Optional user identifier
    
    Returns:
        Moderation result dict
    """
    try:
        logger.info(f"Starting async text moderation | Request: {request_id}")
        start_time = time.time()
        
        # Check cache first
        cached_result = cache.get(content, "text")
        if cached_result:
            logger.info(f"Cache HIT for async request {request_id}")
            return cached_result
        
        # Get moderator and process
        moderator = get_text_moderator()
        result = moderator.moderate(content)
        
        # Add metadata
        result['request_id'] = request_id
        result['user_id'] = user_id
        result['processing_time_ms'] = (time.time() - start_time) * 1000
        result['cached'] = False
        
        # Cache result
        cache.set(content, "text", result)
        
        logger.info(
            f"Async text moderation completed | Request: {request_id} | "
            f"Action: {result['action']} | Time: {result['processing_time_ms']:.2f}ms"
        )
        
        return result
        
    except Exception as e:
        logger.error(f"Async moderation error | Request: {request_id} | Error: {e}")
        self.retry(exc=e, countdown=60, max_retries=3)

@celery_app.task(bind=True, name='workers.tasks.moderate_batch_async')
def moderate_batch_async(self, texts: List[str], request_id: str, user_id: str = None):
    """
    Batch moderate multiple texts
    
    Args:
        texts: List of texts to moderate
        request_id: Unique request identifier
        user_id: Optional user identifier
    
    Returns:
        List of moderation results
    """
    try:
        logger.info(f"Starting batch moderation | Request: {request_id} | Items: {len(texts)}")
        start_time = time.time()
        
        moderator = get_text_moderator()
        results = moderator.moderate_batch(texts)
        
        # Add metadata to each result
        for i, result in enumerate(results):
            result['request_id'] = f"{request_id}_{i}"
            result['user_id'] = user_id
            result['cached'] = False
        
        processing_time = (time.time() - start_time) * 1000
        
        logger.info(
            f"Batch moderation completed | Request: {request_id} | "
            f"Items: {len(texts)} | Time: {processing_time:.2f}ms"
        )
        
        return {
            'results': results,
            'total_items': len(texts),
            'processing_time_ms': processing_time,
            'request_id': request_id
        }
        
    except Exception as e:
        logger.error(f"Batch moderation error | Request: {request_id} | Error: {e}")
        self.retry(exc=e, countdown=60, max_retries=3)

@celery_app.task(bind=True, name='workers.tasks.send_webhook')
def send_webhook(self, webhook_url: str, payload: Dict, request_id: str):
    """
    Send webhook notification
    
    Args:
        webhook_url: Webhook endpoint URL
        payload: Data to send
        request_id: Request identifier
    
    Returns:
        Success status
    """
    try:
        logger.info(f"Sending webhook | Request: {request_id} | URL: {webhook_url}")
        
        response = requests.post(
            webhook_url,
            json=payload,
            timeout=settings.WEBHOOK_TIMEOUT,
            headers={'Content-Type': 'application/json'}
        )
        
        response.raise_for_status()
        
        logger.info(
            f"Webhook sent successfully | Request: {request_id} | "
            f"Status: {response.status_code}"
        )
        
        return {
            'success': True,
            'status_code': response.status_code,
            'request_id': request_id
        }
        
    except requests.exceptions.RequestException as e:
        logger.error(f"Webhook failed | Request: {request_id} | Error: {e}")
        
        # Retry with exponential backoff
        retry_count = self.request.retries
        if retry_count < settings.WEBHOOK_RETRY_ATTEMPTS:
            countdown = 2 ** retry_count * 60  # 1min, 2min, 4min
            self.retry(exc=e, countdown=countdown)
        else:
            logger.error(f"Webhook max retries exceeded | Request: {request_id}")
            return {
                'success': False,
                'error': str(e),
                'request_id': request_id
            }

@celery_app.task(name='workers.tasks.cleanup_old_cache')
def cleanup_old_cache():
    """
    Periodic task to cleanup old cache entries
    Run every hour
    """
    try:
        logger.info("Running cache cleanup task")
        # Redis handles TTL automatically, but we can do additional cleanup here
        stats = cache.get_stats()
        logger.info(f"Cache stats after cleanup: {stats}")
        return {'success': True, 'stats': stats}
    except Exception as e:
        logger.error(f"Cache cleanup error: {e}")
        return {'success': False, 'error': str(e)}

@celery_app.task(name='workers.tasks.health_check')
def health_check():
    """
    Worker health check task
    Used to monitor worker availability
    """
    return {
        'status': 'healthy',
        'timestamp': time.time()
    }

# Periodic tasks schedule
celery_app.conf.beat_schedule = {
    'cleanup-cache-every-hour': {
        'task': 'workers.tasks.cleanup_old_cache',
        'schedule': 3600.0,  # Every hour
    },
    'health-check-every-minute': {
        'task': 'workers.tasks.health_check',
        'schedule': 60.0,  # Every minute
    },
}