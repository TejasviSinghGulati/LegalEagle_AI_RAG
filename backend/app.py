"""Flask backend for LegalEagle AI with robust error handling."""

from __future__ import annotations

import json
import logging
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from flask import Flask, request, jsonify, send_from_directory, send_file
from flask_cors import CORS

import config
from rag_engine import initialize_rag_system, LegalRAGPipeline
from data_ingestion import ingest_ipc_data

logging.basicConfig(
    level=config.LOG_LEVEL,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(config.LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": "*"}})

# Global pipeline instance
rag_pipeline: Optional[LegalRAGPipeline] = None


def init_app() -> None:
    """Initialize the application and RAG system."""
    global rag_pipeline
    try:
        logger.info("Starting up the server...")
        rag_pipeline = initialize_rag_system()
        logger.info("All good! Server is ready")
    except Exception as e:
        logger.error(f"Startup failed: {e}")
        logger.error(traceback.format_exc())
        rag_pipeline = None


# Static file serving
@app.route('/')
def serve_index() -> Any:
    """Serve the main frontend page."""
    return send_file('../frontend/index.html')


@app.route('/<path:filename>')
def serve_static(filename: str) -> Any:
    """Serve static frontend files."""
    return send_from_directory('../frontend', filename)


# API endpoints
@app.route('/health', methods=['GET'])
def health_check() -> tuple[Dict[str, Any], int]:
    """Basic health check."""
    status = "healthy" if rag_pipeline else "not ready"
    return jsonify({
        "status": status,
        "service": "LegalEagle AI",
        "version": "1.0.0",
        "timestamp": datetime.now().isoformat(),
        "rag_system_ready": bool(rag_pipeline)
    }), 200


@app.route('/api/stats', methods=['GET'])
def get_stats() -> tuple[Dict[str, Any], int]:
    """Get system statistics."""
    try:
        chunks_file = Path(config.PROCESSED_DATA_PATH) / "ipc_chunks.json"
        sections_file = Path(config.PROCESSED_DATA_PATH) / "ipc_sections.json"
        
        stats = {
            "total_sections": 0,
            "total_chunks": 0,
            "status": "unknown"
        }
        
        if chunks_file.exists():
            with open(chunks_file, 'r', encoding='utf-8') as f:
                chunks = json.load(f)
                stats["total_chunks"] = len(chunks)
        
        if sections_file.exists():
            with open(sections_file, 'r', encoding='utf-8') as f:
                sections = json.load(f)
                stats["total_sections"] = len(sections)
        
        stats["status"] = "ready" if rag_pipeline else "loading"
        
        return jsonify({
            "success": True,
            "stats": stats
        }), 200
        
    except Exception as e:
        logger.error(f"Failed to get stats: {e}")
        return jsonify({
            "success": False,
            "error": "Couldn't load statistics"
        }), 500


@app.route('/api/query', methods=['POST'])
def process_query() -> tuple[Dict[str, Any], int]:
    """Process user queries."""
    try:
        if not rag_pipeline:
            return jsonify({
                "success": False,
                "error": "System still loading, please try again in a moment"
            }), 503
        
        data = request.get_json()
        if not data or 'question' not in data:
            return jsonify({
                "success": False,
                "error": "Please provide a question"
            }), 400
        
        question = data['question'].strip()
        if not question:
            return jsonify({
                "success": False,
                "error": "Question can't be empty"
            }), 400
        
        use_reranking = data.get('use_reranking', True)
        
        logger.info(f"Processing query: {question}")
        
        response = rag_pipeline.query(question, use_reranking=use_reranking)
        
        return jsonify({
            "success": True,
            "data": response,
            "timestamp": datetime.now().isoformat()
        }), 200
    
    except Exception as e:
        logger.error(f"Query failed: {e}")
        logger.error(traceback.format_exc())
        return jsonify({
            "success": False,
            "error": "Query processing failed. Please try again."
        }), 500


@app.route('/api/search', methods=['POST'])
def quick_search() -> tuple[Dict[str, Any], int]:
    """Quick search for autocomplete suggestions with safe error handling."""
    try:
        if not rag_pipeline:
            return jsonify({
                "success": False,
                "error": "System not ready"
            }), 503
        
        data = request.get_json()
        if not data or 'query' not in data:
            return jsonify({
                "success": False,
                "error": "Need a search query"
            }), 400
        
        query = data['query'].strip()
        search_type = data.get('search_type', 'hybrid')
        limit = min(max(data.get('limit', 5), 1), 10)  # Clamp between 1-10
        
        if len(query) < 2:
            return jsonify({
                "success": True,
                "results": []
            }), 200
        
        # Perform search based on type with error handling
        search_methods = {
            'semantic': rag_pipeline.search_engine.semantic_search,
            'keyword': rag_pipeline.search_engine.keyword_search,
            'hybrid': rag_pipeline.search_engine.hybrid_search
        }
        
        search_func = search_methods.get(search_type, search_methods['hybrid'])
        
        try:
            results = search_func(query, k=limit)
        except Exception as search_error:
            logger.error(f"Search method {search_type} failed: {search_error}")
            # Fallback to semantic search
            results = rag_pipeline.search_engine.semantic_search(query, k=limit)
        
        # Format results safely
        formatted_results = []
        for result in results:
            try:
                formatted_result = {
                    "section_number": result.metadata.get('section_number', 'Unknown'),
                    "section_title": result.metadata.get('section_title', 'No title'),
                    "excerpt": (result.text[:200] + "..." 
                              if len(result.text) > 200 else result.text),
                    "score": max(0.0, min(1.0, result.score))  # Clamp score to 0-1
                }
                formatted_results.append(formatted_result)
            except Exception as format_error:
                logger.warning(f"Failed to format result: {format_error}")
                continue
        
        return jsonify({
            "success": True,
            "results": formatted_results,
            "search_type": search_type
        }), 200
    
    except Exception as e:
        logger.error(f"Search failed: {e}")
        logger.error(traceback.format_exc())
        return jsonify({
            "success": False,
            "error": "Search encountered an error"
        }), 500


@app.route('/api/section/<section_number>', methods=['GET'])
def get_section_details(section_number: str) -> tuple[Dict[str, Any], int]:
    """Get details for a specific IPC section."""
    try:
        # Validate section number format
        if not section_number or not section_number.replace('A', '').replace('B', '').replace('C', '').isdigit():
            return jsonify({
                "success": False,
                "error": "Invalid section number format"
            }), 400
        
        sections_file = Path(config.PROCESSED_DATA_PATH) / "ipc_sections.json"
        
        if not sections_file.exists():
            return jsonify({
                "success": False,
                "error": "Sections data not available"
            }), 404
        
        with open(sections_file, 'r', encoding='utf-8') as f:
            sections = json.load(f)
        
        # Find the section
        section_data = next(
            (section for section in sections 
             if section.get('section_number') == section_number),
            None
        )
        
        if not section_data:
            return jsonify({
                "success": False,
                "error": f"Section {section_number} not found"
            }), 404
        
        return jsonify({
            "success": True,
            "section": section_data
        }), 200
    
    except Exception as e:
        logger.error(f"Error getting section {section_number}: {e}")
        return jsonify({
            "success": False,
            "error": "Couldn't retrieve section details"
        }), 500


@app.route('/api/reingest', methods=['POST'])
def reingest_data() -> tuple[Dict[str, Any], int]:
    """Reload all IPC data."""
    try:
        global rag_pipeline
        
        logger.info("Reloading data...")
        
        chunks, sections = ingest_ipc_data()
        rag_pipeline = initialize_rag_system()
        
        return jsonify({
            "success": True,
            "message": f"Reloaded {len(sections)} sections into {len(chunks)} chunks",
            "sections_count": len(sections),
            "chunks_count": len(chunks)
        }), 200
    
    except Exception as e:
        logger.error(f"Reingest failed: {e}")
        logger.error(traceback.format_exc())
        return jsonify({
            "success": False,
            "error": f"Data reload failed: {str(e)}"
        }), 500


@app.errorhandler(404)
def not_found(error) -> tuple[Dict[str, Any], int]:
    """Handle 404 errors."""
    return jsonify({
        "success": False,
        "error": "Endpoint not found"
    }), 404


@app.errorhandler(500)
def internal_error(error) -> tuple[Dict[str, Any], int]:
    """Handle 500 errors."""
    logger.error(f"Server error: {error}")
    return jsonify({
        "success": False,
        "error": "Internal server error"
    }), 500


if __name__ == '__main__':
    init_app()
    
    logger.info(f"Starting server on port {config.FLASK_PORT}")
    app.run(
        debug=config.FLASK_DEBUG,
        host='0.0.0.0',
        port=config.FLASK_PORT
    )