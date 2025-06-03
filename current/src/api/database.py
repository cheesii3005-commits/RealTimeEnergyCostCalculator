from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Docker URL
DATABASE_URL = "postgresql+psycopg2://postgres:postgres@localhost:5432/energy_database"

# Chung URL
# DATABASE_URL = "postgresql+psycopg2://chung:chee7@localhost/test"

engine = create_engine(DATABASE_URL)
Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    db = Session()
    try:
        yield db
    finally:
        db.close()