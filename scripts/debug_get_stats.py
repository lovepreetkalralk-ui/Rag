import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app import create_app
from backend.controllers.rag_controller_v2 import get_cache_service

app = create_app()
with app.app_context():
    service = get_cache_service()
    vid = 'dQw4w9WgXcQ'
    try:
        stats = service.get_video_stats(vid)
        print('stats:', stats)
    except Exception as e:
        print('error:', repr(e))
