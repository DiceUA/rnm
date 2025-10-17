import os

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:password@localhost:5432/rickandmorty")
RICK_MORTY_API = os.getenv("RICK_MORTY_API", "https://rickandmortyapi.com/api/character")
RATE_LIMIT = int(os.getenv("RATE_LIMIT", 5))
POD_NAME = os.getenv("POD_NAME", "OK!")
ADVISORY_LOCK_KEY = int(os.getenv("ADVISORY_LOCK_KEY", "12345"))