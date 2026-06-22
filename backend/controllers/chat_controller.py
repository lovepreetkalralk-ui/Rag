from flask import session

from backend.controllers.rag_controller import ask_rag
from backend.models.chat_model import ChatModel


def ask_question(payload):
    video_url = (payload.get("video_url") or "").strip()
    question = (payload.get("question") or "").strip()

    raw_mode = (payload.get("mode") or "ask").strip().lower().replace("-", "_").replace(" ", "_")
    mode_aliases = {
        "quiz_generation": "quiz",
        "generate_quiz": "quiz",
        "timestamp": "important_timestamps",
        "timestamps": "important_timestamps",
        "important_timestamp": "important_timestamps",
        "important_time_stamps": "important_timestamps",
    }
    mode = mode_aliases.get(raw_mode, raw_mode)

    allowed_modes = {"ask", "summarize", "key_points", "quiz", "important_timestamps"}

    if not video_url:
        return {"success": False, "message": "YouTube video URL is required"}, 400

    if "youtube.com" not in video_url and "youtu.be" not in video_url:
        return {"success": False, "message": "Please provide a valid YouTube URL"}, 400

    if mode not in allowed_modes:
        return {"success": False, "message": "Invalid mode"}, 400

    if mode == "ask" and not question:
        return {"success": False, "message": "Question is required"}, 400

    user_id = session.get("user_id")
    user_name = session.get("user_name", "User")

    try:
        rag_output = ask_rag(video_url=video_url, question=question, user_id=user_id, mode=mode)
    except RuntimeError as exc:
        message = str(exc)
        transcript_error_markers = (
            "transcript unavailable",
            "transcripts are disabled",
            "could not retrieve a transcript",
        )
        if any(marker in message.lower() for marker in transcript_error_markers):
            return {"success": False, "message": message}, 400
        return {"success": False, "message": message}, 500

    ChatModel.save_chat(
        user_id=user_id,
        user_name=user_name,
        video_url=video_url,
        video_id=rag_output["video_id"],
        question=question if question else mode,
        answer=rag_output["answer"],
        mode=mode,
    )

    return {
        "success": True,
        "message": "Response generated",
        "data": {
            "answer": rag_output["answer"],
            "video_id": rag_output["video_id"],
        },
    }, 200
