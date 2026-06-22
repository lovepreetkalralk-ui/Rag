"""
Migration Guide & Integration Examples
Shows how to transition from old RAG controller to optimized v2
"""

# ============================================================================
# OPTION 1: Complete Migration (Recommended)
# ============================================================================

# Before (old rag_controller.py):
# from backend.controllers.rag_controller import ask_rag
#
# result = ask_rag(video_url, question, user_id, mode)

# After (optimized rag_controller_v2.py):
# from backend.controllers.rag_controller_v2 import ask_rag
#
# result = ask_rag(video_url, question, user_id, mode)
# # Same API signature, but with caching benefits!


# ============================================================================
# OPTION 2: Gradual Migration (Backward Compatibility)
# ============================================================================

# Create wrapper in backend/controllers/rag_controller.py:

"""
# In rag_controller.py - ADD THIS:

# Import v2 implementation
from backend.controllers.rag_controller_v2 import ask_rag as ask_rag_v2

# Wrapper for backward compatibility
def ask_rag(video_url, question, user_id, mode="ask"):
    '''
    Wrapper for backward compatibility.
    Delegates to v2 implementation with caching.
    '''
    return ask_rag_v2(video_url, question, user_id, mode)

# Keep other functions for compatibility
def get_video_id(url):
    from backend.controllers.rag_controller_v2 import get_video_id as get_video_id_v2
    return get_video_id_v2(url)
"""


# ============================================================================
# OPTION 3: Feature-by-Feature Integration  
# ============================================================================

"""
Use specific functions as needed:

from backend.controllers.rag_controller_v2 import (
    process_video,              # Pre-process a video
    generate_summary,           # Get/generate cached summary
    generate_quiz,              # Get/generate cached quiz
    generate_key_points,        # Get/generate cached key points
    chat_with_video,            # Query with caching
    get_cache_service,          # Access cache service directly
)

# Example: Process video once for user
def handle_video_upload(video_url, user_id):
    result = process_video(video_url, user_id)
    if result['success']:
        video_id = result['video_id']
        # Store in user's video list
        return video_id
    else:
        raise Exception(result['message'])

# Example: Get multiple cached items
def fetch_video_summary_and_quiz(video_url, user_id):
    summary = generate_summary(video_url, user_id)
    quiz = generate_quiz(video_url, user_id)
    return {'summary': summary, 'quiz': quiz}

# Example: Direct cache access
def check_cache_before_processing(video_url):
    service = get_cache_service()
    video_id = service.get_video_id(video_url)
    stats = service.get_video_stats(video_id)
    
    if stats['cached']:
        print(f"Video cached! {stats['chunk_count']} chunks, {stats['generated_content']}")
        return True
    else:
        print("Video not cached, will be processed on first query")
        return False
"""


# ============================================================================
# EXAMPLE 1: Simple Query with Caching
# ============================================================================

from backend.controllers.rag_controller_v2 import ask_rag

def simple_query_example():
    video_url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    question = "What is this video about?"
    user_id = "user123"
    mode = "ask"
    
    result = ask_rag(video_url, question, user_id, mode)
    print(result['answer'])
    # Output: "This video is about..."
    # On first call: ~20s (processes video)
    # On second call: <2s (uses cache)


# ============================================================================
# EXAMPLE 2: Generate Quiz (Cached)
# ============================================================================

from backend.controllers.rag_controller_v2 import generate_quiz

def quiz_example():
    video_url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    user_id = "user123"
    
    # First call: generates and caches quiz (~5s)
    quiz1 = generate_quiz(video_url, user_id)
    
    # Second call: returns cached quiz (<0.1s)
    quiz2 = generate_quiz(video_url, user_id)
    
    assert quiz1 == quiz2  # Same content
    print("Quiz retrieved from cache!")


# ============================================================================
# EXAMPLE 3: Check Cache Status
# ============================================================================

from backend.services.video_cache_service import VideoCacheService

def cache_status_example():
    service = VideoCacheService()
    video_url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    video_id = service.get_video_id(video_url)
    
    stats = service.get_video_stats(video_id)
    
    if stats['cached']:
        print(f"""
        Video: {video_id}
        Transcript length: {stats['transcript_length']} chars
        Chunks: {stats['chunk_count']}
        Pre-generated content: {', '.join(stats['generated_content'])}
        Cached since: {stats['created_at']}
        """)
    else:
        print("Video not cached yet. Process it with first query.")


# ============================================================================
# EXAMPLE 4: Batch Processing
# ============================================================================    

from backend.controllers.rag_controller_v2 import process_video

def batch_process_videos():
    """Pre-process multiple videos for faster queries"""
    
    videos = [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://www.youtube.com/watch?v=jNQXAC9IVRw",
        "https://www.youtube.com/watch?v=ZZ5LpwO-An4",
    ]
    user_id = "admin"
    
    for video_url in videos:
        result = process_video(video_url, user_id)
        if result['success']:
            print(f"✓ Processed {result['video_id']} ({result['chunks_count']} chunks)")
        else:
            print(f"✗ Failed to process: {result['error']}")


# ============================================================================
# EXAMPLE 5: Cache Invalidation
# ============================================================================

from backend.services.video_cache_service import VideoCacheService

def update_video_cache():
    """Rebuild cache for outdated video"""
    
    service = VideoCacheService()
    video_url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    user_id = "user123"
    
    video_id = service.get_video_id(video_url)
    
    # Check if cache is stale (e.g., 30 days old)
    stats = service.get_video_stats(video_id)
    if stats['cached']:
        from datetime import datetime, timedelta
        created = stats['created_at']
        if (datetime.utcnow() - created).days > 30:
            print(f"Cache is stale, clearing...")
            service.invalidate_cache(video_id)
    
    # Next query will regenerate cache
    from backend.controllers.rag_controller_v2 import ask_rag
    result = ask_rag(video_url, "What is this?", user_id)
    print(result['answer'])


# ============================================================================
# EXAMPLE 6: Multi-mode Processing (Dashboard)
# ============================================================================

from backend.controllers.rag_controller_v2 import (
    generate_summary,
    generate_key_points,
    generate_quiz,
)

def dashboard_full_analysis(video_url, user_id):
    """Generate all content types for a video (with caching)"""
    
    print("Generating analysis...")
    
    # First call to any mode processes video and caches embeddings
    # Subsequent calls use cached embeddings
    
    summary = generate_summary(video_url, user_id)
    print(f"✓ Summary ({len(summary)} chars)")
    
    key_points = generate_key_points(video_url, user_id)
    print(f"✓ Key Points ({len(key_points)} chars)")
    
    quiz = generate_quiz(video_url, user_id)
    print(f"✓ Quiz ({len(quiz)} chars)")
    
    return {
        'summary': summary,
        'key_points': key_points,
        'quiz': quiz,
    }
    # Total time: ~30s first run, ~3s if partially cached


# ============================================================================
# EXAMPLE 7: Error Handling
# ============================================================================

def error_handling_example():
    from backend.controllers.rag_controller_v2 import ask_rag
    
    try:
        result = ask_rag(
            video_url="https://www.youtube.com/invalid",
            question="What is this?",
            user_id="user123"
        )
    except ValueError as e:
        print(f"Input validation error: {e}")
        # Handle: missing URL, invalid mode, etc.
    except RuntimeError as e:
        print(f"Processing error: {e}")
        # Handle: transcript disabled, embedding failures, etc.


# ============================================================================
# EXAMPLE 8: API Integration (Flask Route)
# ============================================================================

from flask import Blueprint, request, jsonify, session
from backend.controllers.chat_controller_v2 import ask_question

chat_bp = Blueprint("chat", __name__, url_prefix="/")

@chat_bp.post("/ask")
def ask():
    """Handle chat requests with automatic caching"""
    
    if 'user_id' not in session:
        return jsonify({"success": False, "message": "Unauthorized"}), 401
    
    payload = request.get_json() or {}
    response, status = ask_question(payload)
    return jsonify(response), status


# Usage from frontend:
javascript_example = """
// First request (processes video, ~20s)
const response1 = await fetch('/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
        video_url: 'https://youtube.com/watch?v=dQw4w9WgXcQ',
        question: 'What is this about?',
        mode: 'ask'
    })
});
const result1 = await response1.json();
console.log(result1.data.answer);

// Second request (same video, <2s from cache)
const response2 = await fetch('/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
        video_url: 'https://youtube.com/watch?v=dQw4w9WgXcQ',
        question: 'What are key points?',
        mode: 'key_points'
    })
});
const result2 = await response2.json();
console.log(result2.data.answer);  // Fast!
"""


if __name__ == "__main__":
    # Run examples if executed directly
    print("=== CACHING OPTIMIZATION EXAMPLES ===\n")
    
    print("1. Simple Query with Auto-Caching:")
    simple_query_example()
    
    print("\n2. Quiz Generation (Cached):")
    quiz_example()
    
    print("\n3. Cache Status Check:")
    cache_status_example()
    
    # Uncomment to run batch processing example:
    # batch_process_videos()
