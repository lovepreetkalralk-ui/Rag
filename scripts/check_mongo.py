from pymongo import MongoClient
try:
    c=MongoClient('mongodb://localhost:27017', serverSelectionTimeoutMS=2000)
    info=c.server_info()
    print('OK', info.get('version'))
except Exception as e:
    print('ERR', repr(e))
