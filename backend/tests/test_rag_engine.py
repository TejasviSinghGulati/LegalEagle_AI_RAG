"""Tests for the RAG engine to catch division by zero and other issues."""

import pytest
from unittest.mock import Mock, patch, MagicMock
import numpy as np

from rag_engine import HybridSearchEngine, SearchResult, LegalRAGPipeline


class TestHybridSearchEngine:
    """Test the search engine with edge cases."""
    
    def setup_method(self):
        """Set up test fixtures."""
        self.engine = HybridSearchEngine()
        self.sample_chunks = [
            {
                'chunk_id': 'test_1',
                'text': 'Test content about theft and criminal law',
                'metadata': {
                    'section_number': '378',
                    'section_title': 'Theft',
                    'chapter': 'XVII'
                }
            },
            {
                'chunk_id': 'test_2', 
                'text': 'Another section about murder and punishment',
                'metadata': {
                    'section_number': '302',
                    'section_title': 'Murder',
                    'chapter': 'XVI'
                }
            }
        ]
    
    @patch('rag_engine.Chroma')
    @patch('rag_engine.HuggingFaceEmbeddings')
    @patch('rag_engine.BM25Okapi')
    def test_keyword_search_zero_scores(self, mock_bm25, mock_embeddings, mock_chroma):
        """Test keyword search when all scores are zero (division by zero case)."""
        # Mock BM25 to return all zeros
        mock_bm25_instance = Mock()
        mock_bm25_instance.get_scores.return_value = np.array([0.0, 0.0])
        mock_bm25.return_value = mock_bm25_instance
        
        # Set up engine
        self.engine.bm25 = mock_bm25_instance
        self.engine.chunks = self.sample_chunks
        
        # This should not crash with division by zero
        results = self.engine.keyword_search("nonexistent query", k=5)
        
        # Should return empty results, not crash
        assert isinstance(results, list)
        assert len(results) == 0
    
    @patch('rag_engine.Chroma')
    @patch('rag_engine.HuggingFaceEmbeddings')  
    @patch('rag_engine.BM25Okapi')
    def test_hybrid_search_empty_results(self, mock_bm25, mock_embeddings, mock_chroma):
        """Test hybrid search when both methods return empty results."""
        # Mock empty results from both search methods
        with patch.object(self.engine, 'semantic_search', return_value=[]):
            with patch.object(self.engine, 'keyword_search', return_value=[]):
                results = self.engine.hybrid_search("empty query")
                assert results == []
    
    def test_search_result_dataclass(self):
        """Test SearchResult dataclass works correctly."""
        result = SearchResult(
            chunk_id="test_123",
            text="Sample legal text",
            score=0.85,
            metadata={"section": "302"},
            search_type="hybrid"
        )
        
        assert result.chunk_id == "test_123"
        assert result.score == 0.85
        assert result.metadata["section"] == "302"


class TestLegalRAGPipeline:
    """Test the main RAG pipeline."""
    
    def setup_method(self):
        """Set up test fixtures.""" 
        self.pipeline = LegalRAGPipeline()
    
    def test_create_fallback_answer_empty_results(self):
        """Test fallback answer creation with no results."""
        answer = self.pipeline.create_fallback_answer("test question", [])
        assert "No relevant IPC sections found" in answer
        assert "Try rephrasing" in answer
    
    def test_create_fallback_answer_with_results(self):
        """Test fallback answer with valid results."""
        mock_result = SearchResult(
            chunk_id="test_1",
            text="This is a test section about theft under the Indian Penal Code",
            score=0.8,
            metadata={
                'section_number': '378',
                'section_title': 'Theft'
            },
            search_type="hybrid"
        )
        
        answer = self.pipeline.create_fallback_answer("What is theft?", [mock_result])
        assert "[Section 378]" in answer
        assert "Theft" in answer
    
    def test_format_context_empty_results(self):
        """Test context formatting with empty results."""
        context = self.pipeline.format_context([])
        assert context == "No relevant context found."
    
    def test_query_error_handling(self):
        """Test query method handles errors gracefully."""
        # Mock search engine to raise exception
        with patch.object(self.pipeline.search_engine, 'hybrid_search', side_effect=Exception("Test error")):
            result = self.pipeline.query("test question")
            
            assert result["answer"] == "Query processing encountered an error. Please try rephrasing your question."
            assert result["sources"] == []
            assert result["search_method"] == "error"


class TestOllamaClient:
    """Test Ollama client connection and error handling."""
    
    @patch('rag_engine.requests.get')
    def test_connection_success(self, mock_get):
        """Test successful connection to Ollama."""
        from rag_engine import OllamaClient
        
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            'models': [{'name': 'llama3.2:3b'}]
        }
        mock_get.return_value = mock_response
        
        client = OllamaClient("http://localhost:11434", "llama3.2:3b")
        assert client.test_connection() is True
    
    @patch('rag_engine.requests.get')
    def test_connection_failure(self, mock_get):
        """Test connection failure handling.""" 
        from rag_engine import OllamaClient
        
        mock_get.side_effect = Exception("Connection failed")
        
        client = OllamaClient("http://localhost:11434", "llama3.2:3b")
        assert client.test_connection() is False