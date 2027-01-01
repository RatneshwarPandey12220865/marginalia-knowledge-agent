from alembic import context

from app import models
from app.db import Base, get_engine


def render_item(kind, item, _context):
    """Write our UTC column type as plain SQL so migrations never import the application."""
    if kind == "type" and isinstance(item, models.UtcDateTime):
        return "sa.DateTime(timezone=True)"
    if kind == "type" and isinstance(item, models.Vector):
        return "VECTOR"
    return False


def include_object(_item, name, kind, _reflected, _other):
    """The two search indexes exist only on PostgreSQL and only in the migration."""
    return not (kind == "index" and name.startswith("search_"))


with get_engine().connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        compare_type=True,
        render_item=render_item,
        include_object=include_object,
        render_as_batch=connection.dialect.name == "sqlite",
    )
    with context.begin_transaction():
        context.run_migrations()
