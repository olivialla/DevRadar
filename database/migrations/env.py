import asyncio

from alembic import context

from database.connection import connect, engine
from database.models import Base


def migrate(conn):
    context.configure(
        connection=conn, target_metadata=Base.metadata, render_as_batch=True
    )
    with context.begin_transaction():
        context.run_migrations()


async def run():
    db = engine()
    try:
        await connect(db)
        async with db.connect() as conn:
            await conn.run_sync(migrate)
    finally:
        await db.dispose()


asyncio.run(run())
