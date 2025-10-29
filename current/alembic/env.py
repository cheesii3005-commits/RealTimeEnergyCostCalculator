# current/alembic/env.py
import sys
import os
import logging
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool, create_engine, MetaData
from alembic import context

# ------------------------------
# Helper: find project src so imports like "core.models" resolve
# ------------------------------
HERE = os.path.abspath(os.path.dirname(__file__))     # current/alembic
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..")) # current/
SRC_DIR = os.path.join(REPO_ROOT, "src")              # current/src

# add src and repo root to path (if not already)
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

# ------------------------------
# Alembic config (restore config variable so rest of file can use it)
# ------------------------------
config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Prefer TEST_DATABASE_URL for tests, then DATABASE_URL, then alembic.ini value
def get_db_url():
    return os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL") or config.get_main_option("sqlalchemy.url")

# ------------------------------
# Try to import Base metadata from likely module locations
# ------------------------------
target_metadata = None
import_error = None
for candidate in (
    "src.core.models",   
    "src.models",
    "core.models",
    "db_models",
    "models",
    "core.db_models",
    "app.models",
):
    try:
        mod = __import__(candidate, fromlist=["Base"])
        Base = getattr(mod, "Base", None)
        if Base is not None:
            target_metadata = Base.metadata
            print(f"alembic.env: using metadata from import '{candidate}'")
            break
    except Exception as e:
        import_error = e
        # keep trying other candidates

if target_metadata is None:
    # if we couldn't import models, use an empty MetaData for offline mode.
    # For online mode we will reflect DB if needed.
    target_metadata = MetaData()
    logging.getLogger("alembic.env").warning(
        "Could not import SQLAlchemy Base metadata automatically. "
        "Autogenerate will be limited. Last import error: %s", import_error
    )

# Logger for debugging
logger = logging.getLogger("alembic.env")
logger.info("Running Alembic migrations with metadata: %s", getattr(target_metadata, "_decl_class_registry", "<meta>"))


# ------------------------------
# Offline migrations
# ------------------------------
def run_migrations_offline():
    """Run migrations without DB connection (SQL script mode)."""
    url = get_db_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


# ------------------------------
# Online migrations
# ------------------------------
def run_migrations_online():
    """Run migrations against live DB."""
    url = get_db_url()

    # create engine directly from URL (clear & simple)
    connectable = create_engine(url, poolclass=pool.NullPool)

    with connectable.connect() as connection:
        # If we failed to import metadata earlier and it is empty MetaData,
        # reflect the remote DB so autogenerate can compare server state.
        if not getattr(target_metadata, "tables", None):
            logging.getLogger("alembic.env").info("No model metadata found; reflecting database for comparison.")
            reflected = MetaData()
            reflected.reflect(bind=connection)
            # use the reflected metadata for autogenerate comparison
            use_metadata = reflected
        else:
            use_metadata = target_metadata

        context.configure(
            connection=connection,
            target_metadata=use_metadata,
            compare_type=True,
            compare_server_default=True,
        )

        with context.begin_transaction():
            context.run_migrations()


# ------------------------------
# Execute migrations
# ------------------------------
if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
