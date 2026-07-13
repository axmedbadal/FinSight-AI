"""
Configuration settings for FinSight AI
"""

import os
from typing import Optional

class Settings:
    """Application settings"""
    
    # Application settings
    APP_NAME: str = "FinSight AI"
    VERSION: str = "1.0.0"
    DEBUG: bool = False
    
    # Database settings
    DATABASE_URL: Optional[str] = os.getenv("DATABASE_URL")
    
    # API settings
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str = os.getenv("SECRET_KEY", "your-secret-key-here")
    
    # Model settings
    MODEL_PATH: str = "./models/"
    DATA_PATH: str = "./data/"
    
    # Logging settings
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_DIR: str = "./logs/"

settings = Settings()