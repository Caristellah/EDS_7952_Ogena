import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    WTF_CSRF_TIME_LIMIT = 3600

    
    PROJECT_TITLE = "NPK Synergy Ratios in Crop Recommendation Data"
    TOPIC_ID = "AGR-03"
    TOPIC_PROBLEM = "Examine nitrogen, phosphorus and potassium patterns across documented crop classes."

    @staticmethod
    def validate():
        if not Config.SECRET_KEY:
            raise RuntimeError(
                "SECRET_KEY is not set. Copy .env.example to .env and set a random value."
            )