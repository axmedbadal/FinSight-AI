"""
FinSight AI - Main Application Entry Point
"""

from core.config import settings
from agents.analysis_agent import AnalysisAgent
from agents.prediction_agent import PredictionAgent
from agents.recommendation_agent import RecommendationAgent

def main():
    """Main application entry point"""
    print("Starting FinSight AI Application...")
    
    # Initialize agents
    analysis_agent = AnalysisAgent()
    prediction_agent = PredictionAgent()
    recommendation_agent = RecommendationAgent()
    
    print("All agents initialized successfully!")

if __name__ == "__main__":
    main()