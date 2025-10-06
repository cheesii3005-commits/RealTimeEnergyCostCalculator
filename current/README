# Alembic - Database Migrations

# Overview

This Alembic setup is used for managing schema migrations in the Energy Cost Calculator project.  
It tracks changes in the SQLAlchemy models (`db_models.py`) and applies them to the PostgreSQL database incrementally.

# Folder Structure

alembic/
├── env.py # Alembic environment configuration
├── script.py.mako # Template for auto-generated migration scripts
├── versions/ # Contains all migration scripts
├── README.md # This file
└── alembic.ini # Alembic configuration file

# Configuration
alembic.ini: Contains the database connection URL.

sqlalchemy.url = postgresql://postgres:postgres@localhost:5432/energy_database
env.py: Imports SQLAlchemy Base from db_models.py to detect changes in models.

from db_models import Base
target_metadata = Base.metadata
# Usage
Run these commands from the folder containing alembic.ini:

1. Create a new migration
alembic revision --autogenerate -m "Describe your changes"
2. Apply migrations
alembic upgrade head
3. Rollback last migration
alembic downgrade -1
4. Check current database version
alembic current
5. View migration history
alembic history

# Best Practices
Review auto-generated migrations before applying.
Ensure all changes to db_models.py are captured by Alembic.
Apply migrations first in development, then in production.
Do not insert application data in migrations; use seed scripts for initial data.

