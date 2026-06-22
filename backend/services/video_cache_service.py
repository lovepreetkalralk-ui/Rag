"""
Video Cache Service - Production-Ready Video Processing & Caching
=====================================================================

Orchestrates the complete video RAG pipeline with intelligent caching:
1. Transcript extraction from YouTube
2. Intelligent chunking of transcripts
3. Embedding generation and FAISS index creation
4. Persistent storage (MongoDB + disk)
5. Query result caching for fast responses

This service implements a multi-layer caching strategy:
- Embedding Cache: Persisted FAISS indices on disk
- Query Cache: LLM responses cached in MongoDB with TTL
- Generated Content Cache: Pre-computed summaries, quizzes, key points
- In-Memory Retriever Cache: Python object caching for active sessions

Usage:
    service = VideoCacheService()
    vector_store, chunks, video_id = service.get_or_create_embeddings(url, user_id)
    cached_answer = service.get_cached_query(video_id, query)
    service.cache_query_result(video_id, user_id, query, answer, mode)
"""

import logging
import json
import threading
from datetime import datetime
from collections import OrderedDict
from typing import Dict, Tuple, Optional, List, Any
from flask import current_app
import traceback
import sys
from pymongo import MongoClient

from backend.models.cache_models import (
    VideoCache,
    GeneratedContent,
    QueryCache,
    EmbeddingMetadata,
)
from backend.utils.faiss_persistence import FAISSPersistence

# Configure module logger
logger = logging.getLogger(__name__)


class VideoCacheService:
    """
    Production-grade service for video caching and RAG preprocessing.
    
    This service provides a unified interface for:
    - Video transcript fetching and validation
    - Intelligent text chunking with overlap
    - Embedding generation with model abstraction
    - FAISS vector store persistence
    - MongoDB-based caching layers
    - Cache invalidation and cleanup
    
    The service is designed to be:
    - Fault-tolerant: Graceful error handling with detailed logging
    - Scalable: Disk-based FAISS indices, MongoDB backend
    - Performant: Multi-layer caching reduces redundant processing
    - Maintainable: Clear separation of concerns, comprehensive documentation
    """

    def __init__(self, db_client: MongoClient = None, faiss_base_path: str = "./data/faiss_indexes"):
        """
        Initialize the video cache service.

        Args:
            db_client: Optional MongoDB client instance.
                      If None, uses Flask app's MongoDB connection.
            faiss_base_path: Root directory for FAISS vector store indices.
                           Indices are organized by video_id subdirectories.

        Raises:
            ValueError: If critical paths cannot be created.

        Example:
            # Auto-detected MongoDB from Flask app
            service = VideoCacheService()
            
            # Custom MongoDB client
            client = MongoClient("mongodb://custom:27017")
            service = VideoCacheService(db_client=client)
        """
        self.db_client = db_client
        self.faiss_store = FAISSPersistence(base_path=faiss_base_path)
        self._deps_cache = None
        self._vector_cache = OrderedDict()
        self._embeddings_cache = OrderedDict()
        self._chat_model_cache = OrderedDict()
        self._cache_lock = threading.RLock()
        self._processing_videos = set()
        
        try:
            from flask import current_app
            logger.info(f"VideoCacheService initialized | FAISS path: {faiss_base_path} | current_app={getattr(current_app, 'name', None)} extensions_keys={list(getattr(current_app, 'extensions', {}).keys())}")
        except Exception:
            logger.info(f"VideoCacheService initialized | FAISS path: {faiss_base_path} | current_app unavailable during init")

    # --------- Progress tracking helpers ---------
    def _progress_path(self, video_id: str):
        from pathlib import Path

        base = Path(self.faiss_store.base_path)
        return base / video_id / "progress.json"

    def write_progress(self, video_id: str, step: str, percent: int, details: dict = None):
        """
        Write an atomic progress file for a given video_id.

        The file is written to: {faiss_base_path}/{video_id}/progress.json
        It contains: { step, percent, details, updated_at }
        """
        try:
            p = self._progress_path(video_id)
            p.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "step": step,
                "percent": int(percent),
                "details": details or {},
                "updated_at": datetime.utcnow().isoformat(),
            }
            # write atomically
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload))
            tmp.replace(p)
        except Exception as e:
            logger.debug(f"Failed to write progress for {video_id}: {e}")

    def read_progress(self, video_id: str):
        """Read the progress JSON for a video_id, or return None if missing."""
        try:
            p = self._progress_path(video_id)
            if not p.exists():
                return None
            return json.loads(p.read_text())
        except Exception as e:
            logger.debug(f"Failed to read progress for {video_id}: {e}")
            return None

    def _get_db(self):
        """
        Get MongoDB database instance for operations.

        Provides abstraction for database access across different Flask contexts.
        Falls back to Flask app's MongoDB connection if custom client not provided.

        Returns:
            MongoDB database instance
            
        Raises:
            RuntimeError: If no database connection is available
        """
        try:
            if self.db_client:
                db_name = current_app.config.get("MONGO_DB_NAME", "yt_rag_chatbot")
                return self.db_client[db_name]
            # Prefer Flask extension-style access if available
            try:
                # Log current_app identity and extensions for debugging
                try:
                    ext_keys = list(current_app.extensions.keys())
                except Exception:
                    ext_keys = None

                debug_msg = (
                    f"[VideoCacheService._get_db] current_app id={id(current_app)} name={getattr(current_app, 'name', None)} extensions={ext_keys}\n"
                )
                try:
                    with open('backend/logs/db_debug.log', 'a', encoding='utf-8') as fh:
                        fh.write(debug_msg)
                except Exception:
                    # fallback to stdout
                    print(debug_msg)

                return current_app.extensions["pymongo"].db
            except Exception:
                # Fallback to the module-level get_db utility if extensions not set
                try:
                    from backend.db import get_db

                    return get_db()
                except Exception as inner:
                    logger.error(f"Fallback get_db failed: {inner}")
                    raise
        except Exception as e:
            # Log full traceback to help diagnose missing extension
            tb = traceback.format_exc()
            err_msg = f"[VideoCacheService._get_db] Exception: {e}\nTraceback:\n{tb}\n"
            try:
                with open('backend/logs/db_debug.log', 'a', encoding='utf-8') as fh:
                    fh.write(err_msg)
            except Exception:
                print(err_msg, file=sys.stderr)
            logger.error(f"Database connection failed: {e}")
            raise RuntimeError(f"Unable to connect to MongoDB: {e}") from e

    def _get_rag_dependencies(self) -> Dict[str, Any]:
        """
        Lazy-load RAG dependencies to minimize startup time.

        This function imports heavy libraries (youtube-transcript-api, langchain, etc.)
        only when needed, reducing Flask startup overhead.
        
        The lazy-loading pattern allows:
        - Faster Flask app initialization
        - Graceful degradation if optional deps missing
        - Easy testing with mock dependencies
        
        Returns:
            Dictionary mapping dependency names to their modules:
            - YouTubeTranscriptApi: Transcript extraction
            - RecursiveCharacterTextSplitter: Text chunking
            - OllamaEmbeddings: Embedding generation
            - FAISS: Vector store
            - Document: LangChain document objects
            
        Raises:
            ImportError: If any required dependency not installed
        """
        if self._deps_cache is not None:
            return self._deps_cache

        try:
            from youtube_transcript_api import (
                CouldNotRetrieveTranscript,
                IpBlocked,
                NoTranscriptFound,
                RequestBlocked,
                TranscriptsDisabled,
                YouTubeTranscriptApi,
            )
            from langchain_text_splitters import RecursiveCharacterTextSplitter
            from langchain_ollama import OllamaEmbeddings, ChatOllama
            from langchain_community.vectorstores import FAISS
            from langchain_core.documents import Document

            self._deps_cache = {
                "CouldNotRetrieveTranscript": CouldNotRetrieveTranscript,
                "IpBlocked": IpBlocked,
                "NoTranscriptFound": NoTranscriptFound,
                "RequestBlocked": RequestBlocked,
                "TranscriptsDisabled": TranscriptsDisabled,
                "YouTubeTranscriptApi": YouTubeTranscriptApi,
                "RecursiveCharacterTextSplitter": RecursiveCharacterTextSplitter,
                "OllamaEmbeddings": OllamaEmbeddings,
                "ChatOllama": ChatOllama,
                "FAISS": FAISS,
                "Document": Document,
            }
            return self._deps_cache
        except ImportError as e:
            logger.error(f"Failed to import RAG dependencies: {e}")
            raise RuntimeError(f"Missing required RAG library: {e}") from e

    def _cache_get_or_set(self, cache: OrderedDict, key: str, factory):
        with self._cache_lock:
            if key in cache:
                cache.move_to_end(key)
                return cache[key]
        value = factory()
        with self._cache_lock:
            cache[key] = value
            cache.move_to_end(key)
            max_size = int(current_app.config.get("VECTOR_CACHE_SIZE", 8))
            while len(cache) > max_size:
                cache.popitem(last=False)
        return value

    def get_embeddings_model(self):
        deps = self._get_rag_dependencies()
        OllamaEmbeddings = deps["OllamaEmbeddings"]
        embed_model = current_app.config.get("OLLAMA_EMBED_MODEL", "nomic-embed-text")
        return self._cache_get_or_set(
            self._embeddings_cache,
            embed_model,
            lambda: OllamaEmbeddings(model=embed_model),
        )

    def get_chat_model(self):
        deps = self._get_rag_dependencies()
        ChatOllama = deps["ChatOllama"]
        chat_model = current_app.config.get("OLLAMA_CHAT_MODEL", "llama2")
        return self._cache_get_or_set(
            self._chat_model_cache,
            chat_model,
            lambda: ChatOllama(model=chat_model),
        )

    def cache_vector_store(self, video_id: str, vector_store: Any, chunks: List[str], metadata: Optional[dict] = None) -> None:
        with self._cache_lock:
            self._vector_cache[video_id] = (vector_store, chunks, metadata or {})
            self._vector_cache.move_to_end(video_id)
            max_size = int(current_app.config.get("VECTOR_CACHE_SIZE", 8))
            while len(self._vector_cache) > max_size:
                self._vector_cache.popitem(last=False)

    def get_cached_vector_store(self, video_id: str):
        with self._cache_lock:
            cached = self._vector_cache.get(video_id)
            if cached:
                self._vector_cache.move_to_end(video_id)
            return cached

    def reserve_processing(self, video_id: str, video_url: str, user_id: str) -> bool:
        db = self._get_db()
        with self._cache_lock:
            if video_id in self._processing_videos:
                return False
            existing = db["video_cache"].find_one({"video_id": video_id})
            if existing and existing.get("processing_status") == "processing":
                # FIX: Treat a "processing" flag as stale if it's been sitting
                # there too long without completing — e.g. the server was
                # restarted or crashed mid-job. Without this check, a dead
                # background thread leaves the video permanently locked,
                # since nothing else ever clears the flag, and every future
                # request silently no-ops while still reporting "processing"
                # to the frontend forever.
                stale_after_seconds = 600  # 10 minutes
                updated_at = existing.get("updated_at")
                is_stale = (
                    updated_at is None
                    or (datetime.utcnow() - updated_at).total_seconds() > stale_after_seconds
                )
                if not is_stale:
                    return False
                logger.warning(
                    "Stale 'processing' lock detected for %s (updated_at=%s); reclaiming.",
                    video_id, updated_at,
                )
            self._processing_videos.add(video_id)

        logger.info("reserve_processing requested | video=%s user=%s", video_id, user_id)

        placeholder = {
            "video_id": video_id,
            "video_url": video_url,
            "user_id": user_id,
            "transcript": "",
            "transcript_length": 0,
            "chunks": [],
            "embedding_path": None,
            "created_at": datetime.utcnow(),
        }
        db["video_cache"].update_one(
            {"video_id": video_id},
            {
                "$setOnInsert": placeholder,
                "$set": {
                    "updated_at": datetime.utcnow(),
                    "processing_status": "processing",
                    "error_message": None,
                },
            },
            upsert=True,
        )
        self.write_progress(video_id, "processing_started", 5)
        logger.info("reserve_processing completed | video=%s", video_id)
        return True

    def release_processing(self, video_id: str, status: str = "completed", error_message: Optional[str] = None) -> None:
        db = self._get_db()
        with self._cache_lock:
            self._processing_videos.discard(video_id)
        logger.info("release_processing called | video=%s status=%s error=%s", video_id, status, error_message)
        db["video_cache"].update_one(
            {"video_id": video_id},
            {"$set": {"updated_at": datetime.utcnow(), "processing_status": status, "error_message": error_message}},
            upsert=True,
        )
        if status == "completed":
            self.write_progress(video_id, "ready", 100, {"status": "completed"})
        elif status == "failed":
            self.write_progress(video_id, "failed", 100, {"status": "failed", "error": error_message or "unknown"})

    def get_video_id(self, url: str) -> str:
        """
        Extract YouTube video ID from various URL formats.

        Supports:
        - Standard: https://www.youtube.com/watch?v=dQw4w9WgXcQ
        - Short: https://youtu.be/dQw4w9WgXcQ
        - Mobile: https://m.youtube.com/watch?v=dQw4w9WgXcQ
        - With params: https://youtube.com/watch?v=dQw4w9WgXcQ&t=120s

        Args:
            url: YouTube URL in any format

        Returns:
            11-character YouTube video ID (e.g., "dQw4w9WgXcQ")
            
        Example:
            >>> service.get_video_id("https://youtube.com/watch?v=abc123")
            'abc123'
        """
        if "v=" in url:
            video_id = url.split("v=")[1].split("&")[0]
        elif "youtu.be/" in url:
            video_id = url.split("youtu.be/")[1].split("?")[0]
        else:
            video_id = url.strip()
        
        if not video_id or len(video_id) < 10:
            logger.warning(f"Invalid video ID extracted from URL: {url}")
        
        return video_id

    def fetch_transcript(self, video_url: str) -> Tuple[str, str]:
        """
        Fetch complete transcript from YouTube video.

        This function:
        1. Extracts video ID from URL
        2. Attempts transcript fetch using multiple API versions
        3. Validates and cleans transcript text
        4. Returns full transcript and video_id
        
        API Compatibility:
        - Newer youtube-transcript-api: Uses fetch() instance method
        - Older versions: Fallback to get_transcript() class method
        
        Args:
            video_url: YouTube video URL

        Returns:
            Tuple of:
            - full_transcript: Complete transcript text (concatenated)
            - video_id: Extracted YouTube video ID

        Raises:
            RuntimeError: If transcripts disabled or unavailable
            
        Example:
            >>> transcript, vid_id = service.fetch_transcript("https://youtube.com/watch?v=...")
            >>> print(f"Fetched {len(transcript)} characters for {vid_id}")
        """
        deps = self._get_rag_dependencies()
        YouTubeTranscriptApi = deps["YouTubeTranscriptApi"]
        transcript_errors = (
            deps["TranscriptsDisabled"],
            deps["RequestBlocked"],
            deps["IpBlocked"],
            deps["NoTranscriptFound"],
            deps["CouldNotRetrieveTranscript"],
        )

        video_id = self.get_video_id(video_url)
        unavailable_message = (
            "Transcript unavailable for this video. YouTube is blocking transcript requests from this network. "
            "Try another video, retry from a different network, or use a video with captions enabled."
        )

        try:
            # Try newer API first (fetch method)
            logger.info(f"Fetching transcript for video: {video_id}")
            try:
                transcript_items = YouTubeTranscriptApi().fetch(video_id)
            except AttributeError:
                # Fallback to older API (get_transcript class method)
                logger.debug(f"Using fallback transcript API for {video_id}")
                try:
                    transcript_items = YouTubeTranscriptApi.get_transcript(video_id)
                except transcript_errors as e:
                    logger.warning(f"Transcript unavailable for {video_id}: {e}")
                    raise RuntimeError(unavailable_message) from e
            except transcript_errors as e:
                logger.warning(f"Transcript unavailable for {video_id}: {e}")
                raise RuntimeError(unavailable_message) from e

            # Extract and concatenate transcript text
            # Handle both dict (newer) and object (older) formats
            text_parts = []
            for item in transcript_items:
                if isinstance(item, dict):
                    text = item.get("text", "")
                else:
                    text = getattr(item, "text", "")
                
                if text:
                    text_parts.append(text)

            # Join with space and validate
            full_transcript = " ".join(text_parts)
            
            if not full_transcript.strip():
                logger.error(f"Empty transcript retrieved for {video_id}")
                raise RuntimeError(f"Transcript is empty for video {video_id}")
            
            logger.info(f"Successfully fetched transcript: {len(full_transcript)} chars")
            return full_transcript, video_id

        except Exception as e:
            logger.error(f"Failed to fetch transcript for {video_id}: {e}")
            raise RuntimeError(f"Failed to fetch transcript: {e}") from e

    def chunk_transcript(
        self, transcript: str, chunk_size: int = 1000, overlap: int = 200
    ) -> List[str]:
        """
        Split transcript into overlapping chunks for embedding.

        The chunking strategy:
        1. Uses RecursiveCharacterTextSplitter (respects sentence boundaries)
        2. chunk_size: Max characters per chunk (default 1000)
        3. overlap: Consecutive chunks share overlap chars (default 200)
        
        Example visualization with chunk_size=400, overlap=100:
        ```
        ===Chunk 1 (400 chars)===|
                        |===Overlap (100)===|
                                    ===Chunk 2 (400 chars)===|
                                                |===Overlap===|
                                                    ===Chunk 3===
        ```
        
        Overlapping ensures:
        - Important information at chunk boundaries isn't lost
        - Better semantic continuity between chunks
        - More accurate vector embeddings
        
        Args:
            transcript: Full transcript text to chunk
            chunk_size: Target characters per chunk (default 1000)
            overlap: Overlap between consecutive chunks (default 200)
                    Must be < chunk_size

        Returns:
            List of text chunks (strings)
            
        Raises:
            ValueError: If chunk_size <= 0 or overlap >= chunk_size
            
        Example:
            >>> chunks = service.chunk_transcript(transcript, chunk_size=800, overlap=150)
            >>> print(f"Created {len(chunks)} chunks")
        """
        if chunk_size <= 0:
            raise ValueError(f"chunk_size must be positive, got {chunk_size}")
        if overlap >= chunk_size:
            raise ValueError(f"overlap ({overlap}) must be < chunk_size ({chunk_size})")

        deps = self._get_rag_dependencies()
        RecursiveCharacterTextSplitter = deps["RecursiveCharacterTextSplitter"]
        Document = deps["Document"]

        try:
            # Initialize splitter with configured chunk parameters
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=chunk_size,
                chunk_overlap=overlap
            )
            
            # Create document wrapper
            docs = [Document(page_content=transcript)]
            
            # Split into chunks
            chunks_docs = splitter.split_documents(docs)
            chunks = [doc.page_content for doc in chunks_docs]
            
            logger.info(f"Chunked transcript into {len(chunks)} pieces")
            return chunks
        except Exception as e:
            logger.error(f"Failed to chunk transcript: {e}")
            raise RuntimeError(f"Failed to chunk transcript: {e}") from e

    def generate_embeddings(
        self, chunks: List[str], video_id: str
    ) -> Tuple[Any, List[str]]:
        """
        Generate vector embeddings for text chunks using Ollama.

        This function:
        1. Initializes embedding model (nomic-embed-text)
        2. Creates FAISS vector store from chunks
        3. Adds metadata to each embedding
        4. Returns in-memory vector store
        
        Embedding Models:
        - nomic-embed-text (default): 768-dimensional, ~8ms per chunk
        
        FAISS (Facebook AI Similarity Search):
        - In-memory vector database
        - Efficient similarity search
        - Persisted to disk by FAISSPersistence
        
        Metadata stored with embeddings:
        - chunk_index: Position in original transcript
        - video_id: Source video identifier
        
        Args:
            chunks: List of text chunks to embed
            video_id: Video identifier (for metadata/logging)

        Returns:
            Tuple of:
            - FAISS vector store (in-memory)
            - Original chunks list (for reference)

        Raises:
            RuntimeError: If embedding generation fails
            
        Example:
            >>> vector_store, chunks = service.generate_embeddings(chunks, vid_id)
            >>> retriever = vector_store.as_retriever(search_kwargs={"k": 4})
        """
        deps = self._get_rag_dependencies()
        FAISS = deps["FAISS"]
        Document = deps["Document"]

        try:
            logger.info(f"Generating embeddings for {len(chunks)} chunks | video: {video_id}")
            
            # Initialize embedding model from config
            embeddings = self.get_embeddings_model()

            # Create document objects with metadata
            docs = [
                Document(
                    page_content=chunk,
                    metadata={
                        "index": i,
                        "video_id": video_id,
                        "chunk_size": len(chunk),
                    }
                )
                for i, chunk in enumerate(chunks)
            ]

            # Generate embeddings in batches and create FAISS vector store
            batch_size = int(current_app.config.get("EMBED_BATCH_SIZE", 16))
            total = len(docs)
            vector_store = None

            for start in range(0, total, batch_size):
                end = min(start + batch_size, total)
                batch_docs = docs[start:end]

                logger.debug(f"Embedding batch {start}-{end} for video {video_id}")
                if vector_store is None:
                    # First batch creates the store
                    vector_store = FAISS.from_documents(batch_docs, embeddings)
                else:
                    # Subsequent batches appended to the existing store if supported
                    if hasattr(vector_store, "add_documents"):
                        try:
                            vector_store.add_documents(batch_docs)
                        except Exception as e:
                            logger.warning(f"add_documents failed for batch {start}-{end}: {e}")
                            # attempt to create a temp store and merge if possible
                            tmp_store = FAISS.from_documents(batch_docs, embeddings)
                            try:
                                if hasattr(vector_store, "merge_from"):
                                    vector_store.merge_from(tmp_store)
                                else:
                                    logger.warning("FAISS vectorstore does not support merge; continuing without merge")
                            except Exception:
                                logger.exception("Failed to merge temporary FAISS store")
                    else:
                        # If add_documents is not available, raise a helpful error
                        raise RuntimeError("FAISS vectorstore does not support incremental add; please set EMBED_BATCH_SIZE to full size or upgrade langchain")

                # update progress between 50% and 85% during embedding batches
                try:
                    processed = end
                    percent = 50 + int(35 * (processed / total))
                    self.write_progress(video_id, "generating_embeddings", percent, {"processed": processed, "total": total})
                except Exception:
                    pass

            logger.info(f"Successfully created FAISS index with {len(chunks)} vectors")
            self.cache_vector_store(video_id, vector_store, chunks, {"chunk_count": len(chunks)})
            return vector_store, chunks

        except Exception as e:
            logger.error(f"Failed to generate embeddings for {video_id}: {e}")
            raise RuntimeError(f"Failed to generate embeddings: {e}") from e

    def get_or_create_embeddings(
        self, video_url: str, user_id: str
    ) -> Tuple[Any, List[str], str]:
        """
        Get or create embeddings for a video (main caching orchestration).

        This is the core function that implements the caching strategy.
        It checks multiple caches before doing expensive processing:
        
        Cache Lookup Flow:
        1️⃣ Check MongoDB video_cache
           └─ If hit: Load FAISS index from disk (2-3s)
           
        2️⃣ If miss: Start from scratch
           ├─ Fetch transcript from YouTube (3-5s)
           ├─ Chunk transcript into pieces (0.1s)
           ├─ Generate embeddings with Ollama (10-15s)
           ├─ Save FAISS index to disk (1-2s)
           └─ Store metadata in MongoDB (0.1s)
        
        Performance Impact:
        - First query: ~20-30s (full pipeline)
        - Subsequent queries: <2s (load from cache)
        
        Args:
            video_url: YouTube video URL
            user_id: Current user ID (for audit trail)

        Returns:
            Tuple of:
            - FAISS vector store (in-memory, ready for queries)
            - List of text chunks
            - Video ID (extracted from URL)

        Raises:
            RuntimeError: If transcript/embeddings fail
            
        Example:
            >>> # First call - processes video
            >>> store1, chunks1, vid = service.get_or_create_embeddings(url, user_id)
            >>> # Time: ~25s
            
            >>> # Second call - loads from cache
            >>> store2, chunks2, vid = service.get_or_create_embeddings(url, user_id)
            >>> # Time: <2s (62x faster!)
        """
        db = self._get_db()
        video_id = self.get_video_id(video_url)

        cached_vector = self.get_cached_vector_store(video_id)
        if cached_vector:
            logger.info(f"In-memory vector cache HIT: {video_id}")
            vector_store, chunks, _metadata = cached_vector
            return vector_store, chunks, video_id
        
        logger.info(f"Processing video: {video_id} | user: {user_id}")

        # ========== CACHE CHECK: MongoDB video_cache ==========
        # Check if this video was previously processed
        existing_cache = db["video_cache"].find_one({"video_id": video_id})
        
        if existing_cache and existing_cache.get("embedding_path"):
            logger.info(f"Cache HIT: Found existing embeddings for {video_id}")
            
            try:
                # Load FAISS index from disk
                embeddings = self.get_embeddings_model()

                # Load from disk (FAISS indices are persisted)
                result = self.faiss_store.load_index(video_id, embeddings)
                if result:
                    vector_store, chunks, metadata = result
                    logger.info(f"Successfully loaded {len(chunks)} chunks from disk")
                    self.cache_vector_store(video_id, vector_store, chunks, metadata)
                    return vector_store, chunks, video_id
            except Exception as e:
                logger.warning(f"Failed to load cached index, regenerating: {e}")
                # Fall through to reprocess

        # ========== CACHE MISS: Full Processing Pipeline ==========
        logger.info(f"Cache MISS: Processing from scratch for {video_id}")

        try:
            # Step 1: Fetch transcript from YouTube
            logger.debug(f"Step 1/4: Fetching transcript...")
            # update progress
            try:
                self.write_progress(video_id, "fetch_transcript", 15)
            except Exception:
                pass
            transcript, video_id = self.fetch_transcript(video_url)
            
            # Step 2: Split into chunks
            logger.debug(f"Step 2/4: Chunking transcript...")
            try:
                self.write_progress(video_id, "chunk_transcript", 35)
            except Exception:
                pass
            chunks = self.chunk_transcript(transcript)
            logger.debug(f"Created {len(chunks)} chunks")
            
            # Step 3: Generate embeddings
            logger.debug(f"Step 3/4: Generating embeddings...")
            try:
                self.write_progress(video_id, "generate_embeddings", 50)
            except Exception:
                pass
            vector_store, chunks = self.generate_embeddings(chunks, video_id)
            try:
                self.write_progress(video_id, "embeddings_created", 85)
            except Exception:
                pass
            
            # Step 4: Persist to disk and MongoDB
            logger.debug(f"Step 4/4: Saving to cache...")
            try:
                self.write_progress(video_id, "saving_index", 90)
            except Exception:
                pass
            index_path = self.faiss_store.save_index(
                video_id,
                vector_store,
                chunks,
                {
                    "transcript_length": len(transcript),
                    "chunk_count": len(chunks),
                    "processed_at": datetime.utcnow().isoformat(),
                },
            )

            try:
                self.write_progress(video_id, "saved", 100)
            except Exception:
                pass
            
            # Save to MongoDB
            cache_entry = VideoCache.create(video_id, video_url, transcript, user_id)
            cache_entry["embedding_path"] = index_path
            cache_entry["chunks"] = [
                {"index": i, "text": c, "length": len(c)}
                for i, c in enumerate(chunks)
            ]
            cache_entry.pop("_id", None)

            db["video_cache"].update_one(
                {"video_id": video_id},
                {"$set": cache_entry},
                upsert=True,
            )
            
            # Save embedding metadata
            embed_dims = 768  # nomic-embed-text standard dimension
            metadata = EmbeddingMetadata.create(
                video_id,
                current_app.config.get("OLLAMA_EMBED_MODEL", "nomic-embed-text"),
                len(chunks),
                embed_dims,
                index_path,
            )
            metadata.pop("_id", None)
            db["embedding_metadata"].update_one(
                {"video_id": video_id},
                {"$set": metadata},
                upsert=True,
            )

            self.release_processing(video_id, "completed", None)
            
            logger.info(f"Successfully cached {video_id}: {len(chunks)} chunks, {len(transcript)} chars")
            return vector_store, chunks, video_id

        except Exception as e:
            logger.error(f"Failed to process video {video_id}: {e}")
            try:
                self.release_processing(video_id, "failed", str(e))
            except Exception:
                pass
            raise

    def cache_generated_content(
        self, video_id: str, user_id: str, content_type: str, content: str
    ) -> None:
        """
        Cache pre-generated content (summaries, quizzes, key points).

        Generated content is expensive to produce (requires LLM call),
        so we cache it prominently to serve instantly on repeat requests.
        
        Cached Content Types:
        - "summary": Concise video summary (1-2 min read)
        - "quiz": 5 multiple choice questions with answers
        - "key_points": Bullet-point list of main ideas
        
        Storage:
        - MongoDB collection: generated_content
        - Uniqueness: (video_id, content_type) unique index
        - No TTL: Persisted indefinitely
        
        Args:
            video_id: YouTube video ID
            user_id: User who generated content (for audit)
            content_type: "summary" | "quiz" | "key_points"
            content: Generated content text

        Example:
            >>> quiz_text = "Question 1: ...correct answer is..."
            >>> service.cache_generated_content(vid, user, "quiz", quiz_text)
        """
        db = self._get_db()
        doc = GeneratedContent.create(video_id, user_id, content_type, content)
        
        result = db["generated_content"].update_one(
            {"video_id": video_id, "content_type": content_type},
            {"$set": doc},
            upsert=True,
        )
        
        logger.info(
            f"Cached {content_type} for {video_id} | "
            f"Length: {len(content)} chars"
        )

    def get_cached_content(self, video_id: str, content_type: str) -> Optional[str]:
        """
        Retrieve cached pre-generated content.

        Fast lookup for previously generated summaries, quizzes, key points.
        
        Args:
            video_id: YouTube video ID
            content_type: "summary" | "quiz" | "key_points"

        Returns:
            Cached content string or None if not found

        Example:
            >>> quiz = service.get_cached_content(vid, "quiz")
            >>> if quiz:
            ...     print(quiz)  # Instant retrieval
        """
        db = self._get_db()
        doc = db["generated_content"].find_one(
            {"video_id": video_id, "content_type": content_type}
        )
        
        if doc:
            logger.debug(f"Retrieved cached {content_type} for {video_id}")
            return doc["content"]
        
        logger.debug(f"No cached {content_type} for {video_id}")
        return None

    def cache_query_result(
        self, video_id: str, user_id: str, query: str, answer: str, mode: str = "ask"
    ) -> None:
        """
        Cache LLM query result for fast retrieval.

        Query-level caching is the last line of defense against redundant work:
        Same question asked multiple times → instant response from cache
        
        Cache Strategy:
        - Hash the query (MD5) for fast lookups
        - Store full question for reference
        - Include TTL (24 hours by default)
        - Auto-delete expired entries via MongoDB TTL index
        
        Args:
            video_id: Video being queried
            user_id: User making query
            query: Question/prompt string
            answer: LLM-generated answer
            mode: Query mode (ask, summarize, etc)

        Example:
            >>> answer = llm_query(video, "What is the main point?")
            >>> service.cache_query_result(vid, user, q, answer, mode="ask")
        """
        db = self._get_db()
        doc = QueryCache.create(video_id, user_id, query, answer, mode)
        
        db["query_cache"].insert_one(doc)
        logger.debug(f"Cached query result for {video_id} | Mode: {mode}")

    def get_cached_query(self, video_id: str, query: str) -> Optional[str]:
        """
        Retrieve cached query result if available.

        Fast path for exact query matches:
        Query cache hit → <100ms response time
        
        Args:
            video_id: Video being queried
            query: Question/prompt string

        Returns:
            Cached answer string or None if not found

        Example:
            >>> cached = service.get_cached_query(vid, "What is this?")
            >>> if cached:
            ...     return cached  # 100x faster than LLM call!
        """
        from backend.models.cache_models import _hash_query

        db = self._get_db()
        query_hash = _hash_query(query)
        
        doc = db["query_cache"].find_one(
            {"video_id": video_id, "query_hash": query_hash}
        )
        
        if doc:
            logger.debug(f"Query cache HIT for {video_id}")
            return doc["answer"]
        
        logger.debug(f"Query cache MISS for {video_id}")
        return None

    def invalidate_cache(self, video_id: str) -> None:
        """
        Invalidate all caches for a video (complete cleanup).

        This is a destructive operation that removes:
        1. MongoDB video_cache entry (transcript, chunks metadata)
        2. MongoDB generated_content (summary, quiz, key_points)
        3. MongoDB query_cache (cached query results)
        4. MongoDB embedding_metadata (embedding info)
        5. Disk FAISS indices (vector store files)
        
        Use Cases:
        - Video updated (new transcript)
        - User requests cache refresh
        - Storage cleanup (old videos)
        - Error recovery
        
        Args:
            video_id: YouTube video ID
            
        Warning:
            This operation is irreversible. Next query will reprocess video.

        Example:
            >>> service.invalidate_cache("dQw4w9WgXcQ")
            >>> # Next request will regenerate embeddings (~25s)
        """
        db = self._get_db()
        
        try:
            # Delete MongoDB records
            deleted_cache = db["video_cache"].delete_one({"video_id": video_id}).deleted_count
            deleted_content = db["generated_content"].delete_many({"video_id": video_id}).deleted_count
            deleted_queries = db["query_cache"].delete_many({"video_id": video_id}).deleted_count
            deleted_metadata = db["embedding_metadata"].delete_one({"video_id": video_id}).deleted_count
            
            # Delete FAISS indices from disk
            self.faiss_store.delete_index(video_id)
            
            logger.info(
                f"Invalidated cache for {video_id}\n"
                f"  - Deleted {deleted_cache} video_cache\n"
                f"  - Deleted {deleted_content} generated_content\n"
                f"  - Deleted {deleted_queries} query_cache\n"
                f"  - Deleted {deleted_metadata} embedding_metadata"
            )
        except Exception as e:
            logger.error(f"Failed to invalidate cache for {video_id}: {e}")
            raise

    def get_video_stats(self, video_id: str) -> Dict[str, Any]:
        """
        Get comprehensive statistics about cached video.

        Returns all relevant metadata about a video's cache status:
        - Whether it's cached
        - Size info (transcript length, chunk count)
        - Generated content types available
        - Creation date
        - Disk path
        
        Args:
            video_id: YouTube video ID

        Returns:
            Dict with structure:
            {
                "cached": bool,  # Is video cached?
                "video_id": str,
                "transcript_length": int,  # Characters
                "chunk_count": int,
                "embedding_path": str,  # Disk path to FAISS
                "created_at": datetime,
                "generated_content": list,  # ["summary", "quiz", ...]
            }

        Example:
            >>> stats = service.get_video_stats("dQw4w9WgXcQ")
            >>> if stats["cached"]:
            ...     print(f"Cached for {stats['chunk_count']} chunks")
            ... else:
            ...     print("Not yet cached")
        """
        db = self._get_db()
        cache = db["video_cache"].find_one({"video_id": video_id})
        
        if not cache:
            logger.debug(f"No cache found for {video_id}")
            return {"cached": False, "video_id": video_id}

        # Find all generated content types available
        generated = db["generated_content"].find({"video_id": video_id})
        generated_types = {doc["content_type"] for doc in generated}

        is_ready = bool(cache.get("embedding_path")) and cache.get("processing_status") == "completed"

        stats = {
            "cached": is_ready,
            "video_id": video_id,
            "transcript_length": cache.get("transcript_length"),
            "chunk_count": len(cache.get("chunks", [])),
            "embedding_path": cache.get("embedding_path"),
            "created_at": cache.get("created_at"),
            "processing_status": cache.get("processing_status"),
            "generated_content": sorted(list(generated_types)),
        }
        
        logger.debug(f"Stats for {video_id}: {stats}")
        return stats