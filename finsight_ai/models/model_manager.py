"""
Model training and management utilities
"""

import os
import pickle
import glob
from typing import Dict, Any, Optional


class ModelManager:
    """Manager for AI models"""

    def __init__(self, model_path: str = "./models/"):
        self.model_path = model_path
        os.makedirs(model_path, exist_ok=True)

    def load_model(self, model_name: str) -> Optional[Any]:
        """Load a trained model from disk"""
        path = os.path.join(self.model_path, model_name)
        if not os.path.exists(path):
            alt_path = path if path.endswith('.pkl') else path + '.pkl'
            if not os.path.exists(alt_path):
                return None
            path = alt_path
        try:
            with open(path, 'rb') as f:
                return pickle.load(f)
        except Exception as e:
            raise RuntimeError(f"Failed to load model '{model_name}': {e}")

    def save_model(self, model: Any, model_name: str) -> bool:
        """Save a trained model to disk"""
        path = model_name if os.path.isabs(model_name) or '/' in model_name or '\\' in model_name else os.path.join(self.model_path, model_name)
        if not path.endswith('.pkl'):
            path += '.pkl'
        try:
            os.makedirs(os.path.dirname(path) if os.path.dirname(path) else '.', exist_ok=True)
            with open(path, 'wb') as f:
                pickle.dump(model, f)
            return True
        except Exception as e:
            raise RuntimeError(f"Failed to save model '{model_name}': {e}")

    def list_models(self) -> Dict[str, Any]:
        """List all available models"""
        models = {}
        for ext in ('*.pkl', '*.pt', '*.pth', '*.h5', '*.joblib'):
            for fpath in glob.glob(os.path.join(self.model_path, ext)):
                name = os.path.basename(fpath)
                size_kb = round(os.path.getsize(fpath) / 1024, 1)
                models[name] = {
                    'path': fpath,
                    'size_kb': size_kb,
                    'extension': os.path.splitext(name)[1]
                }
        return models

    def evaluate_model(self, model_name: str, test_data: Any) -> Dict[str, Any]:
        """Evaluate model performance on test data"""
        model = self.load_model(model_name)
        if model is None:
            return {"error": f"Model '{model_name}' not found", "status": "error"}

        return {
            "model_name": model_name,
            "status": "evaluated",
            "note": "Evaluation requires model-specific scoring logic. Model loaded successfully.",
            "model_type": type(model).__name__
        }
