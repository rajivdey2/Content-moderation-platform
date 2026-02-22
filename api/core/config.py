from pydantic_settings import BaseSettings
from pydantic import field_validator
from typing import Optional, List
import os

class Settings(BaseSettings):
    """Application configuration"""
    
    # Application
    APP_NAME: str = "Content Moderation Platform"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    
    # API
    API_V1_PREFIX: str = "/api/v1"
    API_KEY_NAME: str = "X-API-Key"
    ALLOWED_HOSTS: List[str] = ["*"]
    
    # Security
    SECRET_KEY: str = "your-secret-key-change-in-production"
    API_KEYS: str = "dev_key_12345"  # Change to str, we'll parse it
    
    # Rate Limiting
    RATE_LIMIT_PER_MINUTE: int = 100
    RATE_LIMIT_PER_HOUR: int = 5000
    BURST_LIMIT: int = 20
    
    # Redis
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    REDIS_PASSWORD: Optional[str] = None
    REDIS_URL: str = ""
    
    # Cache Settings
    CACHE_TTL_SECONDS: int = 3600
    CACHE_MAX_SIZE: int = 10000
    
    # Database (PostgreSQL)
    DATABASE_URL: str = "postgresql://user:password@localhost:5432/content_moderation"
    
    # Celery / RabbitMQ
    CELERY_BROKER_URL: str = "amqp://guest:guest@localhost:5672//"
    CELERY_RESULT_BACKEND: str = ""
    
    # ML Models
    TEXT_MODEL_NAME: str = "unitary/toxic-bert"
    IMAGE_MODEL_NAME: str = "openai/clip-vit-base-patch32"
    MODEL_CACHE_DIR: str = "./model_cache"
    
    # Thresholds
    TOXICITY_THRESHOLD: float = 0.7
    NSFW_THRESHOLD: float = 0.6
    
    # Performance
    MAX_WORKERS: int = 4
    BATCH_SIZE: int = 32
    MAX_CONTENT_LENGTH: int = 10000
    MAX_IMAGE_SIZE: int = 5242880
    
    # Circuit Breaker
    CIRCUIT_BREAKER_THRESHOLD: int = 5
    CIRCUIT_BREAKER_TIMEOUT: int = 60
    
    # Monitoring
    PROMETHEUS_PORT: int = 9090
    METRICS_ENABLED: bool = True
    
    # Webhooks
    WEBHOOK_TIMEOUT: int = 10
    WEBHOOK_RETRY_ATTEMPTS: int = 3
    
    @field_validator('API_KEYS', mode='before')
    @classmethod
    def parse_api_keys(cls, v):
        """Parse comma-separated API keys into list"""
        if isinstance(v, str):
            return v
        return v
    
    def get_api_keys(self) -> List[str]:
        """Get API keys as list"""
        return [key.strip() for key in self.API_KEYS.split(',') if key.strip()]
    
    def model_post_init(self, __context):
        """Build computed fields after initialization"""
        # Build Redis URL if not provided
        if not self.REDIS_URL:
            if self.REDIS_PASSWORD:
                self.REDIS_URL = f"redis://:{self.REDIS_PASSWORD}@{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"
            else:
                self.REDIS_URL = f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"
        
        # Build Celery result backend if not provided
        if not self.CELERY_RESULT_BACKEND:
            self.CELERY_RESULT_BACKEND = self.REDIS_URL
    
    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "ignore"

# Global settings instance
settings = Settings()