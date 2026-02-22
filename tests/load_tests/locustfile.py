from locust import HttpUser, task, between
import random
import json

class ModerationUser(HttpUser):
    """
    Load testing user for content moderation API
    
    Run with:
        locust -f tests/load_tests/locustfile.py --host=http://localhost:8000
    
    Then open http://localhost:8089
    """
    
    wait_time = between(1, 3)  # Wait 1-3 seconds between requests
    
    # Sample test data
    test_texts = [
        "This is a normal message",
        "Hello, how are you today?",
        "Great product, highly recommend!",
        "This is spam content that should be flagged",
        "Toxic message with profanity",
        "Testing the moderation system",
        "Another test message for load testing",
        "Content moderation is important for online safety",
        "Machine learning helps automate content review",
        "This platform has great features"
    ]
    
    headers = {
        "X-API-Key": "dev_key_12345",
        "Content-Type": "application/json"
    }
    
    @task(10)
    def moderate_text(self):
        """Test text moderation endpoint (most common)"""
        text = random.choice(self.test_texts)
        
        payload = {
            "content": text,
            "context": {"source": "load_test"},
            "user_id": f"user_{random.randint(1, 1000)}",
            "async_processing": False
        }
        
        with self.client.post(
            "/api/v1/moderate/text",
            json=payload,
            headers=self.headers,
            catch_response=True
        ) as response:
            if response.status_code == 200:
                data = response.json()
                if data.get("success"):
                    response.success()
                else:
                    response.failure(f"API returned success=false: {data}")
            elif response.status_code == 429:
                response.failure("Rate limited")
            else:
                response.failure(f"Got status code {response.status_code}")
    
    @task(2)
    def health_check(self):
        """Test health endpoint"""
        with self.client.get(
            "/health",
            catch_response=True
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Health check failed: {response.status_code}")
    
    @task(1)
    def get_stats(self):
        """Test stats endpoint"""
        with self.client.get(
            "/api/v1/stats",
            headers=self.headers,
            catch_response=True
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Stats failed: {response.status_code}")
    
    def on_start(self):
        """Called when a user starts"""
        # Warm up with a health check
        self.client.get("/health")


class BurstUser(HttpUser):
    """
    Simulate burst traffic (for testing rate limits)
    """
    
    wait_time = between(0.1, 0.5)  # Very short wait time
    
    headers = {
        "X-API-Key": "dev_key_12345",
        "Content-Type": "application/json"
    }
    
    @task
    def burst_requests(self):
        """Send many requests quickly"""
        payload = {
            "content": "Burst test message",
            "async_processing": False
        }
        
        self.client.post(
            "/api/v1/moderate/text",
            json=payload,
            headers=self.headers
        )


class CacheTestUser(HttpUser):
    """
    Test cache performance with repeated content
    """
    
    wait_time = between(0.5, 1)
    
    # Reuse same content to test cache hits
    cached_text = "This exact message should be cached"
    
    headers = {
        "X-API-Key": "dev_key_12345",
        "Content-Type": "application/json"
    }
    
    @task
    def test_cached_content(self):
        """Test with same content (should hit cache)"""
        payload = {
            "content": self.cached_text,
            "async_processing": False
        }
        
        with self.client.post(
            "/api/v1/moderate/text",
            json=payload,
            headers=self.headers,
            catch_response=True
        ) as response:
            if response.status_code == 200:
                data = response.json()
                if data.get("cached"):
                    response.success()
                else:
                    # First request won't be cached
                    response.success()
            else:
                response.failure(f"Request failed: {response.status_code}")