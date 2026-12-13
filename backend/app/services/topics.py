from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Topic, TopicResolution
from app.schemas.topics import ArticleCandidate, ResolutionContext, SavedTopic


def serialize(topic: Topic, resolution: TopicResolution) -> SavedTopic:
    return SavedTopic(
        id=topic.id, project=topic.project, page_id=topic.page_id,
        canonical_title=topic.canonical_title, article_url=topic.article_url,
        description=topic.description, created_at=topic.created_at, updated_at=topic.updated_at,
        resolution=ResolutionContext.model_validate(resolution),
    )


async def save_topic(session: AsyncSession, candidate: ArticleCandidate, context: ResolutionContext) -> SavedTopic:
    values = dict(project="en.wikipedia", page_id=candidate.page_id,
                  canonical_title=candidate.title, article_url=candidate.article_url,
                  description=candidate.description)
    statement = insert(Topic).values(id=uuid4(), **values)
    # One atomic upsert preserves identity even for concurrent selections.
    statement = statement.on_conflict_do_update(
        constraint="uq_topics_project_page_id",
        set_={**values, "updated_at": func.now()},
    ).returning(Topic)
    topic = (await session.execute(statement)).scalar_one()
    resolution = TopicResolution(topic_id=topic.id, **context.model_dump())
    session.add(resolution)
    await session.flush()
    saved = serialize(topic, resolution)
    await session.commit()
    return saved


async def load_topic(session: AsyncSession, topic_id: UUID) -> SavedTopic:
    topic = await session.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(status_code=404)
    resolution = (await session.execute(
        select(TopicResolution).where(TopicResolution.topic_id == topic_id)
        .order_by(TopicResolution.created_at.desc(), TopicResolution.id.desc()).limit(1)
    )).scalar_one()
    return serialize(topic, resolution)
