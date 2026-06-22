"""
Deployment & Configuration Checklist for Optimized RAG System
Complete setup instructions and verification steps
"""

# ============================================================================
# 1. DIRECTORY STRUCTURE SETUP
# ============================================================================

import os
from pathlib import Path

def create_directory_structure():
    """Create all required directories"""
    
    dirs = [
        "backend/services",
        "backend/utils",
        "data/faiss_indexes",
        "logs",
    ]
    
    for dir_path in dirs:
        Path(dir_path).mkdir(parents=True, exist_ok=True)
        print(f"✓ Created {dir_path}")


# ============================================================================
# 2. DEPENDENCY VERIFICATION
# ============================================================================

def verify_dependencies():
    """Check all required packages are installed"""
    
    required = {
        'flask': '2.0+',
        'pymongo': '4.0+',
        'python-dotenv': '0.19+',
        'langchain': '0.1+',
        'langchain-ollama': '0.1+',
        'langchain-community': '0.1+',
        'langchain-text-splitters': '0.0+',
        'faiss-cpu': '1.7+ or faiss-gpu',
        'youtube-transcript-api': '0.6+',
        'werkzeug': '2.0+',
    }
    
    try:
        for package, version in required.items():
            __import__(package.replace('-', '_'))
            print(f"✓ {package} ({version})")
    except ImportError as e:
        print(f"✗ Missing: {package}")
        return False
    
    return True


# ============================================================================
# 3. ENVIRONMENT CONFIGURATION
# ============================================================================

env_template = """
# Application
FLASK_ENV=production
SECRET_KEY=your-secret-key-change-me

# Database
MONGO_URI=mongodb://localhost:27017
MONGO_DB_NAME=yt_rag_chatbot

# Ollama Configuration
OLLAMA_CHAT_MODEL=llama2
OLLAMA_EMBED_MODEL=nomic-embed-text
OLLAMA_BASE_URL=http://localhost:11434

# Cache Configuration
FAISS_INDEX_PATH=./data/faiss_indexes
QUERY_CACHE_TTL=86400
GENERATED_CONTENT_CACHE_TTL=2592000

# Feature Flags
ENABLE_EMBEDDING_CACHE=true
ENABLE_QUERY_CACHE=true
ENABLE_GENERATED_CONTENT_CACHE=true

# Logging
LOG_LEVEL=INFO
LOG_FILE=./logs/app.log
"""

def create_env_file(env_path=".env"):
    """Create .env file from template if not exists"""
    
    if not os.path.exists(env_path):
        with open(env_path, 'w') as f:
            f.write(env_template)
        print(f"✓ Created {env_path} (configure values manually)")
    else:
        print(f"✓ {env_path} already exists")


# ============================================================================
# 4. MONGODB SETUP
# ============================================================================

def setup_mongodb_indexes():
    """Create recommended indexes in MongoDB"""
    
    from pymongo import MongoClient
    from backend.config import Config
    
    try:
        client = MongoClient(Config.MONGO_URI)
        db = client[Config.MONGO_DB_NAME]
        
        # video_cache indexes
        db['video_cache'].create_index('video_id', unique=True)
        db['video_cache'].create_index('user_id')
        db['video_cache'].create_index('created_at', direction=-1)
        print("✓ Created video_cache indexes")
        
        # generated_content indexes
        db['generated_content'].create_index([('video_id', 1), ('content_type', 1)], unique=True)
        db['generated_content'].create_index('user_id')
        print("✓ Created generated_content indexes")
        
        # query_cache indexes (with TTL for automatic expiration)
        db['query_cache'].create_index([('video_id', 1), ('query_hash', 1)])
        db['query_cache'].create_index(
            'expires_at',
            expireAfterSeconds=0  # Delete when expires_at timestamp is reached
        )
        print("✓ Created query_cache indexes (with TTL)")
        
        # embedding_metadata indexes
        db['embedding_metadata'].create_index('video_id', unique=True)
        print("✓ Created embedding_metadata indexes")
        
        client.close()
        return True
    except Exception as e:
        print(f"✗ MongoDB setup failed: {e}")
        return False


# ============================================================================
# 5. OLLAMA SETUP VERIFICATION
# ============================================================================

def verify_ollama():
    """Check Ollama service and models are available"""
    
    import subprocess
    import requests
    
    try:
        # Check Ollama service is running
        response = requests.get("http://localhost:11434/api/tags", timeout=5)
        if response.status_code == 200:
            models = response.json().get('models', [])
            model_names = {m['name'] for m in models}
            
            required_models = {'llama2', 'nomic-embed-text'}
            if required_models.issubset(model_names):
                print("✓ Ollama service running with required models")
                return True
            else:
                missing = required_models - model_names
                print(f"✗ Missing Ollama models: {missing}")
                print("  Run: ollama pull llama2")
                print("       ollama pull nomic-embed-text")
                return False
        else:
            print("✗ Ollama service not responding")
            return False
    except requests.ConnectionError:
        print("✗ Cannot connect to Ollama (http://localhost:11434)")
        print("  Start Ollama with: ollama serve")
        return False
    except Exception as e:
        print(f"✗ Ollama verification failed: {e}")
        return False


# ============================================================================
# 6. FILE STRUCTURE VERIFICATION
# ============================================================================

def verify_file_structure():
    """Check all required Python modules exist"""
    
    required_files = [
        "backend/services/video_cache_service.py",
        "backend/utils/faiss_persistence.py",
        "backend/models/cache_models.py",
        "backend/controllers/rag_controller_v2.py",
        "backend/controllers/chat_controller_v2.py",
    ]
    
    all_exist = True
    for file_path in required_files:
        if os.path.exists(file_path):
            print(f"✓ {file_path}")
        else:
            print(f"✗ Missing: {file_path}")
            all_exist = False
    
    return all_exist


# ============================================================================
# 7. INITIALIZATION ORDER
# ============================================================================

init_checklist = """
SETUP SEQUENCE (In Order):

1. ✓ Create directory structure
   mkdir -p backend/services backend/utils data/faiss_indexes

2. ✓ Install dependencies
   pip install -r requirements.txt

3. ✓ Create .env file and configure
   Copy values for MONGO_URI, OLLAMA_BASE_URL, etc.

4. ✓ Verify Ollama is running
   ollama serve
   ollama pull llama2
   ollama pull nomic-embed-text

5. ✓ Verify MongoDB is running
   mongod

6. ✓ Add Python modules to backend
   - backend/services/video_cache_service.py
   - backend/utils/faiss_persistence.py
   - backend/models/cache_models.py
   - backend/controllers/rag_controller_v2.py
   - backend/controllers/chat_controller_v2.py

7. ✓ Setup MongoDB indexes
   python -c "from deployment_checklist import setup_mongodb_indexes; setup_mongodb_indexes()"

8. ✓ Update Flask app initialization
   In backend/app.py, add cache service initialization

9. ✓ Update routes to use v2 controllers
   In backend/routes/chat_routes.py, import from chat_controller_v2

10. ✓ Start Flask server
    python run.py

11. ✓ Test with curl
    curl -X POST http://localhost:5000/ask \\
      -H "Content-Type: application/json" \\
      -d '{
        "video_url": "https://youtube.com/watch?v=dQw4w9WgXcQ",
        "question": "What is this?",
        "mode": "ask"
      }'
"""


# ============================================================================
# 8. FLASK APP UPDATE
# ============================================================================

flask_app_update = """
# In backend/app.py, add:

from flask import Flask
from backend.config import Config
from backend.db import init_db
from backend.routes.auth_routes import auth_bp
from backend.routes.chat_routes import chat_bp
from backend.routes.dashboard_routes import dashboard_bp
from backend.routes.history_routes import history_bp
from backend.routes.page_routes import pages_bp

# NEW: Import cache service
from backend.services.video_cache_service import VideoCacheService

def create_app():
    app = Flask(__name__, template_folder="../templates", static_folder="../static")
    app.config.from_object(Config)

    init_db(app)

    # NEW: Initialize cache service as app extension
    app.cache_service = VideoCacheService()

    app.register_blueprint(auth_bp)
    app.register_blueprint(chat_bp)
    app.register_blueprint(history_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(pages_bp)

    @app.get("/health")
    def health():
        return {"success": True, "message": "Server is running"}, 200

    return app
"""


# ============================================================================
# 9. CHAT ROUTES UPDATE
# ============================================================================

chat_routes_update = """
# In backend/routes/chat_routes.py, replace with:

from flask import Blueprint, request, jsonify, session
from backend.controllers.chat_controller_v2 import (
    ask_question,
    get_video_cache_stats,
    clear_video_cache,
)

chat_bp = Blueprint("chat", __name__, url_prefix="/")

@chat_bp.post("/ask")
def ask():
    '''Handle chat requests with caching optimization'''
    if 'user_id' not in session:
        return jsonify({"success": False, "message": "Unauthorized"}), 401
    
    payload = request.get_json() or {}
    response, status = ask_question(payload)
    return jsonify(response), status

@chat_bp.post("/cache-stats")
def cache_stats():
    '''Check cache status for a video'''
    if 'user_id' not in session:
        return jsonify({"success": False, "message": "Unauthorized"}), 401
    
    payload = request.get_json() or {}
    response, status = get_video_cache_stats(payload)
    return jsonify(response), status

@chat_bp.post("/clear-cache")
def clear_cache():
    '''Clear cache for a video'''
    if 'user_id' not in session:
        return jsonify({"success": False, "message": "Unauthorized"}), 401
    
    payload = request.get_json() or {}
    response, status = clear_video_cache(payload)
    return jsonify(response), status
"""


# ============================================================================
# 10. COMPLETE VERIFICATION FUNCTION
# ============================================================================

def run_complete_verification():
    """Run all verification checks"""
    
    print("=" * 60)
    print("RUNNING COMPLETE SETUP VERIFICATION")
    print("=" * 60)
    
    checks = [
        ("Directory Structure", verify_file_structure),
        ("Dependencies", verify_dependencies),
        ("MongoDB Connection", lambda: setup_mongodb_indexes()),
        ("Ollama Service", verify_ollama),
    ]
    
    results = []
    for check_name, check_func in checks:
        print(f"\n>>> {check_name}...")
        try:
            result = check_func()
            results.append((check_name, result))
        except Exception as e:
            print(f"✗ {check_name} check failed: {e}")
            results.append((check_name, False))
    
    print("\n" + "=" * 60)
    print("VERIFICATION SUMMARY")
    print("=" * 60)
    for check_name, result in results:
        status = "✓ PASS" if result else "✗ FAIL"
        print(f"{status}: {check_name}")
    
    all_passed = all(r for _, r in results)
    if all_passed:
        print("\n✓ All checks passed! Ready to deploy.")
    else:
        print("\n✗ Some checks failed. Review errors above.")
    
    return all_passed


# ============================================================================
# 11. PRODUCTION DEPLOYMENT TIPS
# ============================================================================

production_tips = """
PRODUCTION DEPLOYMENT CHECKLIST:

☐ Performance
  - Set FLASK_ENV=production
  - Use gunicorn with 4+ workers
  - Enable Redis for distributed caching
  - Set up database connection pooling

☐ Security
  - Change SECRET_KEY in .env
  - Use HTTPS for all connections
  - Enable MongoDB authentication
  - Set proper file permissions on ./data/faiss_indexes

☐ Monitoring
  - Log to file: ./logs/app.log
  - Set up log rotation
  - Monitor MongoDB disk usage (FAISS indices)
  - Use APM (Sentry, DataDog) for error tracking

☐ Scaling
  - FAISS indices are file-based (shared stroage needed in multi-server)
  - Consider Redis or memcached for query cache
  - Use MongoDB replication for HA
  - Pre-cache popular videos during off-hours

☐ Maintenance
  - Delete old FAISS indices (30+ days)
  - Analyze MongoDB query_cache TTL
  - Monitor embedding generation time
  - Update Ollama models regularly

☐ Backup
  - Backup MongoDB regularly
  - Backup ./data/faiss_indexes
  - Test recovery procedures
  - Document disaster recovery plan
"""


if __name__ == "__main__":
    # Run when executed directly
    create_directory_structure()
    create_env_file()
    run_complete_verification()
    
    print("\n" + production_tips)
