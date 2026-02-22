from transformers import pipeline, AutoTokenizer, AutoModelForSequenceClassification
import torch
from typing import Dict, List
import logging
from api.core.config import settings

logger = logging.getLogger(__name__)

class TextModerator:
    """Text moderation using transformer models"""
    
    def __init__(self):
        self.device = 0 if torch.cuda.is_available() else -1
        self.model_name = settings.TEXT_MODEL_NAME
        self.threshold = settings.TOXICITY_THRESHOLD
        
        logger.info(f"Loading text moderation model: {self.model_name}")
        logger.info(f"Using device: {'GPU' if self.device == 0 else 'CPU'}")
        
        try:
            # Load model and tokenizer
            self.tokenizer = AutoTokenizer.from_pretrained(
                self.model_name,
                cache_dir=settings.MODEL_CACHE_DIR
            )
            
            self.model = AutoModelForSequenceClassification.from_pretrained(
                self.model_name,
                cache_dir=settings.MODEL_CACHE_DIR
            )
            
            # Create pipeline
            self.classifier = pipeline(
                "text-classification",
                model=self.model,
                tokenizer=self.tokenizer,
                device=self.device,
                top_k=None  # Return all labels
            )
            
            logger.info("✓ Text moderation model loaded successfully")
            
        except Exception as e:
            logger.error(f"Failed to load text model: {e}")
            raise
    
    def moderate(self, text: str) -> Dict:
        """
        Moderate text content
        
        Returns:
            {
                'scores': [{'label': str, 'score': float, 'flagged': bool}],
                'flagged_categories': List[str],
                'action': str,
                'severity': str,
                'confidence': float
            }
        """
        try:
            # Truncate text if too long
            if len(text) > settings.MAX_CONTENT_LENGTH:
                text = text[:settings.MAX_CONTENT_LENGTH]
            
            # Get predictions
            predictions = self.classifier(text)[0]
            
            # Process scores
            scores = []
            flagged_categories = []
            max_score = 0.0
            
            for pred in predictions:
                label = pred['label']
                score = pred['score']
                flagged = score > self.threshold
                
                scores.append({
                    'category': label,
                    'score': round(score, 4),
                    'flagged': flagged
                })
                
                if flagged:
                    flagged_categories.append(label)
                
                max_score = max(max_score, score)
            
            # Determine action and severity
            action = self._determine_action(max_score, flagged_categories)
            severity = self._determine_severity(max_score)
            
            return {
                'scores': scores,
                'flagged_categories': flagged_categories,
                'action': action,
                'severity': severity,
                'confidence': round(max_score, 4)
            }
            
        except Exception as e:
            logger.error(f"Text moderation error: {e}")
            raise
    
    def moderate_batch(self, texts: List[str]) -> List[Dict]:
        """Moderate multiple texts efficiently"""
        try:
            # Truncate texts
            truncated_texts = [
                text[:settings.MAX_CONTENT_LENGTH] 
                for text in texts
            ]
            
            # Batch inference
            batch_predictions = self.classifier(
                truncated_texts,
                batch_size=settings.BATCH_SIZE
            )
            
            results = []
            for predictions in batch_predictions:
                result = self._process_predictions(predictions)
                results.append(result)
            
            return results
            
        except Exception as e:
            logger.error(f"Batch moderation error: {e}")
            raise
    
    def _process_predictions(self, predictions: List[Dict]) -> Dict:
        """Process raw predictions into structured result"""
        scores = []
        flagged_categories = []
        max_score = 0.0
        
        for pred in predictions:
            label = pred['label']
            score = pred['score']
            flagged = score > self.threshold
            
            scores.append({
                'category': label,
                'score': round(score, 4),
                'flagged': flagged
            })
            
            if flagged:
                flagged_categories.append(label)
            
            max_score = max(max_score, score)
        
        return {
            'scores': scores,
            'flagged_categories': flagged_categories,
            'action': self._determine_action(max_score, flagged_categories),
            'severity': self._determine_severity(max_score),
            'confidence': round(max_score, 4)
        }
    
    def _determine_action(self, score: float, flagged_categories: List[str]) -> str:
        """Determine moderation action based on score"""
        if score >= 0.9:
            return "reject"
        elif score >= 0.7:
            return "review"
        elif score >= 0.5:
            return "flag"
        else:
            return "approve"
    
    def _determine_severity(self, score: float) -> str:
        """Determine severity level"""
        if score >= 0.9:
            return "critical"
        elif score >= 0.7:
            return "high"
        elif score >= 0.5:
            return "medium"
        else:
            return "low"
    
    def get_categories(self) -> List[str]:
        """Get list of moderation categories"""
        return [
            "toxic",
            "severe_toxic",
            "obscene",
            "threat",
            "insult",
            "identity_hate"
        ]
    
    def health_check(self) -> bool:
        """Check if model is loaded and working"""
        try:
            test_text = "This is a test."
            result = self.moderate(test_text)
            return 'scores' in result
        except Exception as e:
            logger.error(f"Model health check failed: {e}")
            return False

# Global text moderator instance (lazy loaded)
_text_moderator = None

def get_text_moderator() -> TextModerator:
    """Get or create text moderator instance"""
    global _text_moderator
    if _text_moderator is None:
        _text_moderator = TextModerator()
    return _text_moderator