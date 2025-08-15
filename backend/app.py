"""
Flask backend for LegalEagle AI
Simple REST API for querying IPC sections
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
import logging
import traceback
from datetime import datetime
import json
from pathlib import Path

import config
from rag_engine import initialize_rag_system
from data_ingestion import ingest_ipc_data

# Basic logging setup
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
rag_pipeline = None

def init_app():
    """Set up the app and load the RAG system"""
    global rag_pipeline
    try:
        logger.info("Starting up the server...")
        rag_pipeline = initialize_rag_system()
        logger.info("All good! Server is ready")
    except Exception as e:
        logger.error(f"Oops, something went wrong during startup: {str(e)}")
        logger.error(traceback.format_exc())
        # Let the server start anyway, just without the RAG system
        rag_pipeline = None

@app.route('/health', methods=['GET'])
def health_check():
    """Basic health check"""
    status = "healthy" if rag_pipeline else "not ready"
    return jsonify({
        "status": status,
        "service": "LegalEagle AI",
        "version": "1.0.0",
        "timestamp": datetime.now().isoformat(),
        "rag_system_ready": bool(rag_pipeline)
    })

@app.route('/api/stats', methods=['GET'])
def get_stats():
    """Get some basic stats about the system"""
    try:
        chunks_file = f"{config.PROCESSED_DATA_PATH}/ipc_chunks.json"
        sections_file = f"{config.PROCESSED_DATA_PATH}/ipc_sections.json"
        
        stats = {
            "total_sections": 0,
            "total_chunks": 0,
            "status": "unknown"
        }
        
        if Path(chunks_file).exists():
            with open(chunks_file, 'r') as f:
                chunks = json.load(f)
                stats["total_chunks"] = len(chunks)
        
        if Path(sections_file).exists():
            with open(sections_file, 'r') as f:
                sections = json.load(f)
                stats["total_sections"] = len(sections)
        
        stats["status"] = "ready" if rag_pipeline else "loading"
        
        return jsonify({
            "success": True,
            "stats": stats
        })
    except Exception as e:
        logger.error(f"Failed to get stats: {str(e)}")
        return jsonify({
            "success": False,
            "error": "Couldn't load statistics"
        }), 500

@app.route('/api/query', methods=['POST'])
def process_query():
    """Main endpoint for processing user queries"""
    try:
        if not rag_pipeline:
            return jsonify({
                "success": False,
                "error": "System still loading, please try again in a moment"
            }), 503
        
        data = request.json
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
        
        logger.info(f"Got query: {question}")
        
        # Process the question
        response = rag_pipeline.query(question, use_reranking=use_reranking)
        
        return jsonify({
            "success": True,
            "data": response,
            "timestamp": datetime.now().isoformat()
        })
    
    except Exception as e:
        logger.error(f"Query failed: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({
            "success": False,
            "error": f"Something went wrong: {str(e)}"
        }), 500

@app.route('/api/search', methods=['POST'])
def quick_search():
    """Quick search for autocomplete suggestions"""
    try:
        if not rag_pipeline:
            return jsonify({
                "success": False,
                "error": "System not ready"
            }), 503
        
        data = request.json
        if not data or 'query' not in data:
            return jsonify({
                "success": False,
                "error": "Need a search query"
            }), 400
        
        query = data['query'].strip()
        search_type = data.get('search_type', 'hybrid')
        limit = min(data.get('limit', 5), 10)  # Cap at 10
        
        if len(query) < 2:
            return jsonify({
                "success": True,
                "results": []
            })
        
        # Do the search based on type
        if search_type == 'semantic':
            results = rag_pipeline.search_engine.semantic_search(query, k=limit)
        elif search_type == 'keyword':
            results = rag_pipeline.search_engine.keyword_search(query, k=limit)
        else:  # hybrid is default
            results = rag_pipeline.search_engine.hybrid_search(query, k=limit)
        
        # Format for quick display
        formatted_results = []
        for result in results:
            formatted_results.append({
                "section_number": result.metadata.get('section_number'),
                "section_title": result.metadata.get('section_title'),
                "excerpt": result.text[:200] + "..." if len(result.text) > 200 else result.text,
                "score": result.score
            })
        
        return jsonify({
            "success": True,
            "results": formatted_results,
            "search_type": search_type
        })
    
    except Exception as e:
        logger.error(f"Search failed: {str(e)}")
        return jsonify({
            "success": False,
            "error": "Search didn't work"
        }), 500

@app.route('/api/section/<section_number>', methods=['GET'])
def get_section_details(section_number):
    """Get details for a specific IPC section"""
    try:
        sections_file = f"{config.PROCESSED_DATA_PATH}/ipc_sections.json"
        
        if not Path(sections_file).exists():
            return jsonify({
                "success": False,
                "error": "Sections data missing"
            }), 404
        
        with open(sections_file, 'r') as f:
            sections = json.load(f)
        
        # Look for the section
        section_data = None
        for section in sections:
            if section['section_number'] == section_number:
                section_data = section
                break
        
        if not section_data:
            return jsonify({
                "success": False,
                "error": f"Section {section_number} not found"
            }), 404
        
        return jsonify({
            "success": True,
            "section": section_data
        })
    
    except Exception as e:
        logger.error(f"Error getting section: {str(e)}")
        return jsonify({
            "success": False,
            "error": "Couldn't get section details"
        }), 500

@app.route('/api/reingest', methods=['POST'])
def reingest_data():
    """Reload all the IPC data"""
    try:
        global rag_pipeline
        
        logger.info("Reloading data...")
        
        # Reload everything
        chunks, sections = ingest_ipc_data()
        rag_pipeline = initialize_rag_system()
        
        return jsonify({
            "success": True,
            "message": f"Reloaded {len(sections)} sections into {len(chunks)} chunks",
            "sections_count": len(sections),
            "chunks_count": len(chunks)
        })
    
    except Exception as e:
        logger.error(f"Reingest failed: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({
            "success": False,
            "error": f"Reload failed: {str(e)}"
        }), 500

@app.errorhandler(404)
def not_found(error):
    return jsonify({
        "success": False,
        "error": "That endpoint doesn't exist"
    }), 404

@app.errorhandler(500)
def internal_error(error):
    logger.error(f"Server error: {str(error)}")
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