from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Docker URL
DATABASE_URL = "postgresql+psycopg2://postgres:postgres@localhost:5432/energy_database"

# Chung URL
# DATABASE_URL

engine = create_engine(DATABASE_URL)
Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    db = Session()
    try:
        yield db
    finally:
        db.close()