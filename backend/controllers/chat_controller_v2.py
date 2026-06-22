"""
Chat Request Handler - HTTP Endpoint Layer with Caching Optimization
=====================================================================

Compatibility controller used by the Flask routes.
"""

import logging
import uuid
import time
from flask import session

from backend.controllers.rag_controller_v2 import (
    chat_with_video,
    generate_key_points,
    generate_quiz,
    generate_summary,
    get_cache_service,
    process_video_async,
)
from backend.models.chat_model import save_chat

logger = logging.getLogger(__name__)

_ALLOWED_MODES = {"ask", "summarize", "key_points", "quiz", "important_timestamps"}
_MODE_ALIASES = {
    "quiz_generation": "quiz",
    "generate_quiz": "quiz",
    "timestamp": "important_timestamps",
    "timestamps": "important_timestamps",
    "important_timestamp": "important_timestamps",
    "important_time_stamps": "important_timestamps",
}


def _normalize_mode(raw_mode: str) -> str:
    normalized = (raw_mode or "ask").strip().lower().replace("-", "_").replace(" ", "_")
    return _MODE_ALIASES.get(normalized, normalized)


def _get_user_id():
    return session.get("user_id")


def _get_video_id(video_url: str) -> str:
    service = get_cache_service()
    return service.get_video_id(video_url)


def _save_chat(user_id: str, video_url: str, video_id: str, question: str, answer: str, mode: str) -> None:
    try:
        save_chat(user_id, video_url, video_id, question, answer, mode)
    except Exception:
        logger.debug("Failed to save chat history", exc_info=True)


def ask_question(payload):
    request_id = str(uuid.uuid4())
    start_ts = time.time()
    user_id = _get_user_id()
    if not user_id:
        logger.warning("%s Unauthorized request (no user_id in session)", request_id)
        return {"success": False, "message": "Unauthorized"}, 401

    video_url = (payload.get("video_url") or "").strip()
    question = (payload.get("question") or "").strip()
    mode = _normalize_mode(payload.get("mode") or "ask")

    if not video_url:
        return {"success": False, "message": "Video URL is required"}, 400
    if mode not in _ALLOWED_MODES:
        return {"success": False, "message": f"Invalid mode: {mode}"}, 400
    if mode == "ask" and not question:
        return {"success": False, "message": "Question is required for 'ask' mode"}, 400

    video_id = _get_video_id(video_url)
    service = get_cache_service()
    logger.info("%s ask_question start user=%s video_url=%s video_id=%s mode=%s qlen=%d", request_id, user_id, video_url, video_id, mode, len(question))

    try:
        stats = service.get_video_stats(video_id)
    except Exception as exc:
        logger.error("Failed to read cache stats for %s: %s", video_id, exc, exc_info=True)
        stats = {"cached": False, "video_id": video_id}

    if not stats.get("cached"):
        logger.info("%s Video %s is not cached; starting background preprocessing", request_id, video_id)
        try:
            reserved = service.reserve_processing(video_id, video_url, user_id)
            if reserved:
                process_video_async(video_url, user_id)
        except Exception as exc:
            logger.error("Failed to start background preprocessing for %s: %s", video_id, exc, exc_info=True)
            return {"success": False, "message": str(exc)}, 500

        progress = service.read_progress(video_id) or {
            "percent": 0,
            "step": stats.get("processing_status", "pending") or "pending",
        }

        logger.info("%s Returning 202 processing started for video=%s", request_id, video_id)
        return {
            "success": True,
            "message": "Processing started in the background. Please try again once the cache is ready.",
            "data": {
                "video_id": video_id,
                "mode": mode,
                "status": "processing",
                "progress": progress,
            },
        }, 202

    # FIX: this block was previously nested one level deeper, inside the
    # "if not stats.get('cached')" block above, making it unreachable
    # (the unconditional 202 return above it always exited first).
    # It now correctly runs only when the video IS already cached.
    try:
        if mode == "summarize":
            answer = generate_summary(video_url, user_id)
        elif mode == "key_points":
            answer = generate_key_points(video_url, user_id)
        elif mode == "quiz":
            answer = generate_quiz(video_url, user_id)
        elif mode == "important_timestamps":
            result = chat_with_video(
                video_url,
                "Extract important moments from the transcript with timestamps",
                user_id,
                mode="important_timestamps",
            )
            answer = result.get("answer") if isinstance(result, dict) else str(result)
        else:
            result = chat_with_video(video_url, question, user_id, mode="ask")
            answer = result.get("answer") if isinstance(result, dict) else str(result)

        _save_chat(user_id, video_url, video_id, question or mode, answer, mode)
        elapsed = time.time() - start_ts
        logger.info("%s Ask completed for video=%s mode=%s elapsed=%.2fs", request_id, video_id, mode, elapsed)
        return {
            "success": True,
            "data": {
                "answer": answer,
                "video_id": video_id,
                "mode": mode,
            },
        }, 200
    except Exception as exc:
        message = str(exc)
        logger.error("Ask request failed: %s", message, exc_info=True)
        lowered = message.lower()
        if "transcript" in lowered and ("disable" in lowered or "unavailable" in lowered):
            return {
                "success": False,
                "message": "This video has transcripts disabled. Please try a different video.",
            }, 400
        return {"success": False, "message": message}, 500


def get_video_cache_stats(payload):
    user_id = _get_user_id()
    if not user_id:
        return {"success": False, "message": "Unauthorized"}, 401

    video_url = (payload.get("video_url") or "").strip()
    if not video_url:
        return {"success": False, "message": "Video URL is required"}, 400

    try:
        service = get_cache_service()
        video_id = service.get_video_id(video_url)
        stats = service.get_video_stats(video_id)
        return {
            "success": True,
            "data": {
                "video_id": video_id,
                "cache_stats": stats,
            },
        }, 200
    except Exception as exc:
        logger.error("Failed to get cache stats: %s", exc, exc_info=True)
        return {"success": False, "message": str(exc)}, 500


def get_video_progress(payload):
    user_id = _get_user_id()
    if not user_id:
        return {"success": False, "message": "Unauthorized"}, 401

    video_url = (payload.get("video_url") or "").strip()
    if not video_url:
        return {"success": False, "message": "Video URL is required"}, 400

    try:
        service = get_cache_service()
        video_id = service.get_video_id(video_url)
        progress = service.read_progress(video_id)
        if not progress:
            stats = service.get_video_stats(video_id)
            if stats.get("cached"):
                progress = {"percent": 100, "step": "ready", "details": {"status": "cached"}}
            else:
                progress = {
                    "percent": 0,
                    "step": stats.get("processing_status", "pending") or "pending",
                }
        return {"success": True, "data": {"video_id": video_id, "progress": progress}}, 200
    except Exception as exc:
        logger.error("Failed to read progress: %s", exc, exc_info=True)
        return {"success": False, "message": str(exc)}, 500


def preprocess_video(payload):
    user_id = _get_user_id()
    if not user_id:
        return {"success": False, "message": "Unauthorized"}, 401

    video_url = (payload.get("video_url") or "").strip()
    if not video_url:
        return {"success": False, "message": "Video URL is required"}, 400

    try:
        service = get_cache_service()
        video_id = service.get_video_id(video_url)
        if not service.reserve_processing(video_id, video_url, user_id):
            return {
                "success": True,
                "data": {
                    "video_id": video_id,
                    "status": "processing",
                    "message": "Already processing",
                },
            }, 200

        result = process_video_async(video_url, user_id)
        return {"success": True, "data": result}, 200
    except Exception as exc:
        logger.error("Failed to start preprocess: %s", exc, exc_info=True)
        return {"success": False, "message": str(exc)}, 500


def clear_video_cache(payload):
    user_id = _get_user_id()
    if not user_id:
        return {"success": False, "message": "Unauthorized"}, 401

    video_url = (payload.get("video_url") or "").strip()
    if not video_url:
        return {"success": False, "message": "Video URL is required"}, 400

    try:
        service = get_cache_service()
        video_id = service.get_video_id(video_url)
        service.invalidate_cache(video_id)
        return {"success": True, "message": f"Cache cleared for video {video_id}"}, 200
    except Exception as exc:
        logger.error("Failed to clear cache: %s", exc, exc_info=True)
        return {"success": False, "message": str(exc)}, 500