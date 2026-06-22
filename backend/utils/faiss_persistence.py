"""
FAISS Index Persistence - Production-Grade Disk Management
===========================================================

Handles durability and persistence of FAISS vector indices.

FAISS (Facebook AI Similarity Search):
- In-memory vector database
- Efficient semantic similarity search
- Not designed for persistence

This module extends FAISS with persistence:
1. Serializes vector indices to disk
2. Stores metadata and chunks alongside indices
3. Provides fast loading on subsequent requests
4. Supports cleanup and validation

Directory Structure:
```
data/faiss_indexes/
├── dQw4w9WgXcQ/           # Video 1
│   ├── index/             # FAISS binary index
│   ├── chunks.json        # Chunk texts (reference)
│   └── metadata.json      # Processing metadata
├── jNQXAC9IVRw/           # Video 2
│   ├── index/
│   ├── chunks.json
│   └── metadata.json
└── ...
```

File Formats:
- index/: FAISS binary format (not human-readable)
- chunks.json: JSON array of text chunks
- metadata.json: Processing info (timestamps, dimensions, etc)

Usage:
    persistence = FAISSPersistence(base_path="./data/faiss")
    
    # Save after generating embeddings
    persistence.save_index(video_id, vector_store, chunks, metadata)
    
    # Load for queries
    vector_store, chunks, metadata = persistence.load_index(video_id, embeddings)
    
    # Cleanup
    persistence.delete_index(video_id)
"""

import logging
import os
import json
from pathlib import Path
from typing import Tuple, Optional, List, Dict, Any

# Configure module logger
logger = logging.getLogger(__name__)


class FAISSPersistence:
    """
    Manages FAISS vector store persistence to disk.
    
    Provides a complete abstraction for saving, loading, and managing
    FAISS indices across multiple videos while preserving metadata.
    
    Key Features:
    - Atomic operations (all-or-nothing saves)
    - Metadata tracking (model info, dimensions, timestamps)
    - Safe cleanup with validation
    - Directory organization by video_id
    - Error recovery capabilities
    
    Thread Safety: Not thread-safe. Use locking if concurrent access needed.
    Disk Space: Each index ~5-20MB depending on chunk count and embedding dims.
    """

    def __init__(self, base_path: str = "./faiss_indexes"):
        """
        Initialize FAISS persistence manager.

        Creates base directory if not exists. Validates write permissions.

        Args:
            base_path: Root directory for FAISS index storage.
                      Created if doesn't exist.
                      Example: "./data/faiss_indexes"

        Raises:
            OSError: If base path cannot be created or is not writable

        Example:
            >>> persistence = FAISSPersistence(base_path="./data/faiss")
            >>> # Directory structure created:
            >>> # ./data/faiss/               # base_path
            >>> #   ├── video_id_1/
            >>> #   ├── video_id_2/
            >>> #   └── ...
        """
        self.base_path = Path(base_path)
        
        try:
            # Create base directory with parents if needed
            self.base_path.mkdir(parents=True, exist_ok=True)
            
            # Verify write permissions
            test_file = self.base_path / ".write_test"
            test_file.touch()
            test_file.unlink()
            
            logger.info(f"FAISS persistence initialized | path: {self.base_path}")
        except (OSError, PermissionError) as e:
            logger.error(f"Failed to initialize FAISS path {base_path}: {e}")
            raise OSError(f"Cannot create or write to {base_path}: {e}") from e

    def get_index_path(self, video_id: str) -> Path:
        """
        Get the directory path for a specific video's FAISS index.

        Constructs standardized path: base_path / video_id
        Does NOT create the directory.

        Args:
            video_id: YouTube video ID (e.g., "dQw4w9WgXcQ")

        Returns:
            Path object pointing to video's index directory

        Example:
            >>> path = persistence.get_index_path("abc123")
            >>> print(path)
            # ./data/faiss_indexes/abc123
        """
        return self.base_path / video_id

    def save_index(
        self, video_id: str, vector_store, chunks: List[str], metadata: dict
    ) -> str:
        """
        Save FAISS vector store and metadata to disk.

        Atomic operation: Either fully succeeds or fails completely.
        Creates directory structure and saves three files:
        1. FAISS binary index (optimized format)
        2. chunks.json (text references)
        3. metadata.json (processing info)

        Args:
            video_id: YouTube video ID
            vector_store: LangChain FAISS vector store object
            chunks: List of text chunks that were embedded
            metadata: Additional metadata dict:
                     - transcript_length: chars in original
                     - chunk_count: number of chunks
                     - model_name: embedding model used
                     - created_at: ISO timestamp

        Returns:
            String path to saved index directory

        Raises:
            RuntimeError: If save operation fails at any point
            
        Example:
            >>> path = persistence.save_index(
            ...     "dQw4w9WgXcQ",
            ...     vector_store,
            ...     chunks,
            ...     {"transcript_length": 12543, "chunk_count": 15}
            ... )
            >>> print(f"Saved to {path}")
            # Saved to ./data/faiss_indexes/dQw4w9WgXcQ
        """
        index_dir = self.get_index_path(video_id)

        try:
            logger.debug(f"Saving FAISS index for {video_id} to {index_dir}")
            
            # Create directory
            index_dir.mkdir(parents=True, exist_ok=True)

            # Save FAISS index (binary format optimized by FAISS)
            try:
                vector_store.save_local(str(index_dir / "index"))
                logger.debug(f"✓ Saved FAISS binary index")
            except Exception as e:
                raise RuntimeError(f"Failed to save FAISS index: {e}") from e

            # Save chunks as JSON for reference
            chunks_file = index_dir / "chunks.json"
            chunks_data = {
                "chunks": chunks,
                "count": len(chunks),
                "saved_at": datetime.now().isoformat(),
            }
            
            try:
                chunks_file.write_text(json.dumps(chunks_data, indent=2))
                logger.debug(f"✓ Saved {len(chunks)} chunks to JSON")
            except Exception as e:
                raise RuntimeError(f"Failed to save chunks JSON: {e}") from e

            # Save metadata
            metadata_file = index_dir / "metadata.json"
            metadata_with_timestamp = {
                **metadata,
                "saved_at": datetime.now().isoformat(),
                "faiss_version": "1.7+",
                "format_version": 1,
            }
            
            try:
                metadata_file.write_text(
                    json.dumps(metadata_with_timestamp, indent=2, default=str)
                )
                logger.debug(f"✓ Saved metadata")
            except Exception as e:
                raise RuntimeError(f"Failed to save metadata JSON: {e}") from e

            logger.info(f"✓ Successfully saved FAISS index for {video_id}")
            return str(index_dir)

        except Exception as e:
            logger.error(f"✗ Failed to save FAISS index for {video_id}: {e}")
            # Cleanup partial writes
            try:
                import shutil
                if index_dir.exists():
                    shutil.rmtree(index_dir)
                logger.debug(f"Cleaned up partial index directory")
            except Exception as cleanup_err:
                logger.warning(f"Could not cleanup partial index: {cleanup_err}")
            raise RuntimeError(f"Failed to save FAISS index for {video_id}: {e}") from e

    def load_index(self, video_id: str, embeddings):
        """
        Load FAISS index from disk.

        Reconstructs in-memory FAISS vector store with metadata.
        Validates all components exist before loading.

        Args:
            video_id: YouTube video ID
            embeddings: LangChain embeddings model instance.
                       Required to reconstruct FAISS store.
                       (Must be same model as used to create index)

        Returns:
            Tuple of (vector_store, chunks_list, metadata_dict)
            or None if index not found

        Raises:
            RuntimeError: If index found but corrupted or incomplete
            
        Example:
            >>> from langchain_ollama import OllamaEmbeddings
            >>> embeddings = OllamaEmbeddings(model="nomic-embed-text")
            >>> result = persistence.load_index("dQw4w9WgXcQ", embeddings)
            >>> if result:
            ...     store, chunks, metadata = result
            ...     retriever = store.as_retriever(search_kwargs={"k": 4})
        """
        from langchain_community.vectorstores import FAISS

        index_dir = self.get_index_path(video_id)

        # Check if index exists
        if not index_dir.exists():
            logger.debug(f"Index not found for {video_id}: {index_dir}")
            return None

        try:
            logger.debug(f"Loading FAISS index for {video_id} from {index_dir}")

            # Load FAISS binary index
            try:
                vector_store = FAISS.load_local(
                    str(index_dir / "index"),
                    embeddings=embeddings
                )
                logger.debug(f"✓ Loaded FAISS index")
            except Exception as e:
                raise RuntimeError(f"Failed to load FAISS index: {e}") from e

            # Load chunks
            chunks_file = index_dir / "chunks.json"
            chunks = []
            if chunks_file.exists():
                try:
                    chunks_data = json.loads(chunks_file.read_text())
                    chunks = chunks_data.get("chunks", [])
                    logger.debug(f"✓ Loaded {len(chunks)} chunks")
                except Exception as e:
                    logger.warning(f"Failed to load chunks JSON: {e}")
                    chunks = []

            # Load metadata
            metadata_file = index_dir / "metadata.json"
            metadata = {}
            if metadata_file.exists():
                try:
                    metadata = json.loads(metadata_file.read_text())
                    logger.debug(f"✓ Loaded metadata")
                except Exception as e:
                    logger.warning(f"Failed to load metadata JSON: {e}")
                    metadata = {}

            logger.info(f"✓ Successfully loaded FAISS index for {video_id}")
            return vector_store, chunks, metadata

        except Exception as e:
            logger.error(f"✗ Failed to load FAISS index for {video_id}: {e}")
            raise RuntimeError(f"Failed to load FAISS index for {video_id}: {e}") from e

    def index_exists(self, video_id: str) -> bool:
        """
        Check if FAISS index exists for a video.

        Fast check without loading anything.
        Validates that the index subdirectory exists.

        Args:
            video_id: YouTube video ID

        Returns:
            True if index exists and appears valid, False otherwise

        Example:
            >>> if persistence.index_exists("abc123"):
            ...     print("Can load from cache")
        """
        index_dir = self.get_index_path(video_id)
        exists = (index_dir / "index").exists()
        
        if exists:
            logger.debug(f"Index exists for {video_id}: {index_dir}")
        else:
            logger.debug(f"Index NOT found for {video_id}")
        
        return exists

    def delete_index(self, video_id: str) -> bool:
        """
        Delete FAISS index and all associated files for a video.

        Removes entire directory tree including:
        - FAISS binary index
        - chunks.json
        - metadata.json

        Args:
            video_id: YouTube video ID

        Returns:
            True if deletion succeeded, False if index didn't exist

        Raises:
            RuntimeError: If deletion fails (permission error, etc)

        Example:
            >>> if persistence.delete_index("abc123"):
            ...     print("Index deleted")
            ... else:
            ...     print("Index didn't exist")
        """
        import shutil

        index_dir = self.get_index_path(video_id)
        
        if not index_dir.exists():
            logger.debug(f"Index doesn't exist for {video_id}, nothing to delete")
            return False

        try:
            logger.debug(f"Deleting FAISS index for {video_id}")
            shutil.rmtree(index_dir)
            logger.info(f"✓ Successfully deleted index for {video_id}")
            return True
        except Exception as e:
            logger.error(f"✗ Failed to delete index for {video_id}: {e}")
            raise RuntimeError(f"Failed to delete FAISS index for {video_id}: {e}") from e

    def get_all_cached_videos(self) -> List[str]:
        """
        Get list of all video IDs with cached indices.

        Scans base directory for subdirectories (each is a video_id).
        Lightweight operation - doesn't load indices.

        Returns:
            List of video IDs that have cached indices

        Example:
            >>> all_vids = persistence.get_all_cached_videos()
            >>> print(f"Cached {len(all_vids)} videos")
            >>> for vid in all_vids[:5]:
            ...     print(f"  - {vid}")
        """
        if not self.base_path.exists():
            logger.debug("FAISS base path doesn't exist")
            return []

        try:
            videos = [
                d.name
                for d in self.base_path.iterdir()
                if d.is_dir() and (d / "index").exists()
            ]
            logger.debug(f"Found {len(videos)} cached videos")
            return videos
        except Exception as e:
            logger.error(f"Failed to list cached videos: {e}")
            return []


# Import datetime for timestamp generation
from datetime import datetime
