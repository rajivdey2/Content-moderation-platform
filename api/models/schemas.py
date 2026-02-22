from pydantic import BaseModel, Field, validator
from typing import Optional, Dict, List, Any
from enum import Enum
from datetime import datetime

# Enums
class ContentType(str, Enum):
    TEXT = "text"
    IMAGE = "image"
    VIDEO = "video"

class ModerationAction(str, Enum):
    APPROVE = "approve"
    REJECT = "reject"
    REVIEW = "review"
    FLAG = "flag"

class Severity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

# Request Models
class TextModerationRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=10000)
    context: Optional[Dict[str, Any]] = None
    user_id: Optional[str] = None
    async_processing: bool = False
    webhook_url: Optional[str] = None
    
    @validator('content')
    def content_not_empty(cls, v):
        if not v.strip():
            raise ValueError('Content cannot be empty')
        return v

class ImageModerationRequest(BaseModel):
    image_url: Optional[str] = None
    image_base64: Optional[str] = None
    context: Optional[Dict[str, Any]] = None
    user_id: Optional[str] = None
    async_processing: bool = False
    webhook_url: Optional[str] = None
    
    @validator('image_base64', 'image_url')
    def at_least_one_image_source(cls, v, values):
        if not v and not values.get('image_url'):
            raise ValueError('Either image_url or image_base64 must be provided')
        return v

class BatchModerationRequest(BaseModel):
    items: List[Dict[str, Any]] = Field(..., min_items=1, max_items=100)
    content_type: ContentType
    webhook_url: Optional[str] = None

# Response Models
class ModerationScore(BaseModel):
    category: str
    score: float = Field(..., ge=0.0, le=1.0)
    flagged: bool

class ModerationResult(BaseModel):
    request_id: str
    content_type: ContentType
    action: ModerationAction
    severity: Severity
    scores: List[ModerationScore]
    explanation: str
    processing_time_ms: float
    flagged_categories: List[str]
    confidence: float = Field(..., ge=0.0, le=1.0)
    metadata: Optional[Dict[str, Any]] = None
    timestamp: datetime

class ModerationResponse(BaseModel):
    success: bool
    result: Optional[ModerationResult] = None
    job_id: Optional[str] = None  # For async processing
    error: Optional[str] = None
    cached: bool = False

class BatchModerationResponse(BaseModel):
    success: bool
    job_id: str
    total_items: int
    estimated_completion_time: int  # seconds
    status_url: str

# Admin Models
class SystemStats(BaseModel):
    total_requests: int
    requests_per_minute: float
    cache_hit_rate: float
    average_latency_ms: float
    active_workers: int
    queue_size: int
    uptime_seconds: int
    error_rate: float

class HealthCheck(BaseModel):
    status: str
    version: str
    environment: str
    timestamp: datetime
    components: Dict[str, bool]
    latency_ms: float

# Webhook Models
class WebhookPayload(BaseModel):
    event: str
    request_id: str
    result: ModerationResult
    user_id: Optional[str] = None

class WebhookConfig(BaseModel):
    url: str
    events: List[str]
    secret: Optional[str] = None
    retry_attempts: int = 3
    timeout: int = 10

# Database Models (for ORM)
class ModerationLog(BaseModel):
    id: int
    request_id: str
    content_type: ContentType
    action: ModerationAction
    severity: Severity
    user_id: Optional[str]
    processing_time_ms: float
    cached: bool
    created_at: datetime
    
    class Config:
        from_attributes = True