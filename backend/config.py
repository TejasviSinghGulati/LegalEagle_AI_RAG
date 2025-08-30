"""
Optimized configuration for LegalEagle AI
Tuned for better performance and reliability
"""
import os
from dotenv import load_dotenv

load_dotenv()

# Ollama Configuration
OLLAMA_BASE_URL = "http://localhost:11434"
OLLAMA_MODEL = "llama3.2:3b"
OLLAMA_TIMEOUT = 180  # 3 minutes for complex queries
OLLAMA_TEMPERATURE = 0.1  # Keep responses consistent
OLLAMA_MAX_TOKENS = 800   # Shorter, focused responses

# Embedding and Reranking Models
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"

# Vector Database Settings
CHROMA_PERSIST_DIR = "./data/chroma_db"
COLLECTION_NAME = "ipc_sections"

# Search Configuration
TOP_K_RETRIEVAL = 8   # Reduced for faster processing
TOP_K_RERANK = 3      # Focused results
CHUNK_SIZE = 400      # Smaller chunks for better precision
CHUNK_OVERLAP = 50

# BM25 Parameters (optimized values)
BM25_K1 = 1.2
BM25_B = 0.75

# Flask Server Settings
FLASK_PORT = 5000
FLASK_DEBUG = True

# File Paths
RAW_DATA_PATH = "./data/raw/"
PROCESSED_DATA_PATH = "./data/processed/"
IPC_JSON_PATH = "./data/processed/ipc_structured.json"

# Performance Settings
API_RATE_LIMIT = 0.05  # Minimal delay for local models
ENABLE_TELEMETRY = False  # Disable ChromaDB telemetry

# Logging Configuration
LOG_LEVEL = "INFO"
LOG_FILE = "legaleeagle.log"

# Environment Variables (optional overrides)
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", OLLAMA_BASE_URL)
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", OLLAMA_MODEL)
FLASK_PORT = int(os.getenv("FLASK_PORT", FLASK_PORT))
FLASK_DEBUG = os.getenv("FLASK_DEBUG", "true").lower() == "true"