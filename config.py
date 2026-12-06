import os
from dotenv import load_dotenv

load_dotenv()
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
os.makedirs(INSTANCE_DIR, exist_ok=True)


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")
    SQLALCHEMY_DATABASE_URI = "sqlite:///" + os.path.join(INSTANCE_DIR, "users.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    WTF_CSRF_TIME_LIMIT = 3600

    # Project identity (edit once Topic ID is confirmed)
    PROJECT_TITLE = "Engineering Data Analytics Web Application"
    TOPIC_ID = "XXX-00"
    TOPIC_PROBLEM = "Describe the engineering problem here."

    @staticmethod
    def validate():
        if not Config.SECRET_KEY:
            raise RuntimeError(
                "SECRET_KEY is not set. Copy .env.example to .env and set a random value."
            )