import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app import create_app
app = create_app()
print('extensions keys:', list(app.extensions.keys()))
# Check if pymongo registered
print('has pymongo:', 'pymongo' in app.extensions)
if 'pymongo' in app.extensions:
    print(app.extensions['pymongo'].db)
