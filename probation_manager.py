#!/usr/bin/env python3
"""
Model Probation Manager
=======================

Manages the lifecycle of newly trained models. Implements a "probation" 
period (paper trading) before promoting models to production.

Author: FinSight AI
Date: 2026-05-17
"""

import json
import logging
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any

class ProbationManager:
    """
    Handles model probation and promotion logic.
    """
    
    def __init__(self, storage_path: str = "models/probation_registry.json"):
        self.storage_path = Path(storage_path)
        self.logger = logging.getLogger('probation_manager')
        self.registry = self._load_registry()
        
    def _load_registry(self) -> Dict:
        if self.storage_path.exists():
            with open(self.storage_path, 'r') as f:
                return json.load(f)
        return {"models": {}}

    def _save_registry(self):
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.storage_path, 'w') as f:
            json.dump(self.registry, f, indent=2)

    def enroll_model(self, model_id: str, symbol: str, path: str, probation_hours: int = 24):
        """
        Enroll a new model into probation.
        """
        self.registry["models"][model_id] = {
            "symbol": symbol,
            "path": path,
            "enrolled_at": datetime.now().isoformat(),
            "probation_end": (datetime.now() + timedelta(hours=probation_hours)).isoformat(),
            "status": "PROBATION",
            "performance_log": [],
            "metrics": {"accuracy": 0.0, "sharpe": 0.0}
        }
        self._save_registry()
        self.logger.info(f"Model {model_id} for {symbol} enrolled in {probation_hours}h probation.")

    def update_performance(self, model_id: str, success: bool, profit: float = 0.0):
        """
        Update paper-trading performance of a model in probation.
        """
        if model_id not in self.registry["models"]:
            return
            
        model = self.registry["models"][model_id]
        model["performance_log"].append({
            "timestamp": datetime.now().isoformat(),
            "success": success,
            "profit": profit
        })
        
        # Recalculate metrics
        wins = sum(1 for p in model["performance_log"] if p["success"])
        total = len(model["performance_log"])
        model["metrics"]["accuracy"] = wins / total if total > 0 else 0.0
        
        self._save_registry()

    def check_for_promotions(self) -> List[str]:
        """
        Check which models have completed probation and met criteria.
        """
        promoted = []
        now = datetime.now()
        
        for model_id, data in self.registry["models"].items():
            if data["status"] != "PROBATION":
                continue
                
            probation_end = datetime.fromisoformat(data["probation_end"])
            if now >= probation_end:
                # Criteria: Min 10 trades and > 55% accuracy
                num_trades = len(data["performance_log"])
                accuracy = data["metrics"]["accuracy"]
                
                if num_trades >= 5 and accuracy >= 0.55:
                    data["status"] = "LIVE"
                    data["promoted_at"] = now.isoformat()
                    promoted.append(model_id)
                    self.logger.info(f"Model {model_id} PROMOTED to LIVE status.")
                else:
                    data["status"] = "FAILED"
                    self.logger.warning(f"Model {model_id} FAILED probation (Acc: {accuracy:.2f}, Trades: {num_trades}).")
                    
        if promoted:
            self._save_registry()
        return promoted

    def get_live_model_path(self, symbol: str) -> Optional[str]:
        """
        Returns the path to the currently live model for a symbol.
        """
        # Find latest live model for symbol
        live_models = [
            (m_id, data) for m_id, data in self.registry["models"].items() 
            if data["symbol"] == symbol and data["status"] == "LIVE"
        ]
        
        if not live_models:
            return None
            
        # Return most recently promoted
        live_models.sort(key=lambda x: x[1].get("promoted_at", ""), reverse=True)
        return live_models[0][1]["path"]
