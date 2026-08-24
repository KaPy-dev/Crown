import os

os.environ.setdefault("EMBEDDING_PROVIDER", "stub")
os.environ.setdefault("EMBEDDING_DIM", "384")
os.environ.setdefault("LLM_PROVIDER", "stub")
os.environ.setdefault("POSTGRES_HOST", "localhost")
os.environ.setdefault("STORAGE_DIR", "/tmp/tender-rag-test")
