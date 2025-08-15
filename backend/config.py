"""
Config settings for LegalEagle AI
Using Ollama locally since I don't want to pay for APIs
"""
import os
from dotenv import load_dotenv

load_dotenv()

# Ollama setup - running locally, no API keys needed
OLLAMA_BASE_URL = "http://localhost:11434"
OLLAMA_MODEL = "llama3.2:3b"  

# Models for embeddings and reranking
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"

# Vector database settings
CHROMA_PERSIST_DIR = "./data/chroma_db"
COLLECTION_NAME = "ipc_sections"

# How many results to get/rerank
TOP_K_RETRIEVAL = 10
TOP_K_RERANK = 5
CHUNK_SIZE = 500
CHUNK_OVERLAP = 50

# BM25 parameters (found these work well)
BM25_K1 = 1.2
BM25_B = 0.75

# Flask server settings
FLASK_PORT = 5000
FLASK_DEBUG = True

# File paths
RAW_DATA_PATH = "./data/raw/"
PROCESSED_DATA_PATH = "./data/processed/"
IPC_JSON_PATH = "./data/processed/ipc_structured.json"

# API rate limiting - local models are fast so this can be low
API_RATE_LIMIT = 0.1

# Logging
LOG_LEVEL = "INFO"
LOG_FILE = "legaleeagle.log"

# Ollama specific stuff
OLLAMA_TIMEOUT = 60  # Sometimes takes a while locally
OLLAMA_TEMPERATURE = 0.1  # Keep legal responses consistent
OLLAMA_MAX_TOKENS = 1000