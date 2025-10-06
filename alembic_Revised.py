# ------------------------------
# revised version of Madara's alembic
# ------------------------------
import sys
import os
import logging
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool
from alembic import context

# ------------------------------
# Make Alembic find your models
# ------------------------------
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, BASE_DIR)

# Import your SQLAlchemy Base (adjust if using package import)
from db_models import Base  

# ------------------------------
# Alembic Config
# ------------------------------
config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Metadata for autogenerate
target_metadata = Base.metadata

# Logger for debugging migrations
logger = logging.getLogger("alembic.env")
logger.info("Running Alembic migrations with metadata from %s", Base)


# ------------------------------
# Offline migrations
# ------------------------------
def run_migrations_offline():
    """Run migrations without DB connection (SQL script mode)."""
    url = os.getenv("DATABASE_URL") or config.get_main_option("sqlalchemy.url")

    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


# ------------------------------
# Online migrations
# ------------------------------
def run_migrations_online():
    """Run migrations against live DB."""
    url = os.getenv("DATABASE_URL") or config.get_main_option("sqlalchemy.url")

    connectable = engine_from_config(
        {"sqlalchemy.url": url},
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


# ------------------------------
# Execute migration
# ------------------------------
if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
