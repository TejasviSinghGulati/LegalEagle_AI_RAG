"""Type-safe RAG engine for legal queries with robust error handling."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import requests
from langchain.schema import Document
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import Chroma
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder

import config

logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    """Container for search results with proper typing."""
    
    chunk_id: str
    text: str
    score: float
    metadata: Dict[str, Any]
    search_type: str


class HybridSearchEngine:
    """Search engine combining semantic and keyword search."""
    
    def __init__(self) -> None:
        self.embeddings = HuggingFaceEmbeddings(
            model_name=config.EMBEDDING_MODEL,
            model_kwargs={'device': 'cpu'},
            encode_kwargs={'normalize_embeddings': True}
        )
        self.vector_store: Optional[Chroma] = None
        self.bm25: Optional[BM25Okapi] = None
        self.chunks: List[Dict[str, Any]] = []
        self.chunk_texts: List[str] = []
    
    def index_documents(self, chunks: List[Dict[str, Any]]) -> None:
        """Index documents for searching."""
        logger.info("Indexing documents...")
        
        self.chunks = chunks
        self.chunk_texts = [chunk['text'] for chunk in chunks]
        
        # Create vector embeddings
        documents = [
            Document(
                page_content=chunk['text'],
                metadata=chunk['metadata']
            )
            for chunk in chunks
        ]
        
        logger.info("Building vector embeddings...")
        self.vector_store = Chroma.from_documents(
            documents=documents,
            embedding=self.embeddings,
            persist_directory=config.CHROMA_PERSIST_DIR,
            collection_name=config.COLLECTION_NAME
        )
        
        # Build BM25 index
        logger.info("Building BM25 index...")
        tokenized_chunks = [chunk.lower().split() for chunk in self.chunk_texts]
        self.bm25 = BM25Okapi(
            tokenized_chunks,
            k1=config.BM25_K1,
            b=config.BM25_B
        )
        
        logger.info(f"Indexed {len(chunks)} chunks")
    
    def semantic_search(self, query: str, k: int = 10) -> List[SearchResult]:
        """Perform semantic similarity search."""
        if not self.vector_store:
            raise ValueError("Documents must be indexed first")
        
        try:
            results = self.vector_store.similarity_search_with_score(query, k=k)
            
            search_results = []
            for doc, score in results:
                # Find matching chunk
                matching_chunk = next(
                    (chunk for chunk in self.chunks if chunk['text'] == doc.page_content),
                    None
                )
                
                if matching_chunk:
                    # Convert Chroma distance to similarity score (0-1)
                    similarity_score = max(0.0, 1.0 - min(score, 1.0))
                    
                    search_results.append(SearchResult(
                        chunk_id=matching_chunk['chunk_id'],
                        text=doc.page_content,
                        score=similarity_score,
                        metadata=doc.metadata,
                        search_type='semantic'
                    ))
            
            return search_results
            
        except Exception as e:
            logger.error(f"Semantic search failed: {e}")
            return []
    
    def keyword_search(self, query: str, k: int = 10) -> List[SearchResult]:
        """Perform BM25 keyword search."""
        if not self.bm25:
            raise ValueError("BM25 index not ready")
        
        try:
            tokenized_query = query.lower().split()
            scores = self.bm25.get_scores(tokenized_query)
            
            # Handle case where all scores are 0
            max_score = max(scores) if scores.size > 0 else 1.0
            if max_score == 0:
                max_score = 1.0
            
            # Normalize scores to 0-1 range
            normalized_scores = scores / max_score
            
            # Get top results
            top_indices = np.argsort(normalized_scores)[-k:][::-1]
            
            search_results = []
            for idx in top_indices:
                if normalized_scores[idx] > 0:
                    chunk = self.chunks[idx]
                    search_results.append(SearchResult(
                        chunk_id=chunk['chunk_id'],
                        text=chunk['text'],
                        score=float(normalized_scores[idx]),
                        metadata=chunk['metadata'],
                        search_type='keyword'
                    ))
            
            return search_results
            
        except Exception as e:
            logger.error(f"Keyword search failed: {e}")
            return []
    
    def hybrid_search(
        self, 
        query: str, 
        k: int = 10, 
        semantic_weight: float = 0.5
    ) -> List[SearchResult]:
        """Combine semantic and keyword search with weighted scoring."""
        try:
            semantic_results = self.semantic_search(query, k=k)
            keyword_results = self.keyword_search(query, k=k)
            
            # Handle empty results
            if not semantic_results and not keyword_results:
                return []
            
            # Combine results
            combined_results: Dict[str, Dict[str, Any]] = {}
            
            # Add semantic scores
            for result in semantic_results:
                combined_results[result.chunk_id] = {
                    'result': result,
                    'semantic_score': result.score,
                    'keyword_score': 0.0
                }
            
            # Add keyword scores
            for result in keyword_results:
                if result.chunk_id in combined_results:
                    combined_results[result.chunk_id]['keyword_score'] = result.score
                else:
                    combined_results[result.chunk_id] = {
                        'result': result,
                        'semantic_score': 0.0,
                        'keyword_score': result.score
                    }
            
            # Calculate weighted scores with safe normalization
            final_results = []
            
            semantic_scores = [s['semantic_score'] for s in combined_results.values()]
            keyword_scores = [s['keyword_score'] for s in combined_results.values()]
            
            max_semantic = max(semantic_scores) if semantic_scores else 1.0
            max_keyword = max(keyword_scores) if keyword_scores else 1.0
            
            # Prevent division by zero
            max_semantic = max(max_semantic, 0.001)
            max_keyword = max(max_keyword, 0.001)
            
            for scores in combined_results.values():
                norm_semantic = scores['semantic_score'] / max_semantic
                norm_keyword = scores['keyword_score'] / max_keyword
                
                combined_score = (
                    semantic_weight * norm_semantic + 
                    (1 - semantic_weight) * norm_keyword
                )
                
                result = scores['result']
                result.score = combined_score
                result.search_type = 'hybrid'
                final_results.append(result)
            
            final_results.sort(key=lambda x: x.score, reverse=True)
            return final_results[:k]
            
        except Exception as e:
            logger.error(f"Hybrid search failed: {e}")
            # Fallback to just semantic search
            return self.semantic_search(query, k)


class CrossEncoderReranker:
    """Rerank search results using cross-encoder model."""
    
    def __init__(self) -> None:
        try:
            self.model = CrossEncoder(config.RERANKER_MODEL, max_length=512)
            logger.info("Cross-encoder reranker initialized")
        except Exception as e:
            logger.warning(f"Reranker unavailable: {e}")
            self.model = None
    
    def rerank(
        self, 
        query: str, 
        results: List[SearchResult], 
        top_k: int = 5
    ) -> List[SearchResult]:
        """Rerank results using cross-encoder."""
        if not results:
            return []
        
        if self.model is None:
            logger.debug("Using original scores (reranker unavailable)")
            results.sort(key=lambda x: x.score, reverse=True)
            return results[:top_k]
        
        try:
            pairs = [[query, result.text] for result in results]
            scores = self.model.predict(pairs)
            
            for i, result in enumerate(results):
                result.score = float(scores[i])
                
        except Exception as e:
            logger.warning(f"Reranking failed: {e}")
        
        results.sort(key=lambda x: x.score, reverse=True)
        return results[:top_k]


class OllamaClient:
    """Simple Ollama API client."""
    
    def __init__(self, base_url: str, model: str, timeout: int = 60) -> None:
        self.base_url = base_url
        self.model = model
        self.timeout = timeout
    
    def test_connection(self) -> bool:
        """Test if Ollama is available with the required model."""
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=5)
            if response.status_code == 200:
                models = response.json().get('models', [])
                available_models = [m['name'] for m in models]
                return self.model in available_models
            return False
        except Exception as e:
            logger.error(f"Ollama connection failed: {e}")
            return False
    
    def generate(
        self, 
        prompt: str, 
        max_tokens: int = 1000, 
        temperature: float = 0.1
    ) -> Optional[str]:
        """Generate text using Ollama."""
        try:
            payload = {
                "model": self.model,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": temperature,
                    "num_ctx": max_tokens,
                    "stop": ["Human:", "Assistant:", "Question:", "Answer:"]
                }
            }
            
            response = requests.post(
                f"{self.base_url}/api/generate",
                json=payload,
                timeout=self.timeout
            )
            
            if response.status_code == 200:
                result = response.json()
                return result.get('response', '').strip()
            
            logger.error(f"Ollama error: {response.status_code}")
            return None
            
        except requests.exceptions.Timeout:
            logger.error("Ollama timeout")
            return None
        except Exception as e:
            logger.error(f"Ollama failed: {e}")
            return None


class LegalRAGPipeline:
    """Main RAG pipeline for legal queries."""
    
    def __init__(self) -> None:
        self.search_engine = HybridSearchEngine()
        self.reranker = CrossEncoderReranker()
        self.llm = self._setup_llm()
        
        self.prompt_template = """You are LegalEagle AI, helping with Indian Penal Code questions.
Always cite section numbers and be precise.

RULES:
1. Only use the provided context
2. Always cite section numbers like [Section X]
3. If you don't know something from the context, say so
4. Be clear and direct
5. Use exact IPC language when possible

Context:
{context}

Question: {question}

Answer with proper citations:"""
    
    def _setup_llm(self) -> Optional[OllamaClient]:
        """Initialize Ollama client."""
        try:
            client = OllamaClient(
                base_url=config.OLLAMA_BASE_URL,
                model=config.OLLAMA_MODEL,
                timeout=config.OLLAMA_TIMEOUT
            )
            
            if client.test_connection():
                logger.info(f"Connected to Ollama with {config.OLLAMA_MODEL}")
                return client
            
            logger.warning("Ollama connection failed")
            return None
            
        except Exception as e:
            logger.error(f"LLM setup failed: {e}")
            return None
    
    def load_or_create_index(self) -> None:
        """Load existing chunks or create new ones."""
        chunks_path = Path(config.PROCESSED_DATA_PATH) / "ipc_chunks.json"
        
        if chunks_path.exists():
            logger.info("Loading existing chunks...")
            with open(chunks_path, 'r', encoding='utf-8') as f:
                chunks = json.load(f)
        else:
            logger.info("Creating new chunks...")
            from data_ingestion import ingest_ipc_data
            chunks, _ = ingest_ipc_data()
        
        self.search_engine.index_documents(chunks)
    
    def format_context(self, results: List[SearchResult]) -> str:
        """Format search results for LLM context."""
        if not results:
            return "No relevant context found."
        
        context_parts = []
        
        for i, result in enumerate(results, 1):
            section_num = result.metadata.get('section_number', 'Unknown')
            section_title = result.metadata.get('section_title', '')
            
            context_part = f"""[Document {i}]
Section: {section_num}
Title: {section_title}
Content: {result.text}
---"""
            context_parts.append(context_part)
        
        return "\n".join(context_parts)
    
    def create_fallback_answer(
        self, 
        question: str, 
        results: List[SearchResult]
    ) -> str:
        """Create basic answer when LLM is unavailable."""
        if not results:
            return "No relevant IPC sections found for your query. Try rephrasing your question with different keywords."
        
        sections_info = []
        for result in results[:3]:
            section_num = result.metadata.get('section_number', 'Unknown')
            section_title = result.metadata.get('section_title', '')
            if section_num != 'Unknown':
                sections_info.append(f"[Section {section_num}] {section_title}")
        
        if not sections_info:
            return "Found potentially relevant content but no specific IPC sections identified."
        
        top_result = results[0]
        excerpt = (top_result.text[:300] + "..." 
                  if len(top_result.text) > 300 else top_result.text)
        
        return f"""Based on the IPC database, here are the most relevant sections:

{chr(10).join(sections_info)}

Most relevant content:
{excerpt}

Note: Full AI analysis unavailable - showing basic search results."""
    
    def query(self, question: str, use_reranking: bool = True) -> Dict[str, Any]:
        """Process a legal query with proper error handling."""
        logger.info(f"Processing query: {question}")
        
        try:
            # Search for relevant chunks
            search_results = self.search_engine.hybrid_search(
                question,
                k=config.TOP_K_RETRIEVAL
            )
            
            # Rerank if enabled and we have results
            if use_reranking and search_results:
                search_results = self.reranker.rerank(
                    question,
                    search_results,
                    top_k=config.TOP_K_RERANK
                )
            
            # Generate answer
            if self.llm and self.llm.test_connection():
                answer = self._generate_llm_answer(question, search_results)
            else:
                answer = self.create_fallback_answer(question, search_results)
            
            return {
                "question": question,
                "answer": answer,
                "sources": [
                    {
                        "section": result.metadata.get('section_number'),
                        "title": result.metadata.get('section_title'),
                        "relevance_score": max(0.0, min(1.0, result.score))  # Clamp to 0-1
                    }
                    for result in search_results[:config.TOP_K_RERANK]
                ],
                "search_method": "hybrid_with_reranking" if use_reranking else "hybrid",
                "llm_available": bool(self.llm and self.llm.test_connection())
            }
        
        except Exception as e:
            logger.error(f"Query processing failed: {e}")
            return {
                "question": question,
                "answer": "Query processing encountered an error. Please try rephrasing your question.",
                "sources": [],
                "search_method": "error",
                "llm_available": False
            }
    
    def _generate_llm_answer(
        self, 
        question: str, 
        results: List[SearchResult]
    ) -> str:
        """Generate answer using LLM."""
        if not self.llm or not results:
            return self.create_fallback_answer(question, results)
        
        try:
            time.sleep(config.API_RATE_LIMIT)
            
            context = self.format_context(results)
            prompt = self.prompt_template.format(
                context=context,
                question=question
            )
            
            answer = self.llm.generate(
                prompt,
                max_tokens=config.OLLAMA_MAX_TOKENS,
                temperature=config.OLLAMA_TEMPERATURE
            )
            
            return answer or self.create_fallback_answer(question, results)
            
        except Exception as e:
            logger.error(f"LLM generation failed: {e}")
            return self.create_fallback_answer(question, results)


def initialize_rag_system() -> LegalRAGPipeline:
    """Initialize the complete RAG system."""
    logger.info("Starting up LegalEagle AI with Ollama...")
    
    try:
        pipeline = LegalRAGPipeline()
        pipeline.load_or_create_index()
        
        logger.info("RAG system ready!")
        return pipeline
        
    except Exception as e:
        logger.error(f"RAG system initialization failed: {e}")
        raise