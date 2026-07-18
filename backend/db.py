"""MongoDB connection & shared helpers.

Kept in a separate module so any route file can import `db` without circular imports.
"""
from __future__ import annotations

import os
from motor.motor_asyncio import AsyncIOMotorClient

_client: AsyncIOMotorClient | None = None
_db = None


def get_client() -> AsyncIOMotorClient:
    global _client
    if _client is None:
        mongo_url = os.environ["MONGO_URL"]
        if mongo_url.startswith("mongomock://"):
            # Dev/prototype fallback: in-memory MongoDB-compatible client for
            # environments without a mongod server. Data does not persist
            # across process restarts. Requires `pip install mongomock-motor`.
            from mongomock_motor import AsyncMongoMockClient

            _client = AsyncMongoMockClient()
        else:
            _client = AsyncIOMotorClient(mongo_url)
    return _client


def get_db():
    global _db
    if _db is None:
        _db = get_client()[os.environ["DB_NAME"]]
    return _db


async def close_client():
    global _client
    if _client is not None:
        _client.close()
        _client = None
