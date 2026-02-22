from celery import Celery
from api.core.config import settings
import logging

logger = logging.getLogger(__name__)

# Create Celery app
celery_app = Celery(
    "content_moderation",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=['workers.tasks']
)

# Configure Celery
celery_app.conf.update(
    # Task settings
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='UTC',
    enable_utc=True,
    
    # Performance
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=1000,
    
    # Retry settings
    task_default_retry_delay=60,
    task_max_retries=3,
    
    # Result backend
    result_expires=3600,
    result_persistent=True,
    
    # Task routing
    task_routes={
        'workers.tasks.moderate_text_async': {'queue': 'text'},
        'workers.tasks.moderate_image_async': {'queue': 'image'},
        'workers.tasks.moderate_batch_async': {'queue': 'batch'},
        'workers.tasks.send_webhook': {'queue': 'webhooks'},
    },
    
    # Monitoring
    worker_send_task_events=True,
    task_send_sent_event=True,
)

# Task priority queues
celery_app.conf.task_default_queue = 'default'
celery_app.conf.task_queues = {
    'default': {
        'exchange': 'default',
        'routing_key': 'default',
    },
    'text': {
        'exchange': 'text',
        'routing_key': 'text',
    },
    'image': {
        'exchange': 'image',
        'routing_key': 'image',
    },
    'batch': {
        'exchange': 'batch',
        'routing_key': 'batch',
    },
    'webhooks': {
        'exchange': 'webhooks',
        'routing_key': 'webhooks',
    },
}

logger.info("✓ Celery app configured")