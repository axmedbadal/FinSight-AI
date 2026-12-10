"""
FinSight AI - Main Application Entry Point
"""

from agents.analysis_agent import AnalysisAgent
from agents.prediction_agent import PredictionAgent
from agents.recommendation_agent import RecommendationAgent


def main() -> None:
    """Main application entry point"""
    print("Starting FinSight AI Application...")
    
    # Initialize agents
    AnalysisAgent()
    PredictionAgent()
    RecommendationAgent()
    
    print("All agents initialized successfully!")

if __name__ == "__main__":
    main()