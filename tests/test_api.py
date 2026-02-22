import pytest
from fastapi.testclient import TestClient
from api.main import app
from api.core.config import settings

client = TestClient(app)

# Test data
VALID_API_KEY = settings.API_KEYS[0]
INVALID_API_KEY = "invalid_key_123"

class TestHealthEndpoints:
    """Test health check endpoints"""
    
    def test_root_endpoint(self):
        """Test root endpoint returns info"""
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "name" in data
        assert "version" in data
    
    def test_health_check(self):
        """Test health endpoint"""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "components" in data
    
    def test_health_head_request(self):
        """Test health endpoint supports HEAD requests"""
        response = client.head("/health")
        assert response.status_code == 200


class TestAuthentication:
    """Test API key authentication"""
    
    def test_missing_api_key(self):
        """Request without API key should fail"""
        response = client.post(
            "/api/v1/moderate/text",
            json={"content": "test"}
        )
        assert response.status_code == 401
    
    def test_invalid_api_key(self):
        """Request with invalid API key should fail"""
        response = client.post(
            "/api/v1/moderate/text",
            headers={"X-API-Key": INVALID_API_KEY},
            json={"content": "test"}
        )
        assert response.status_code == 403
    
    def test_valid_api_key(self):
        """Request with valid API key should succeed"""
        response = client.post(
            "/api/v1/moderate/text",
            headers={"X-API-Key": VALID_API_KEY},
            json={"content": "This is a safe message"}
        )
        assert response.status_code == 200


class TestTextModeration:
    """Test text moderation functionality"""
    
    def test_safe_content(self):
        """Test moderation of safe content"""
        response = client.post(
            "/api/v1/moderate/text",
            headers={"X-API-Key": VALID_API_KEY},
            json={
                "content": "This is a friendly message",
                "async_processing": False
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "result" in data
        assert data["result"]["action"] == "approve"
    
    def test_empty_content(self):
        """Test with empty content"""
        response = client.post(
            "/api/v1/moderate/text",
            headers={"X-API-Key": VALID_API_KEY},
            json={"content": ""}
        )
        
        assert response.status_code == 422  # Validation error
    
    def test_long_content(self):
        """Test with very long content"""
        long_text = "a" * 15000  # Exceeds max length
        response = client.post(
            "/api/v1/moderate/text",
            headers={"X-API-Key": VALID_API_KEY},
            json={"content": long_text}
        )
        
        # Should still work (truncated)
        assert response.status_code == 200
    
    def test_response_structure(self):
        """Test response has correct structure"""
        response = client.post(
            "/api/v1/moderate/text",
            headers={"X-API-Key": VALID_API_KEY},
            json={"content": "Test message"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Check required fields
        assert "success" in data
        assert "result" in data or "error" in data
        
        if data["success"]:
            result = data["result"]
            assert "request_id" in result
            assert "content_type" in result
            assert "action" in result
            assert "severity" in result
            assert "scores" in result
            assert "confidence" in result
            assert "flagged_categories" in result
    
    def test_caching(self):
        """Test that identical content is cached"""
        content = "Unique test message for caching"
        
        # First request
        response1 = client.post(
            "/api/v1/moderate/text",
            headers={"X-API-Key": VALID_API_KEY},
            json={"content": content}
        )
        
        assert response1.status_code == 200
        data1 = response1.json()
        assert data1["cached"] is False
        
        # Second request (should be cached)
        response2 = client.post(
            "/api/v1/moderate/text",
            headers={"X-API-Key": VALID_API_KEY},
            json={"content": content}
        )
        
        assert response2.status_code == 200
        data2 = response2.json()
        assert data2["cached"] is True


class TestRateLimiting:
    """Test rate limiting functionality"""
    
    def test_rate_limit_headers(self):
        """Test that rate limit headers are present"""
        response = client.post(
            "/api/v1/moderate/text",
            headers={"X-API-Key": VALID_API_KEY},
            json={"content": "test"}
        )
        
        assert "X-RateLimit-Limit-Minute" in response.headers
        assert "X-RateLimit-Remaining-Minute" in response.headers


class TestStatistics:
    """Test statistics endpoint"""
    
    def test_get_stats(self):
        """Test retrieving system statistics"""
        response = client.get(
            "/api/v1/stats",
            headers={"X-API-Key": VALID_API_KEY}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert "total_requests" in data
        assert "cache_hit_rate" in data
        assert "uptime_seconds" in data


class TestErrorHandling:
    """Test error handling"""
    
    def test_invalid_json(self):
        """Test with invalid JSON"""
        response = client.post(
            "/api/v1/moderate/text",
            headers={
                "X-API-Key": VALID_API_KEY,
                "Content-Type": "application/json"
            },
            data="invalid json"
        )
        
        assert response.status_code == 422
    
    def test_missing_required_field(self):
        """Test with missing required field"""
        response = client.post(
            "/api/v1/moderate/text",
            headers={"X-API-Key": VALID_API_KEY},
            json={}  # Missing 'content'
        )
        
        assert response.status_code == 422


# Run tests with:
# pytest tests/test_api.py -v
# pytest tests/test_api.py --cov=api --cov-report=html