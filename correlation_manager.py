#!/usr/bin/env python3
"""
Correlation Manager
===================

Tracks and analyzes price correlations between multiple assets.
Used to prevent over-allocation to highly correlated positions
and to ensure portfolio diversification.

Author: FinSight AI
Date: 2026-05-17
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


class CorrelationManager:
    """
    Manages and calculates cross-asset correlations.
    """
    
    def __init__(self, 
                 window: int = 30, 
                 data_dir: str = "data"):
        """
        Initialize the correlation manager.
        
        Args:
            window: Rolling window for correlation calculation
            data_dir: Directory for data storage
        """
        self.window = window
        self.data_dir = Path(data_dir)
        self.correlation_matrix = None
        self.last_update = None
        self.logger = logging.getLogger('correlation_manager')
        
    def calculate_correlations(self, price_data: dict[str, pd.Series]) -> pd.DataFrame:
        """
        Calculate the correlation matrix for a dictionary of price series.
        
        Args:
            price_data: Dict mapping symbol to Series of closing prices
            
        Returns:
            DataFrame containing the correlation matrix
        """
        if not price_data:
            return pd.DataFrame()
            
        # Combine series into a single DataFrame
        combined_df = pd.DataFrame(price_data)
        
        # Calculate log returns
        returns_df = np.log(combined_df / combined_df.shift(1)).dropna()
        
        if returns_df.empty:
            return pd.DataFrame()
            
        # Calculate rolling correlation (latest window)
        self.correlation_matrix = returns_df.tail(self.window).corr()
        # Replace NaN correlations with 0 to prevent silent trade blocking
        nan_count = self.correlation_matrix.isna().sum().sum()
        if nan_count > 0:
            logger.warning(f"Found {nan_count} NaN correlations (likely zero-variance series), replacing with 0")
            self.correlation_matrix = self.correlation_matrix.fillna(0)
        self.last_update = datetime.now()
        
        return self.correlation_matrix

    def get_highly_correlated_pairs(self, threshold: float = 0.8) -> list[tuple[str, str, float]]:
        """
        Identify pairs of assets with correlation higher than the threshold.
        """
        if self.correlation_matrix is None:
            return []
            
        pairs = []
        cols = self.correlation_matrix.columns
        for i in range(len(cols)):
            for j in range(i + 1, len(cols)):
                corr = self.correlation_matrix.iloc[i, j]
                if abs(corr) >= threshold:
                    pairs.append((cols[i], cols[j], corr))
                    
        return sorted(pairs, key=lambda x: abs(x[2]), reverse=True)

    def get_asset_correlation_score(self, symbol: str, portfolio_symbols: list[str]) -> float:
        """
        Calculate an average correlation score for an asset relative to a portfolio.
        Used to penalize signals for assets that add redundant risk.
        """
        if self.correlation_matrix is None or symbol not in self.correlation_matrix.index:
            return 0.0
            
        other_symbols = [s for s in portfolio_symbols if s in self.correlation_matrix.index and s != symbol]
        
        if not other_symbols:
            return 0.0
            
        # Average correlation with existing portfolio
        avg_corr = self.correlation_matrix.loc[symbol, other_symbols].mean()
        return avg_corr

    def filter_signals_by_correlation(self, 
                                    signals: list[dict[str, Any]], 
                                    max_correlation: float = 0.8) -> list[dict[str, Any]]:
        """
        Filter out signals for assets that are too highly correlated with each other.
        Prioritizes signals with higher confidence.
        """
        if not signals:
            return []
            
        # Sort by confidence descending
        sorted_signals = sorted(signals, key=lambda x: x.get('confidence', 0), reverse=True)
        
        accepted_signals = []
        accepted_symbols = []
        
        for signal in sorted_signals:
            symbol = signal.get('symbol')
            if not symbol:
                continue
                
            # Check correlation with already accepted signals
            if not accepted_symbols:
                accepted_signals.append(signal)
                accepted_symbols.append(symbol)
                continue
                
            corr_score = self.get_asset_correlation_score(symbol, accepted_symbols)
            
            if abs(corr_score) < max_correlation:
                accepted_signals.append(signal)
                accepted_symbols.append(symbol)
            else:
                self.logger.info(f"Filtering signal for {symbol} due to high correlation ({corr_score:.2f}) with portfolio")
                
        return accepted_signals

if __name__ == "__main__":
    # Quick test
    logging.basicConfig(level=logging.INFO)
    mgr = CorrelationManager()
    
    # Mock data
    dates = pd.date_range('2023-01-01', periods=100)
    data = {
        'BTC': pd.Series(np.random.normal(1.001, 0.02, 100).cumprod() * 30000, index=dates),
        'ETH': pd.Series(np.random.normal(1.001, 0.02, 100).cumprod() * 2000, index=dates),
        'XRP': pd.Series(np.random.normal(1.0, 0.05, 100).cumprod() * 0.5, index=dates)
    }
    
    matrix = mgr.calculate_correlations(data)
    print("Correlation Matrix:")
    print(matrix)
    
    pairs = mgr.get_highly_correlated_pairs(0.5)
    print("\nCorrelated Pairs (>0.5):")
    for p in pairs:
        print(f"{p[0]} - {p[1]}: {p[2]:.2f}")
