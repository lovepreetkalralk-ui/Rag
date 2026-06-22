"""
Cache Data Models - MongoDB Schema Definitions
==============================================

Defines all MongoDB document structures for the three-layer caching system.

Four Collections:
1. video_cache: Video metadata, transcript, chunks, embedding status
2. generated_content: Pre-computed summaries, quizzes, key points
3. query_cache: LLM responses with 24-hour TTL
4. embedding_metadata: Tracking info for embedding operations

Cache Hierarchy:
```
MongoDB Collections (Persistent)
├── video_cache           (Permanent)
│   ├── video_id
│   ├── transcript
│   ├── chunks
│   ├── embedding_path    ──> FAISS on Disk
│   └── created_at
├── generated_content     (Permanent)
│   ├── video_id
│   ├── content_type (summary/quiz/key_points)
│   ├── content
│   └── created_at
├── query_cache           (24-hour TTL)
│   ├── video_id
│   ├── query_hash (MD5)
│   ├── answer
│   ├── mode
│   └── expires_at        (Auto-deleted)
└── embedding_metadata    (Tracking)
    ├── video_id
    ├── model_name
    ├── chunk_count
    └── created_at
```

Usage:
    # Create documents using factory methods
    cache_doc = VideoCache.create(video_id, transcript, chunks, path)
    db.video_cache.insert_one(cache_doc)
    
    # Query documents
    cache = db.video_cache.find_one({"video_id": "abc123"})
    if cache and cache.get("status") == "completed":
        # Embeddings available
        
    # Hash queries for cache lookups
    result = db.query_cache.find_one({
        "video_id": "abc123",
        "query_hash": _hash_query("What is the main topic?")
    })
"""

import logging
from datetime import datetime
from typing import Optional, List, Dict, Any
from bson import ObjectId

# Configure module logger
logger = logging.getLogger(__name__)


def _hash_query(query: str) -> str:
    """
    Generate MD5 hash of a query for fast lookups.

    Used by query_cache to detect duplicate queries without string comparison.
    Normalizes query (lowercase, stripped) before hashing for consistency.
    
    Hash Collision Risk: Negligible for typical chatbot query volumes.
    
    Args:
        query: User's question text (will be normalized)

    Returns:
        32-character hex MD5 hash

    Example:
        >>> hash1 = _hash_query("What is AI?")
        >>> hash2 = _hash_query("  what is ai?  ")  # Normalized
        >>> assert hash1 == hash2  # Same after normalization
        
        >>> hash3 = _hash_query("What is machine learning?")
        >>> assert hash1 != hash3   # Different question
        
    Performance:
        - Query time: <1ms via indexed lookup
        - Reduces full-text comparison cost
    """
    import hashlib

    # Normalize: lowercase and strip whitespace for consistency
    normalized = query.lower().strip()
    hash_value = hashlib.md5(normalized.encode()).hexdigest()
    
    logger.debug(f"Generated query hash | original: {query[:50]}... | hash: {hash_value[:8]}...")
    return hash_value


class VideoCache:
    """
    MongoDB document schema for video transcript caching.

    Stores the processed transcript and chunk information.
    Links to FAISS embeddings via embedding_path.

    Fields:
    - _id: MongoDB ObjectId
    - video_id: YouTube video ID (primary key)
    - video_url: Original YouTube URL (for re-fetching if needed)
    - user_id: User who cached this video
    - transcript: Full transcript text from YouTube
    - transcript_length: Length of transcript (denormalized for stats)
    - chunks: Array of chunk objects with text and metadata
    - embedding_path: Disk path to FAISS index directory
    - created_at: ISO timestamp when first cached
    - updated_at: ISO timestamp of last update
    - processing_status: "completed" | "processing" | "failed"
    - error_message: Error details if processing failed

    TTL: None (permanent storage)
    Typical Size: 50-500 KB (depending on chunk count)
    
    Index Recommendation:
        db.video_cache.create_index([("video_id", 1)])
        db.video_cache.create_index([("user_id", 1)])
    """

    collection_name = "video_cache"

    @staticmethod
    def create(
        video_id: str, video_url: str, transcript: str, user_id: str
    ) -> Dict[str, Any]:
        """
        Create a new video cache document.

        Factory method to construct proper document structure.
        Sets initial state as completed (chunks added later).

        Args:
            video_id: YouTube video ID (e.g., "dQw4w9WgXcQ")
            video_url: Full YouTube URL (https://youtube.com/watch?v=dQw4w9WgXcQ)
            transcript: Full transcript text from youtube-transcript-api
            user_id: ID of user requesting the cache

        Returns:
            Dictionary ready for mongodb insert_one()

        Side Effects:
            Logs document creation

        Example:
            >>> doc = VideoCache.create(
            ...     "abc123",
            ...     "https://youtube.com/watch?v=abc123",
            ...     "Full transcript...",
            ...     "user_123"
            ... )
            >>> result = db.video_cache.insert_one(doc)
            >>> print(f"Inserted {result.inserted_id}")
        """
        now = datetime.utcnow()
        
        doc = {
            "_id": ObjectId(),
            "video_id": video_id,
            "video_url": video_url,
            "user_id": user_id,
            "transcript": transcript,
            "transcript_length": len(transcript),
            "chunks": [],  # Will store chunk text and metadata
            "embedding_path": None,  # Path to FAISS index
            "created_at": now,
            "updated_at": now,
            "processing_status": "completed",  # completed | processing | failed
            "error_message": None,
        }
        
        logger.debug(
            f"Created VideoCache document | "
            f"video_id={video_id} | "
            f"transcript_length={len(transcript)} | "
            f"user_id={user_id}"
        )
        return doc

    @staticmethod
    def add_chunks(cache_entry: Dict, chunks: List[str]) -> None:
        """
        Add chunked transcript to cache entry.

        Converts flat list of chunks into structured format with metadata.

        Args:
            cache_entry: VideoCache document (modified in-place)
            chunks: List of text chunks from RecursiveCharacterTextSplitter

        Side Effects:
            - Modifies cache_entry["chunks"] in-place
            - Logs chunk count

        Example:
            >>> doc = VideoCache.create(...)
            >>> chunks = ["Chunk 1...", "Chunk 2..."]
            >>> VideoCache.add_chunks(doc, chunks)
            >>> print(len(doc["chunks"]))  # 2 items
        """
        cache_entry["chunks"] = [
            {
                "index": i,
                "text": chunk,
                "length": len(chunk),
            }
            for i, chunk in enumerate(chunks)
        ]
        
        cache_entry["updated_at"] = datetime.utcnow()
        
        logger.debug(
            f"Added chunks to cache | "
            f"count={len(chunks)} | "
            f"total_chars={sum(len(c) for c in chunks)}"
        )

    @staticmethod
    def set_embedding_path(cache_entry: Dict, path: str) -> None:
        """
        Store path to FAISS index in cache entry.

        Links MongoDB document to on-disk FAISS vector store.

        Args:
            cache_entry: VideoCache document (modified in-place)
            path: Disk path to FAISS index (e.g., "./data/faiss/abc123")

        Side Effects:
            - Sets cache_entry["embedding_path"]
            - Updates cache_entry["updated_at"]
            - Logs path assignment

        Example:
            >>> doc = VideoCache.create(...)
            >>> VideoCache.set_embedding_path(doc, "./data/faiss/abc123")
            >>> assert doc["embedding_path"] == "./data/faiss/abc123"
        """
        cache_entry["embedding_path"] = path
        cache_entry["updated_at"] = datetime.utcnow()
        
        logger.debug(f"Set embedding path | path={path}")


class GeneratedContent:
    """
    MongoDB document schema for pre-computed generated content.

    Stores summaries, quizzes, and key points computed once per video.
    These expensive operations are done once and cached indefinitely.

    Fields:
    - _id: MongoDB ObjectId
    - video_id: YouTube video ID (foreign key)
    - user_id: User who generated this content
    - content_type: Type of content ("summary"/"quiz"/"key_points")
    - content: Generated content text
    - length: Character count (denormalized for stats)
    - generated_at: ISO timestamp when generated
    - ttl: Optional TTL field (for future expiry logic)

    TTL: None (permanent storage unless explicitly set)
    Typical Size: 2-10 KB per document
    
    Index Recommendation:
        db.generated_content.create_index([("video_id", 1), ("content_type", 1)])
        db.generated_content.create_index([("user_id", 1)])
    """

    collection_name = "generated_content"

    @staticmethod
    def create(
        video_id: str,
        user_id: str,
        content_type: str,  # "summary" | "quiz" | "key_points"
        content: str,
        generated_at: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """
        Create a new generated content entry.

        Factory method for structured document creation.

        Args:
            video_id: YouTube video ID
            user_id: User who generated this content
            content_type: One of "summary", "quiz", "key_points"
            content: The generated text content
            generated_at: Timestamp (defaults to now if None)

        Returns:
            Dictionary ready for mongodb insert_one()

        Side Effects:
            Logs document creation

        Example:
            >>> summary = "This video discusses machine learning..."
            >>> doc = GeneratedContent.create(
            ...     "abc123",
            ...     "user_123",
            ...     "summary",
            ...     summary
            ... )
            >>> result = db.generated_content.insert_one(doc)
            
        Performance Note:
            - Pre-computed once per video
            - Retrieved in <50ms via index
            - Eliminates need to re-run LLM generation
        """
        timestamp = generated_at or datetime.utcnow()
        
        doc = {
            "_id": ObjectId(),
            "video_id": video_id,
            "user_id": user_id,
            "content_type": content_type,
            "content": content,
            "length": len(content),
            "generated_at": timestamp,
            "ttl": None,  # Optional TTL for cache expiry
        }
        
        logger.debug(
            f"Created GeneratedContent document | "
            f"video_id={video_id} | "
            f"type={content_type} | "
            f"size={len(content)} chars"
        )
        return doc


class QueryCache:
    """
    MongoDB document schema for LLM query response caching.

    Stores user questions and AI responses for quick retrieval.
    Uses MD5 hash of normalized query for fast exact-match lookups.
    Automatically expires after 24 hours.

    Fields:
    - _id: MongoDB ObjectId
    - video_id: YouTube video ID (foreign key)
    - user_id: User who made the query
    - query_hash: MD5 hash of normalized user query (for indexing)
    - query: Original user question text
    - answer: AI-generated answer
    - mode: Chat mode used ("ask"/"quiz"/"key_points")
    - created_at: ISO timestamp
    - expires_at: Unix timestamp for auto-deletion (24h from creation)

    TTL: 24 hours (MongoDB TTL index auto-deletes expired docs)
    Typical Size: 1-5 KB per document
    Typical Lifetime: 24 hours
    
    Index Recommendation:
        db.query_cache.create_index([("video_id", 1)])
        db.query_cache.create_index([("user_id", 1)])
        db.query_cache.create_index([("expires_at", 1)], expireAfterSeconds=0)
        db.query_cache.create_index([("query_hash", 1)])
    """

    collection_name = "query_cache"

    @staticmethod
    def create(
        video_id: str,
        user_id: str,
        query: str,
        answer: str,
        mode: str = "ask",
        ttl_seconds: int = 86400,  # 24 hours
    ) -> Dict[str, Any]:
        """
        Create a cached query result document.

        Factory method with TTL support. Uses MD5 hash for fast lookups.

        Args:
            video_id: YouTube video ID being queried
            user_id: User ID making the query
            query: User's question text (will be normalized for hashing)
            answer: AI-generated response
            mode: Chat mode ("ask"/"quiz"/"key_points")
            ttl_seconds: Seconds until auto-delete (default 86400 = 24 hours)

        Returns:
            Dictionary ready for mongodb insert_one()

        Side Effects:
            Logs document creation with hash

        Example:
            >>> question = "What is machine learning?"
            >>> answer = "Machine learning is a subset of AI..."
            >>> doc = QueryCache.create(
            ...     "abc123",
            ...     "user_123",
            ...     question,
            ...     answer,
            ...     mode="ask",
            ...     ttl_seconds=86400
            ... )
            >>> result = db.query_cache.insert_one(doc)
            
        Performance Characteristics:
            - Lookup by query_hash: ~100ms (O(1) indexed)
            - Exact match only (normalized comparison)
            - Auto-expires: MongoDB TTL index deletes after ttl_seconds
            - High query hit rate: ~60-80% for typical sessions
        """
        now = datetime.utcnow()
        query_hash = _hash_query(query)
        
        doc = {
            "_id": ObjectId(),
            "video_id": video_id,
            "user_id": user_id,
            "query_hash": query_hash,
            "query": query,
            "answer": answer,
            "mode": mode,
            "created_at": now,
            "expires_at": now.timestamp() + ttl_seconds,
        }
        
        logger.debug(
            f"Created QueryCache document | "
            f"video_id={video_id} | "
            f"hash={query_hash[:8]}... | "
            f"expires_in={ttl_seconds/3600:.1f}h"
        )
        return doc


class EmbeddingMetadata:
    """
    MongoDB document schema for embedding operation tracking.

    Stores metadata about embedding generation for monitoring and debugging.
    Used to track which embedding model was used and performance stats.

    Fields:
    - _id: MongoDB ObjectId
    - video_id: YouTube video ID
    - model_name: Embedding model ("nomic-embed-text")
    - chunk_count: Number of chunks embedded
    - embedding_dimension: Vector dimensions (768 for nomic-embed-text)
    - faiss_index_path: Disk path to saved FAISS index
    - created_at: ISO timestamp when embedding was generated
    - updated_at: ISO timestamp of last update

    TTL: None (permanent tracking)
    Typical Size: 500 bytes
    Typical Queries: Stats, model tracking
    
    Index Recommendation:
        db.embedding_metadata.create_index([("video_id", 1)])
    """

    collection_name = "embedding_metadata"

    @staticmethod
    def create(
        video_id: str,
        model_name: str,
        chunk_count: int,
        embedding_dimension: int,
        faiss_index_path: str,
    ) -> Dict[str, Any]:
        """
        Create metadata about embeddings for a video.

        Factory method for embedding operation tracking.

        Args:
            video_id: YouTube video ID
            model_name: Embedding model name (e.g., "nomic-embed-text")
            chunk_count: Number of chunks embedded
            embedding_dimension: Vector dimensions (768 for nomic)
            faiss_index_path: File path to saved FAISS index

        Returns:
            Document dict for MongoDB insertion

        Side Effects:
            Logs metadata creation

        Example:
            >>> doc = EmbeddingMetadata.create(
            ...     "abc123",
            ...     "nomic-embed-text",
            ...     15,
            ...     768,
            ...     "./data/faiss/abc123"
            ... )
            >>> result = db.embedding_metadata.insert_one(doc)
        """
        now = datetime.utcnow()
        
        doc = {
            "_id": ObjectId(),
            "video_id": video_id,
            "model_name": model_name,
            "chunk_count": chunk_count,
            "embedding_dimension": embedding_dimension,
            "faiss_index_path": faiss_index_path,
            "created_at": now,
            "updated_at": now,
        }
        
        logger.debug(
            f"Created EmbeddingMetadata | "
            f"video_id={video_id} | "
            f"model={model_name} | "
            f"chunks={chunk_count} | "
            f"dims={embedding_dimension}"
        )
        return doc



class VideoCache:
    """
    MongoDB document schema for video transcript caching.

    Stores the processed transcript and chunk information.
    Links to FAISS embeddings via embedding_path.

    Fields:
    - _id: MongoDB ObjectId
    - video_id: YouTube video ID (primary key)
    - video_url: Original YouTube URL (for re-fetching if needed)
    - user_id: User who cached this video
    - transcript: Full transcript text from YouTube
    - transcript_length: Length of transcript (denormalized for stats)
    - chunks: Array of chunk objects with text and metadata
    - embedding_path: Disk path to FAISS index directory
    - created_at: ISO timestamp when first cached
    - updated_at: ISO timestamp of last update
    - processing_status: "completed" | "processing" | "failed"
    - error_message: Error details if processing failed

    TTL: None (permanent storage)
    Typical Size: 50-500 KB (depending on chunk count)
    
    Index Recommendation:
        db.video_cache.create_index([("video_id", 1)])
        db.video_cache.create_index([("user_id", 1)])
    """

    collection_name = "video_cache"

    @staticmethod
    def create(
        video_id: str, video_url: str, transcript: str, user_id: str
    ) -> Dict[str, Any]:
        """
        Create a new video cache document.

        Factory method to construct proper document structure.
        Sets initial state as completed (chunks added later).

        Args:
            video_id: YouTube video ID (e.g., "dQw4w9WgXcQ")
            video_url: Full YouTube URL (https://youtube.com/watch?v=dQw4w9WgXcQ)
            transcript: Full transcript text from youtube-transcript-api
            user_id: ID of user requesting the cache

        Returns:
            Dictionary ready for mongodb insert_one()

        Side Effects:
            Logs document creation

        Example:
            >>> doc = VideoCache.create(
            ...     "abc123",
            ...     "https://youtube.com/watch?v=abc123",
            ...     "Full transcript...",
            ...     "user_123"
            ... )
            >>> result = db.video_cache.insert_one(doc)
            >>> print(f"Inserted {result.inserted_id}")
        """
        now = datetime.utcnow()
        
        doc = {
            "_id": ObjectId(),
            "video_id": video_id,
            "video_url": video_url,
            "user_id": user_id,
            "transcript": transcript,
            "transcript_length": len(transcript),
            "chunks": [],  # Will store chunk text and metadata
            "embedding_path": None,  # Path to FAISS index
            "created_at": now,
            "updated_at": now,
            "processing_status": "completed",  # completed | processing | failed
            "error_message": None,
        }
        
        logger.debug(
            f"Created VideoCache document | "
            f"video_id={video_id} | "
            f"transcript_length={len(transcript)} | "
            f"user_id={user_id}"
        )
        return doc

    @staticmethod
    def add_chunks(cache_entry: Dict, chunks: List[str]) -> None:
        """
        Add chunked transcript to cache entry.

        Converts flat list of chunks into structured format with metadata.

        Args:
            cache_entry: VideoCache document (modified in-place)
            chunks: List of text chunks from RecursiveCharacterTextSplitter

        Side Effects:
            - Modifies cache_entry["chunks"] in-place
            - Logs chunk count

        Example:
            >>> doc = VideoCache.create(...)
            >>> chunks = ["Chunk 1...", "Chunk 2..."]
            >>> VideoCache.add_chunks(doc, chunks)
            >>> print(len(doc["chunks"]))  # 2 items
        """
        cache_entry["chunks"] = [
            {
                "index": i,
                "text": chunk,
                "length": len(chunk),
            }
            for i, chunk in enumerate(chunks)
        ]
        
        cache_entry["updated_at"] = datetime.utcnow()
        
        logger.debug(
            f"Added chunks to cache | "
            f"count={len(chunks)} | "
            f"total_chars={sum(len(c) for c in chunks)}"
        )

    @staticmethod
    def set_embedding_path(cache_entry: Dict, path: str) -> None:
        """
        Store path to FAISS index in cache entry.

        Links MongoDB document to on-disk FAISS vector store.

        Args:
            cache_entry: VideoCache document (modified in-place)
            path: Disk path to FAISS index (e.g., "./data/faiss/abc123")

        Side Effects:
            - Sets cache_entry["embedding_path"]
            - Updates cache_entry["updated_at"]
            - Logs path assignment

        Example:
            >>> doc = VideoCache.create(...)
            >>> VideoCache.set_embedding_path(doc, "./data/faiss/abc123")
            >>> assert doc["embedding_path"] == "./data/faiss/abc123"
        """
        cache_entry["embedding_path"] = path
        cache_entry["updated_at"] = datetime.utcnow()
        
        logger.debug(f"Set embedding path | path={path}")


class GeneratedContent:
    """
    MongoDB document schema for pre-computed generated content.

    Stores summaries, quizzes, and key points computed once per video.
    These expensive operations are done once and cached indefinitely.

    Fields:
    - _id: MongoDB ObjectId
    - video_id: YouTube video ID (foreign key)
    - user_id: User who generated this content
    - content_type: Type of content ("summary"/"quiz"/"key_points")
    - content: Generated content text
    - length: Character count (denormalized for stats)
    - generated_at: ISO timestamp when generated
    - ttl: Optional TTL field (for future expiry logic)

    TTL: None (permanent storage unless explicitly set)
    Typical Size: 2-10 KB per document
    
    Index Recommendation:
        db.generated_content.create_index([("video_id", 1), ("content_type", 1)])
        db.generated_content.create_index([("user_id", 1)])
    """

    collection_name = "generated_content"

    @staticmethod
    def create(
        video_id: str,
        user_id: str,
        content_type: str,  # "summary" | "quiz" | "key_points"
        content: str,
        generated_at: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """
        Create a new generated content entry.

        Factory method for structured document creation.

        Args:
            video_id: YouTube video ID
            user_id: User who generated this content
            content_type: One of "summary", "quiz", "key_points"
            content: The generated text content
            generated_at: Timestamp (defaults to now if None)

        Returns:
            Dictionary ready for mongodb insert_one()

        Side Effects:
            Logs document creation

        Example:
            >>> summary = "This video discusses machine learning..."
            >>> doc = GeneratedContent.create(
            ...     "abc123",
            ...     "user_123",
            ...     "summary",
            ...     summary
            ... )
            >>> result = db.generated_content.insert_one(doc)
            
        Performance Note:
            - Pre-computed once per video
            - Retrieved in <50ms via index
            - Eliminates need to re-run LLM generation
        """
        timestamp = generated_at or datetime.utcnow()
        
        doc = {
            "_id": ObjectId(),
            "video_id": video_id,
            "user_id": user_id,
            "content_type": content_type,
            "content": content,
            "length": len(content),
            "generated_at": timestamp,
            "ttl": None,  # Optional TTL for cache expiry
        }
        
        logger.debug(
            f"Created GeneratedContent document | "
            f"video_id={video_id} | "
            f"type={content_type} | "
            f"size={len(content)} chars"
        )
        return doc


class QueryCache:
    """
    MongoDB document schema for LLM query response caching.

    Stores user questions and AI responses for quick retrieval.
    Uses MD5 hash of normalized query for fast exact-match lookups.
    Automatically expires after 24 hours.

    Fields:
    - _id: MongoDB ObjectId
    - video_id: YouTube video ID (foreign key)
    - user_id: User who made the query
    - query_hash: MD5 hash of normalized user query (for indexing)
    - query: Original user question text
    - answer: AI-generated answer
    - mode: Chat mode used ("ask"/"quiz"/"key_points")
    - created_at: ISO timestamp
    - expires_at: Unix timestamp for auto-deletion (24h from creation)

    TTL: 24 hours (MongoDB TTL index auto-deletes expired docs)
    Typical Size: 1-5 KB per document
    Typical Lifetime: 24 hours
    
    Index Recommendation:
        db.query_cache.create_index([("video_id", 1)])
        db.query_cache.create_index([("user_id", 1)])
        db.query_cache.create_index([("expires_at", 1)], expireAfterSeconds=0)
        db.query_cache.create_index([("query_hash", 1)])
    """

    collection_name = "query_cache"

    @staticmethod
    def create(
        video_id: str,
        user_id: str,
        query: str,
        answer: str,
        mode: str = "ask",
        ttl_seconds: int = 86400,  # 24 hours
    ) -> Dict[str, Any]:
        """
        Create a cached query result document.

        Factory method with TTL support. Uses MD5 hash for fast lookups.

        Args:
            video_id: YouTube video ID being queried
            user_id: User ID making the query
            query: User's question text (will be normalized for hashing)
            answer: AI-generated response
            mode: Chat mode ("ask"/"quiz"/"key_points")
            ttl_seconds: Seconds until auto-delete (default 86400 = 24 hours)

        Returns:
            Dictionary ready for mongodb insert_one()

        Side Effects:
            Logs document creation with hash

        Example:
            >>> question = "What is machine learning?"
            >>> answer = "Machine learning is a subset of AI..."
            >>> doc = QueryCache.create(
            ...     "abc123",
            ...     "user_123",
            ...     question,
            ...     answer,
            ...     mode="ask",
            ...     ttl_seconds=86400
            ... )
            >>> result = db.query_cache.insert_one(doc)
            
        Performance Characteristics:
            - Lookup by query_hash: ~100ms (O(1) indexed)
            - Exact match only (normalized comparison)
            - Auto-expires: MongoDB TTL index deletes after ttl_seconds
            - High query hit rate: ~60-80% for typical sessions
        """
        now = datetime.utcnow()
        query_hash = _hash_query(query)
        
        doc = {
            "_id": ObjectId(),
            "video_id": video_id,
            "user_id": user_id,
            "query_hash": query_hash,
            "query": query,
            "answer": answer,
            "mode": mode,
            "created_at": now,
            "expires_at": now.timestamp() + ttl_seconds,
        }
        
        logger.debug(
            f"Created QueryCache document | "
            f"video_id={video_id} | "
            f"hash={query_hash[:8]}... | "
            f"expires_in={ttl_seconds/3600:.1f}h"
        )
        return doc


class EmbeddingMetadata:
    """
    MongoDB document schema for embedding operation tracking.

    Stores metadata about embedding generation for monitoring and debugging.
    Used to track which embedding model was used and performance stats.

    Fields:
    - _id: MongoDB ObjectId
    - video_id: YouTube video ID
    - model_name: Embedding model ("nomic-embed-text")
    - chunk_count: Number of chunks embedded
    - embedding_dimension: Vector dimensions (768 for nomic-embed-text)
    - faiss_index_path: Disk path to saved FAISS index
    - created_at: ISO timestamp when embedding was generated
    - updated_at: ISO timestamp of last update

    TTL: None (permanent tracking)
    Typical Size: 500 bytes
    Typical Queries: Stats, model tracking
    
    Index Recommendation:
        db.embedding_metadata.create_index([("video_id", 1)])
    """

    collection_name = "embedding_metadata"

    @staticmethod
    def create(
        video_id: str,
        model_name: str,
        chunk_count: int,
        embedding_dimension: int,
        faiss_index_path: str,
    ) -> Dict[str, Any]:
        """
        Create metadata about embeddings for a video.

        Factory method for embedding operation tracking.

        Args:
            video_id: YouTube video ID
            model_name: Embedding model name (e.g., "nomic-embed-text")
            chunk_count: Number of chunks embedded
            embedding_dimension: Vector dimensions (768 for nomic)
            faiss_index_path: File path to saved FAISS index

        Returns:
            Document dict for MongoDB insertion

        Side Effects:
            Logs metadata creation

        Example:
            >>> doc = EmbeddingMetadata.create(
            ...     "abc123",
            ...     "nomic-embed-text",
            ...     15,
            ...     768,
            ...     "./data/faiss/abc123"
            ... )
            >>> result = db.embedding_metadata.insert_one(doc)
        """
        now = datetime.utcnow()
        
        doc = {
            "_id": ObjectId(),
            "video_id": video_id,
            "model_name": model_name,
            "chunk_count": chunk_count,
            "embedding_dimension": embedding_dimension,
            "faiss_index_path": faiss_index_path,
            "created_at": now,
            "updated_at": now,
        }
        
        logger.debug(
            f"Created EmbeddingMetadata | "
            f"video_id={video_id} | "
            f"model={model_name} | "
            f"chunks={chunk_count} | "
            f"dims={embedding_dimension}"
        )
        return doc
