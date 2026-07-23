#!/usr/bin/env python3
"""
Market Regime Detector
======================

A sophisticated market regime detection system using Hidden Markov Models (HMM).
Identifies the current state of the market (Bull, Bear, Sideways, Volatile)
by analyzing price returns and volatility distributions.

Author: FinSight AI
Date: 2026-05-17
"""

import numpy as np
import pandas as pd
import logging
import pickle
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any, Union
from enum import Enum
from datetime import datetime
import warnings
from sklearn.preprocessing import StandardScaler

# Suppress HMM warnings
warnings.filterwarnings('ignore', category=UserWarning)

try:
    from hmmlearn.hmm import GaussianHMM
except ImportError:
    logging.error("hmmlearn not installed. Please install with 'pip install hmmlearn'")

class MarketRegime(Enum):
    """Enumeration for market regimes."""
    TRENDING_UP = "TRENDING_UP"
    TRENDING_DOWN = "TRENDING_DOWN"
    SIDEWAYS = "SIDEWAYS"
    VOLATILE = "VOLATILE"
    UNKNOWN = "UNKNOWN"

class RegimeDetector:
    """
    Detects market regimes using Hidden Markov Models.
    """
    
    def __init__(self, 
                 n_states: int = 4, 
                 model_path: Optional[str] = "models/regime_hmm.pkl",
                 data_dir: str = "data"):
        """
        Initialize the regime detector.
        
        Args:
            n_states: Number of hidden states for the HMM
            model_path: Path to save/load the trained model
            data_dir: Directory for data storage
        """
        self.n_states = n_states
        self.model_path = Path(model_path) if model_path else None
        self.data_dir = Path(data_dir)
        self.model = None
        self.state_mapping = {}  # Maps hidden state index to MarketRegime
        self.scaler = StandardScaler()
        self._scaler_fitted = False
        self.logger = logging.getLogger('regime_detector')
        
        # Ensure directories exist
        if self.model_path is not None:
            try:
                self.model_path.parent.mkdir(parents=True, exist_ok=True)
            except AttributeError:
                self.logger.warning("Invalid model_path, disabling model persistence")
                self.model_path = None
        
        self._load_model()

    def _load_model(self):
        """Load the model from disk if it exists."""
        if self.model_path and self.model_path.exists():
            try:
                with open(self.model_path, 'rb') as f:
                    data = pickle.load(f)
                    self.model = data.get('model')
                    self.state_mapping = data.get('state_mapping', {})
                    saved_scaler = data.get('scaler')
                    if saved_scaler is not None:
                        self.scaler = saved_scaler
                        self._scaler_fitted = True
                self.logger.info(f"Loaded regime model from {self.model_path}")
            except Exception as e:
                self.logger.error(f"Error loading model: {e}")

    def _save_model(self):
        """Save the model to disk."""
        if self.model_path is not None:
            try:
                with open(self.model_path, 'wb') as f:
                    pickle.dump({
                        'model': self.model,
                        'state_mapping': self.state_mapping,
                        'scaler': self.scaler if self._scaler_fitted else None,
                        'n_states': self.n_states,
                        'timestamp': datetime.now()
                    }, f)
                self.logger.info(f"Saved regime model to {self.model_path}")
            except Exception as e:
                self.logger.error(f"Error saving model: {e}")

    def prepare_features(self, df: pd.DataFrame, fit_scaler: bool = False) -> np.ndarray:
        """
        Prepare features for HMM training/prediction.
        Uses log-returns and rolling volatility with scaling.
        """
        if 'close' not in df.columns:
            raise ValueError("DataFrame must contain 'close' column")
            
        # Calculate log returns
        log_return = np.log(df['close'] / df['close'].shift(1))
        
        # Calculate volatility (rolling std of log returns)
        volatility = log_return.rolling(window=20).std()
        
        features_df = pd.DataFrame({'log_return': log_return, 'volatility': volatility})
        
        # Drop NaN and Inf values
        features_df = features_df.replace([np.inf, -np.inf], np.nan).dropna()
        
        if len(features_df) < 10:
            self.logger.warning("Insufficient features after cleaning: %d rows", len(features_df))
            return np.empty((0, 2))
        
        values = features_df.values.astype(np.float64)
        
        # Feature scaling
        if fit_scaler:
            values = self.scaler.fit_transform(values)
            self._scaler_fitted = True
        elif self._scaler_fitted:
            values = self.scaler.transform(values)
        
        return values

    def train(self, df: pd.DataFrame):
        """
        Train the HMM on historical data.
        """
        self.logger.info(f"Training HMM regime detector with {len(df)} data points...")
        
        X = self.prepare_features(df, fit_scaler=True)
        
        if len(X) < 10:
            self.logger.error("Insufficient data to train HMM after feature cleaning")
            self.model = None
            return
        
        # Initialize and fit Gaussian HMM
        self.model = GaussianHMM(
            n_components=self.n_states, 
            covariance_type="diag", 
            n_iter=1000,
            random_state=42
        )
        self.model.fit(X)
        
        # Inspect and log transition matrix
        transmat = self.model.transmat_
        self.logger.info("HMM transition matrix:\n%s", np.array2string(transmat, precision=3))
        # Check for degenerate transitions (self-loop probability > 0.99)
        for i in range(self.n_states):
            if transmat[i, i] > 0.99:
                self.logger.warning("State %s has near-absorbing self-loop (%.4f) — possible degeneracy", i, transmat[i, i])
        
        # Map hidden states to human-readable regimes
        self._map_states(X)
        
        self._save_model()
        self.logger.info("Training completed and states mapped.")

    def _map_states(self, X: np.ndarray):
        """
        Interpret HMM states based on their mean returns and volatility.
        """
        states = self.model.predict(X)
        means = self.model.means_
        covars = self.model.covars_
        
        # Calculate average volatility for each state (diagonal elements of covariance matrix)
        # For covariance_type="full", covars has shape (n_components, n_features, n_features)
        # Feature 0 is log_return, Feature 1 is volatility
        state_stats = []
        for i in range(self.n_states):
            mean_ret = means[i][0]
            # Average volatility feature value for this state
            avg_vol_feat = means[i][1]
            state_stats.append({
                'index': i,
                'mean_return': mean_ret,
                'avg_volatility': avg_vol_feat
            })
            
        # Sort states by mean return to identify Bull/Bear
        sorted_by_return = sorted(state_stats, key=lambda x: x['mean_return'])
        
        # Identify Bear (lowest return)
        bear_state = sorted_by_return[0]['index']
        # Identify Bull (highest return)
        bull_state = sorted_by_return[-1]['index']
        
        # Remaining states
        remaining = [s for s in state_stats if s['index'] not in [bear_state, bull_state]]
        
        # Sort remaining by volatility
        sorted_by_vol = sorted(remaining, key=lambda x: x['avg_volatility'])
        
        # Identify Sideways (lowest volatility of remaining)
        sideways_state = sorted_by_vol[0]['index'] if remaining else None
        # Identify Volatile (highest volatility of remaining)
        volatile_state = sorted_by_vol[-1]['index'] if len(remaining) > 1 else None
        
        # Map indices
        self.state_mapping = {
            bear_state: MarketRegime.TRENDING_DOWN,
            bull_state: MarketRegime.TRENDING_UP
        }
        
        if sideways_state is not None:
            self.state_mapping[sideways_state] = MarketRegime.SIDEWAYS
        if volatile_state is not None:
            self.state_mapping[volatile_state] = MarketRegime.VOLATILE
            
        # Fallback for any unmapped states
        for i in range(self.n_states):
            if i not in self.state_mapping:
                self.state_mapping[i] = MarketRegime.UNKNOWN

    def detect_regime(self, df: pd.DataFrame) -> MarketRegime:
        """
        Detect the current market regime for the latest data.
        """
        if self.model is None:
            self.logger.warning("Model not trained. Returning UNKNOWN.")
            return MarketRegime.UNKNOWN
            
        try:
            X = self.prepare_features(df)
            if len(X) == 0:
                return MarketRegime.UNKNOWN
                
            # Get the most recent state
            current_state_idx = self.model.predict(X)[-1]
            return self.state_mapping.get(current_state_idx, MarketRegime.UNKNOWN)
            
        except Exception as e:
            self.logger.error(f"Error detecting regime: {e}")
            return MarketRegime.UNKNOWN

    def get_regime_probabilities(self, df: pd.DataFrame) -> Dict[MarketRegime, float]:
        """
        Get probabilities for each regime.
        """
        if self.model is None:
            return {r: 0.0 for r in MarketRegime}
            
        try:
            X = self.prepare_features(df)
            if len(X) == 0:
                return {r: 0.0 for r in MarketRegime}
                
            probs = self.model.predict_proba(X)[-1]
            
            regime_probs = {}
            for i, prob in enumerate(probs):
                regime = self.state_mapping.get(i, MarketRegime.UNKNOWN)
                regime_probs[regime] = regime_probs.get(regime, 0.0) + prob
                
            return regime_probs
            
        except Exception as e:
            self.logger.error(f"Error getting regime probabilities: {e}")
            return {r: 0.0 for r in MarketRegime}

if __name__ == "__main__":
    # Quick demo/test
    logging.basicConfig(level=logging.INFO)
    detector = RegimeDetector(n_states=4)
    
    # Generate dummy data if no data exists
    try:
        # Try to load some real data if available
        data_file = list(Path("data/raw").glob("*.csv"))[0]
        df = pd.read_csv(data_file)
        df.columns = [c.lower() for c in df.columns]
        
        detector.train(df)
        current = detector.detect_regime(df)
        print(f"Current Regime: {current}")
        
        probs = detector.get_regime_probabilities(df)
        print(f"Probabilities: {probs}")
    except Exception as e:
        print(f"Demo failed: {e}")
