import os


def database_url():
    return os.environ.get("DATABASE_URL", "postgresql+psycopg://taskflow:taskflow@localhost:5432/taskflow")
