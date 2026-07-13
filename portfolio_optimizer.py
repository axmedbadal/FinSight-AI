#!/usr/bin/env python3
"""
Portfolio Optimizer (Markowitz Efficient Frontier)
=================================================

Calculates optimal asset allocations using Modern Portfolio Theory.
Provides data for the Risk Frontier visualization.

Author: FinSight AI
Date: 2026-05-17
"""

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from typing import Dict, List, Tuple, Optional, Any

class PortfolioOptimizer:
    """
    Implements Markowitz Mean-Variance Optimization.
    """
    
    def __init__(self, risk_free_rate: float = 0.02):
        self.risk_free_rate = risk_free_rate
        
    def calculate_metrics(self, weights: np.array, returns: pd.DataFrame) -> Tuple[float, float, float]:
        """
        Calculate portfolio return, volatility, and Sharpe ratio.
        """
        port_return = np.sum(returns.mean() * weights) * 252
        port_vol = np.sqrt(np.dot(weights.T, np.dot(returns.cov() * 252, weights)))
        sharpe = (port_return - self.risk_free_rate) / port_vol if port_vol != 0 else 0
        return port_return, port_vol, sharpe

    def get_efficient_frontier(self, returns: pd.DataFrame, num_portfolios: int = 100) -> List[Dict[str, float]]:
        """
        Generate points for the Efficient Frontier visualization.
        """
        num_assets = len(returns.columns)
        results = []
        
        # 1. Random portfolios for the "cloud"
        for _ in range(num_portfolios):
            weights = np.random.random(num_assets)
            weights /= np.sum(weights)
            ret, vol, sharpe = self.calculate_metrics(weights, returns)
            results.append({
                'return': float(ret),
                'volatility': float(vol),
                'sharpe': float(sharpe),
                'weights': weights.tolist()
            })
            
        return results

    def optimize_sharpe(self, returns: pd.DataFrame) -> Dict[str, Any]:
        """
        Find the Tangency Portfolio (Maximum Sharpe Ratio).
        """
        num_assets = len(returns.columns)
        args = (returns)
        
        def neg_sharpe(weights, returns):
            return -self.calculate_metrics(weights, returns)[2]
            
        constraints = ({'type': 'eq', 'fun': lambda x: np.sum(x) - 1})
        bounds = tuple((0, 1) for _ in range(num_assets))
        
        result = minimize(neg_sharpe, num_assets * [1./num_assets], 
                          args=args, method='SLSQP', bounds=bounds, constraints=constraints)
        
        if not result.success:
            return None
            
        ret, vol, sharpe = self.calculate_metrics(result.x, returns)
        return {
            'weights': dict(zip(returns.columns, result.x)),
            'return': ret,
            'volatility': vol,
            'sharpe': sharpe
        }

    def optimize_min_volatility(self, returns: pd.DataFrame) -> Dict[str, Any]:
        """
        Find the Minimum Variance Portfolio.
        """
        num_assets = len(returns.columns)
        args = (returns)
        
        def portfolio_vol(weights, returns):
            return self.calculate_metrics(weights, returns)[1]
            
        constraints = ({'type': 'eq', 'fun': lambda x: np.sum(x) - 1})
        bounds = tuple((0, 1) for _ in range(num_assets))
        
        result = minimize(portfolio_vol, num_assets * [1./num_assets], 
                          args=args, method='SLSQP', bounds=bounds, constraints=constraints)
        
        if not result.success:
            return None
            
        ret, vol, sharpe = self.calculate_metrics(result.x, returns)
        return {
            'weights': dict(zip(returns.columns, result.x)),
            'return': ret,
            'volatility': vol,
            'sharpe': sharpe
        }
