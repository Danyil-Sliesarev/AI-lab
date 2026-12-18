from app.settings import Settings
from app.storage import Storage

if __name__=="__main__":
    settings=Settings()
    Storage(settings.db_path)
    print("SQLite ready:", settings.db_path)
