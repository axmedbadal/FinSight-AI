"""
Configuration settings for FinSight AI
"""

import os


class Settings:
    """Application settings"""
    
    # Application settings
    APP_NAME: str = "FinSight AI"
    VERSION: str = "1.0.0"
    DEBUG: bool = False
    
    # Database settings
    DATABASE_URL: str | None = os.getenv("DATABASE_URL")
    
    # API settings
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str = os.getenv("SECRET_KEY", "your-secret-key-here")
    
    # Model settings
    MODEL_PATH: str = "./models/"
    DATA_PATH: str = "./data/"
    
    # Logging settings
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_DIR: str = "./logs/"

    # Indicator thresholds (unified across council + agents, spec 2.2/2.4)
    RSI_OVERSOLD: float = 30.0
    RSI_OVERBOUGHT: float = 70.0
    RSI_OVERSOLD_SOFT: float = 35.0
    RSI_OVERBOUGHT_SOFT: float = 65.0
    BB_STD_DEV: float = 2.0
    ATR_PERIOD: int = 14

    # Regime / market regime constants (spec 2.2)
    REGIME_TRENDING_UP: str = "TRENDING_UP"
    REGIME_TRENDING_DOWN: str = "TRENDING_DOWN"
    REGIME_SIDEWAYS: str = "SIDEWAYS"
    REGIME_VOLATILE: str = "VOLATILE"


settings = Settings()