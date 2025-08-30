#!/usr/bin/env python3
"""
Clean startup script for LegalEagle AI
Handles environment setup and reduces noise in logs
"""

import os
import sys
import warnings
from pathlib import Path

# Set environment variables before importing other modules
os.environ['TOKENIZERS_PARALLELISM'] = 'false'
os.environ['ANONYMIZED_TELEMETRY'] = 'false'

# Suppress specific warnings
warnings.filterwarnings('ignore', category=FutureWarning)
warnings.filterwarnings('ignore', message='.*telemetry.*')

def setup_environment():
    """Configure environment for optimal performance"""
    
    # Ensure data directories exist
    data_dirs = ['./data/raw', './data/processed', './data/chroma_db']
    for dir_path in data_dirs:
        Path(dir_path).mkdir(parents=True, exist_ok=True)
    
    # Check if Ollama is running
    import requests
    try:
        response = requests.get('http://localhost:11434/api/tags', timeout=5)
        if response.status_code != 200:
            print("⚠️  Ollama doesn't seem to be running. Start it with: ollama serve")
            return False
    except requests.exceptions.RequestException:
        print("⚠️  Cannot connect to Ollama. Make sure it's running: ollama serve")
        return False
    
    return True

def main():
    """Main entry point"""
    print("🦅 Starting LegalEagle AI...")
    
    if not setup_environment():
        sys.exit(1)
    
    # Import and run the app after environment setup
    from app import app, init_app
    import config
    
    init_app()
    
    print(f"🚀 Server starting on http://localhost:{config.FLASK_PORT}")
    print("📖 Access the web interface by opening that URL in your browser")
    
    try:
        app.run(
            debug=config.FLASK_DEBUG,
            host='0.0.0.0',
            port=config.FLASK_PORT,
            use_reloader=False  # Disable reloader to prevent double startup
        )
    except KeyboardInterrupt:
        print("\n👋 Shutting down LegalEagle AI...")
    except Exception as e:
        print(f"❌ Server failed to start: {e}")
        sys.exit(1)

if __name__ == '__main__':
    main()