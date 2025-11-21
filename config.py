import os
from typing import Optional
from pydantic import Field, SecretStr, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    """
    Application configuration loaded from environment variables.
    """
    # Solana Configuration
    SOLANA_RPC_URL: str = Field(..., description="Solana RPC Endpoint URL")
    PRIVATE_KEY: SecretStr = Field(..., description="Wallet Private Key (Base58 encoded)")
    
    # Jito Configuration
    JITO_BLOCK_ENGINE_URL: str = Field(
        default="https://mainnet.block-engine.jito.wtf/api/v1/bundles", 
        description="Jito Block Engine URL"
    )
    JITO_TIP_ACCOUNTS: list[str] = Field(
        default=[
            "96gYZGLnJYVFmbjzopPSU6QiEV5fGqZNyN9nmNhvrZU5",
            "HFqU5x63VTqvQss8hp11i4wVV8bD44PvwucfZ2bU7gRe",
            "Cw8CFyM9FkoMi7K7Crf6HNQqf4uEMzpKw6QNghXLvLkY",
            "ADaUMid9yfUytqMBgopwjb2DTLSokTSzL1zt6iGPaS49",
            "DfXygSm4jCyNCybVYYK6DwvWqjKkf8tVG7wjFQmyoUE1"
        ],
        description="List of Jito Tip Accounts"
    )
    JITO_TIP_ACCOUNT: str = Field(
        default="96gYZGLnJYVFmbjzopPSU6QiEV5fGqZNyN9nmNhvrZU5", # Default Jito Tip Account (Legacy)
        description="Account to send Jito tips to"
    )
    
    # Trading Configuration
    MIN_PROFIT_SOL: float = Field(default=0.001, description="Minimum profit in SOL to execute a trade")
    MAX_TIP_LAMPORTS: int = Field(default=1000, description="Maximum tip in lamports to pay for a bundle")
    JITO_TIP_LAMPORTS: int = Field(default=1000, description="Tip amount in lamports for Jito Bundles")
    
    # Project Config
    LOG_LEVEL: str = Field(default="INFO", description="Logging level")
    SHADOW_MODE: bool = Field(default=True, description="Enable Shadow Mode (Forward Testing)")
    
    TARGET_TOKENS: dict = Field(
        default={
            "USDC": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
            "BONK": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
            "RAY": "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R",
            "JUP": "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
        },
        description="Target tokens for arbitrage"
    )

    model_config = SettingsConfigDict(env_file='.env', env_file_encoding='utf-8', extra='ignore')

# Global settings instance
try:
    settings = Settings()
except Exception as e:
    # This allows importing config even if .env is missing during initial setup, 
    # but will fail at runtime if critical vars are missing.
    print(f"Warning: Could not load settings from .env: {e}")
    settings = None
