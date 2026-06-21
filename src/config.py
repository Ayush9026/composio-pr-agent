import os
import logging
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Setup logging
LOG_LEVEL_STR = os.getenv("LOG_LEVEL", "INFO").upper()
LOG_LEVEL = getattr(logging, LOG_LEVEL_STR, logging.INFO)

logging.basicConfig(
    level=LOG_LEVEL,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger("PR_Agent_Config")

class Config:
    COMPOSIO_API_KEY = os.getenv("COMPOSIO_API_KEY")
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
    SLACK_CHANNEL = os.getenv("SLACK_CHANNEL")

    @classmethod
    def validate(cls):
        """
        Validates that all required environment variables are present.
        Raises ValueError if any are missing.
        """
        missing_vars = []
        if not cls.COMPOSIO_API_KEY or cls.COMPOSIO_API_KEY == "your_composio_api_key_here":
            missing_vars.append("COMPOSIO_API_KEY")
        if not cls.GEMINI_API_KEY or cls.GEMINI_API_KEY == "your_gemini_api_key_here":
            missing_vars.append("GEMINI_API_KEY")
        if not cls.SLACK_CHANNEL or cls.SLACK_CHANNEL == "your_slack_channel_id_or_name_here":
            missing_vars.append("SLACK_CHANNEL")

        if missing_vars:
            logger.error(f"Missing required environment variables: {', '.join(missing_vars)}")
            raise ValueError(f"Missing configuration: {', '.join(missing_vars)}. Please check your .env file.")
        
        logger.info("Configuration validated successfully.")
