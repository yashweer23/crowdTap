from uuid import UUID

from fastapi import HTTPException

from app.analytics.preparation import prepare_dataset
from app.db.models import DatasetSnapshot
from app.db.session import SessionFactory
from app.schemas.datasets import DatasetResponse
from app.schemas.pageviews import PageviewsResponse


def serialize(snapshot: DatasetSnapshot) -> DatasetResponse:
    return DatasetResponse(id=snapshot.id, created_at=snapshot.created_at,
        content_hash=snapshot.content_hash, policy_version=snapshot.policy_version, payload=snapshot.payload)


async def save_dataset(captured: PageviewsResponse) -> DatasetResponse:
    payload = prepare_dataset(captured.model_dump(mode="json"))
    snapshot = DatasetSnapshot(topic_id=captured.source.topic_id, content_hash=payload["content_hash"],
                               policy_version=payload["policy_version"], payload=payload)
    async with SessionFactory() as session:
        session.add(snapshot)
        await session.flush()
        response = serialize(snapshot)
        await session.commit()
        return response


async def get_dataset(snapshot_id: UUID) -> DatasetResponse:
    async with SessionFactory() as session:
        snapshot = await session.get(DatasetSnapshot, snapshot_id)
        if snapshot is None:
            raise HTTPException(status_code=404)
        return serialize(snapshot)
