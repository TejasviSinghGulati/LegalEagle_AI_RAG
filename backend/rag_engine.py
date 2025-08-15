"""
RAG engine for legal queries
Combines different search methods to find relevant IPC sections
"""

import json
import numpy as np
from typing import List, Dict, Any, Tuple
from dataclasses import dataclass
import logging
from pathlib import Path
import time
import requests

# Using community versions
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import Chroma
from langchain.schema import Document
from langchain.prompts import ChatPromptTemplate
from langchain.schema.runnable import RunnablePassthrough
from langchain.schema.output_parser import StrOutputParser
from langchain_community.llms import Ollama

from sentence_transformers import CrossEncoder
from rank_bm25 import BM25Okapi
import torch
import config

logging.basicConfig(level=config.LOG_LEVEL)
logger = logging.getLogger(__name__)

@dataclass
class SearchResult:
    """Container for search results"""
    chunk_id: str
    text: str
    score: float
    metadata: Dict[str, Any]
    search_type: str

class HybridSearchEngine:
    """Search engine that combines semantic and keyword search"""
    
    def __init__(self):
        self.embeddings = HuggingFaceEmbeddings(
            model_name=config.EMBEDDING_MODEL,
            model_kwargs={'device': 'cpu'},
            encode_kwargs={'normalize_embeddings': True}
        )
        self.vector_store = None
        self.bm25 = None
        self.chunks = []
        self.chunk_texts = []
    
    def index_documents(self, chunks: List[Dict[str, Any]]):
        """Index all the documents for searching"""
        logger.info("Indexing documents...")
        
        self.chunks = chunks
        self.chunk_texts = [chunk['text'] for chunk in chunks]
        
        # Create docs for vector store
        documents = [
            Document(
                page_content=chunk['text'],
                metadata=chunk['metadata']
            )
            for chunk in chunks
        ]
        
        # Set up vector embeddings
        logger.info("Building vector embeddings...")
        self.vector_store = Chroma.from_documents(
            documents=documents,
            embedding=self.embeddings,
            persist_directory=config.CHROMA_PERSIST_DIR,
            collection_name=config.COLLECTION_NAME
        )
        
        # Set up BM25 for keyword search
        logger.info("Building BM25 index...")
        tokenized_chunks = [chunk.lower().split() for chunk in self.chunk_texts]
        self.bm25 = BM25Okapi(
            tokenized_chunks,
            k1=config.BM25_K1,
            b=config.BM25_B
        )
        
        logger.info(f"Indexed {len(chunks)} chunks")
    
    def semantic_search(self, query: str, k: int = 10) -> List[SearchResult]:
        """Search using semantic similarity"""
        if not self.vector_store:
            raise ValueError("Need to index documents first")
        
        results = self.vector_store.similarity_search_with_score(query, k=k)
        
        search_results = []
        for doc, score in results:
            # Find the original chunk
            matching_chunk = None
            for chunk in self.chunks:
                if chunk['text'] == doc.page_content:
                    matching_chunk = chunk
                    break
            
            if matching_chunk:
                search_results.append(SearchResult(
                    chunk_id=matching_chunk['chunk_id'],
                    text=doc.page_content,
                    score=float(1 - score),  # Convert distance to similarity
                    metadata=doc.metadata,
                    search_type='semantic'
                ))
        
        return search_results
    
    def keyword_search(self, query: str, k: int = 10) -> List[SearchResult]:
        """Search using BM25 keyword matching"""
        if not self.bm25:
            raise ValueError("BM25 not set up yet")
        
        tokenized_query = query.lower().split()
        scores = self.bm25.get_scores(tokenized_query)
        
        # Get the best matches
        top_indices = np.argsort(scores)[-k:][::-1]
        
        search_results = []
        for idx in top_indices:
            if scores[idx] > 0:  # Only include actual matches
                chunk = self.chunks[idx]
                search_results.append(SearchResult(
                    chunk_id=chunk['chunk_id'],
                    text=chunk['text'],
                    score=float(scores[idx]),
                    metadata=chunk['metadata'],
                    search_type='keyword'
                ))
        
        return search_results
    
    def hybrid_search(self, query: str, k: int = 10, semantic_weight: float = 0.5) -> List[SearchResult]:
        """Combine semantic and keyword search"""
        
        # Get results from both methods
        semantic_results = self.semantic_search(query, k=k)
        keyword_results = self.keyword_search(query, k=k)
        
        # Merge results
        combined_results = {}
        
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
        
        # Calculate final scores
        final_results = []
        for chunk_id, scores in combined_results.items():
            # Normalize the scores
            max_semantic = max([s['semantic_score'] for s in combined_results.values()]) or 1
            max_keyword = max([s['keyword_score'] for s in combined_results.values()]) or 1
            
            norm_semantic = scores['semantic_score'] / max_semantic
            norm_keyword = scores['keyword_score'] / max_keyword
            
            # Combine with weights
            combined_score = (semantic_weight * norm_semantic + 
                            (1 - semantic_weight) * norm_keyword)
            
            result = scores['result']
            result.score = combined_score
            result.search_type = 'hybrid'
            final_results.append(result)
        
        # Sort by score
        final_results.sort(key=lambda x: x.score, reverse=True)
        
        return final_results[:k]

class CrossEncoderReranker:
    """Rerank search results to improve relevance"""
    
    def __init__(self):
        try:
            self.model = CrossEncoder(config.RERANKER_MODEL, max_length=512)
        except Exception as e:
            logger.warning(f"Couldn't load reranker: {e}. Will use basic scoring instead.")
            self.model = None
    
    def rerank(self, query: str, results: List[SearchResult], top_k: int = 5) -> List[SearchResult]:
        """Rerank results using cross-encoder"""
        if not results:
            return []
        
        if self.model is None:
            # Fallback to original scores
            logger.info("Using original scores (reranker not available)")
            results.sort(key=lambda x: x.score, reverse=True)
            return results[:top_k]
        
        # Prepare query-result pairs
        pairs = [[query, result.text] for result in results]
        
        # Get reranking scores
        logger.info(f"Reranking {len(results)} results...")
        try:
            scores = self.model.predict(pairs)
            
            # Update scores
            for i, result in enumerate(results):
                result.score = float(scores[i])
        except Exception as e:
            logger.warning(f"Reranking failed: {e}. Using original scores.")
        
        # Sort and return top results
        results.sort(key=lambda x: x.score, reverse=True)
        return results[:top_k]

class OllamaLLM:
    """Wrapper for Ollama API calls"""
    
    def __init__(self, base_url: str, model: str, timeout: int = 60):
        self.base_url = base_url
        self.model = model
        self.timeout = timeout
    
    def test_connection(self) -> bool:
        """Check if Ollama is running and has our model"""
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=5)
            if response.status_code == 200:
                models = response.json().get('models', [])
                available_models = [m['name'] for m in models]
                if self.model in available_models:
                    logger.info(f"Found model '{self.model}' in Ollama")
                    return True
                else:
                    logger.warning(f"Model '{self.model}' not available. Found: {available_models}")
                    return False
            return False
        except Exception as e:
            logger.error(f"Can't connect to Ollama: {e}")
            return False
    
    def generate(self, prompt: str, max_tokens: int = 1000, temperature: float = 0.1) -> str:
        """Generate text using Ollama"""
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
            else:
                logger.error(f"Ollama error: {response.status_code} - {response.text}")
                return None
        
        except requests.exceptions.Timeout:
            logger.error("Ollama took too long to respond")
            return None
        except Exception as e:
            logger.error(f"Ollama failed: {e}")
            return None

class LegalRAGPipeline:
    """Main pipeline that ties everything together"""
    
    def __init__(self):
        self.search_engine = HybridSearchEngine()
        self.reranker = CrossEncoderReranker()
        self.llm = None
        self.setup_llm()
        
        # Prompt I crafted for legal queries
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
    
    def setup_llm(self):
        """Initialize Ollama connection"""
        try:
            self.llm = OllamaLLM(
                base_url=config.OLLAMA_BASE_URL,
                model=config.OLLAMA_MODEL,
                timeout=config.OLLAMA_TIMEOUT
            )
            
            if self.llm.test_connection():
                logger.info(f"Connected to Ollama with {config.OLLAMA_MODEL}")
            else:
                logger.warning("Ollama connection failed")
                self.llm = None
        except Exception as e:
            logger.error(f"Couldn't set up Ollama: {e}")
            self.llm = None
    
    def load_or_create_index(self):
        """Load existing chunks or create new ones"""
        chunks_path = f"{config.PROCESSED_DATA_PATH}/ipc_chunks.json"
        
        if Path(chunks_path).exists():
            logger.info("Loading existing chunks...")
            with open(chunks_path, 'r') as f:
                chunks = json.load(f)
        else:
            logger.info("No chunks found, creating them...")
            from data_ingestion import ingest_ipc_data
            chunks, _ = ingest_ipc_data()
        
        self.search_engine.index_documents(chunks)
    
    def format_context(self, results: List[SearchResult]) -> str:
        """Format search results for the LLM"""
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
    
    def simple_fallback_answer(self, question: str, results: List[SearchResult]) -> str:
        """Basic answer when Ollama isn't working"""
        if not results:
            return "Sorry, I couldn't find anything relevant in the IPC database. Try rephrasing your question."
        
        # Just show the most relevant sections
        sections_info = []
        for result in results[:3]:
            section_num = result.metadata.get('section_number', 'Unknown')
            section_title = result.metadata.get('section_title', '')
            sections_info.append(f"[Section {section_num}] {section_title}")
        
        answer = f"""Based on the IPC database, these sections might be relevant:

{chr(10).join(sections_info)}

Here's the content from the most relevant section:
{results[0].text[:300]}...

Note: The AI assistant is currently unavailable, so this is a basic response. Check the specific sections above for detailed information."""
        
        return answer
    
    def query(self, question: str, use_reranking: bool = True) -> Dict[str, Any]:
        """Process a legal query"""
        logger.info(f"Processing: {question}")
        
        try:
            # Step 1: Search for relevant chunks
            search_results = self.search_engine.hybrid_search(
                question,
                k=config.TOP_K_RETRIEVAL
            )
            
            # Step 2: Rerank if requested
            if use_reranking and search_results:
                search_results = self.reranker.rerank(
                    question,
                    search_results,
                    top_k=config.TOP_K_RERANK
                )
            
            # Step 3: Format context
            context = self.format_context(search_results)
            
            # Step 4: Generate answer
            if self.llm:
                try:
                    # Small delay for rate limiting
                    time.sleep(config.API_RATE_LIMIT)
                    
                    # Format the prompt
                    prompt = self.prompt_template.format(
                        context=context,
                        question=question
                    )
                    
                    answer = self.llm.generate(
                        prompt,
                        max_tokens=config.OLLAMA_MAX_TOKENS,
                        temperature=config.OLLAMA_TEMPERATURE
                    )
                    
                    if answer:
                        logger.info("Got response from Ollama")
                    else:
                        logger.warning("Ollama returned nothing, using fallback")
                        answer = self.simple_fallback_answer(question, search_results)
                
                except Exception as e:
                    logger.error(f"Ollama failed: {e}")
                    answer = self.simple_fallback_answer(question, search_results)
            else:
                answer = self.simple_fallback_answer(question, search_results)
            
            # Build response
            response = {
                "question": question,
                "answer": answer,
                "sources": [
                    {
                        "section": result.metadata.get('section_number'),
                        "title": result.metadata.get('section_title'),
                        "relevance_score": result.score
                    }
                    for result in search_results[:config.TOP_K_RERANK]
                ],
                "search_method": "hybrid_with_reranking" if use_reranking else "hybrid",
                "llm_available": self.llm is not None and self.llm.test_connection()
            }
            
            return response
        
        except Exception as e:
            logger.error(f"Query failed completely: {e}")
            return {
                "question": question,
                "answer": "Sorry, something went wrong processing your query. Please try again.",
                "sources": [],
                "search_method": "error",
                "llm_available": False
            }

def initialize_rag_system():
    """Start up the RAG system"""
    logger.info("Starting up LegalEagle AI with Ollama...")
    
    pipeline = LegalRAGPipeline()
    pipeline.load_or_create_index()
    
    logger.info("RAG system ready!")
    return pipeline

if __name__ == "__main__":
    # Quick test
    pipeline = initialize_rag_system()
    
    test_queries = [
        "What is the punishment for murder?",
        "Tell me about Section 420",
        "What constitutes theft under IPC?"
    ]
    
    for query in test_queries:
        print(f"\nTesting: {query}")
        response = pipeline.query(query)
        print(f"Answer: {response['answer']}")
        print(f"Sources: {response['sources']}")
        print(f"LLM Working: {response['llm_available']}")