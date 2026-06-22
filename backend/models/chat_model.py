from datetime import datetime, timezone

from backend.db import get_db


class ChatModel:
    @staticmethod
    def save_chat(user_id, user_name, video_url, video_id, question, answer, mode="ask"):
        db = get_db()
        doc = {
            "user_id": user_id,
            "user_name": user_name,
            "video_url": video_url,
            "video_id": video_id,
            "question": question,
            "answer": answer,
            "mode": mode,
            "created_at": datetime.now(timezone.utc),
        }
        db.chat_history.insert_one(doc)

    @staticmethod
    def get_history_for_user(user_id, limit=50):
        db = get_db()
        items = (
            db.chat_history.find({"user_id": user_id})
            .sort("created_at", -1)
            .limit(limit)
        )
        result = []
        for item in items:
            item["_id"] = str(item["_id"])
            item["created_at"] = item["created_at"].isoformat()
            result.append(item)
        return result

    @staticmethod
    def get_stats_for_user(user_id):
        db = get_db()
        total_queries = db.chat_history.count_documents({"user_id": user_id})
        videos_processed = len(db.chat_history.distinct("video_id", {"user_id": user_id}))
        return {
            "total_queries": total_queries,
            "videos_processed": videos_processed,
        }


def save_chat(user_id, video_url, video_id, question, answer, mode="ask"):
    """
    Compatibility wrapper used by v2 controllers.

    Accepts the simplified signature (no user_name) and delegates
    to `ChatModel.save_chat`, passing a placeholder user_name if not available.
    """
    user_name = None
    ChatModel.save_chat(user_id, user_name, video_url, video_id, question, answer, mode)