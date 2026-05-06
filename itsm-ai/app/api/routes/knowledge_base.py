from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.knowledge_base import KBArticle
from app.schemas.knowledge_base import KBArticleCreate, KBArticleUpdate, KBArticleOut
from app.services.knowledge_matcher import get_embedding

router = APIRouter()


@router.post("/", response_model=KBArticleOut, status_code=201)
async def create_article(payload: KBArticleCreate, db: AsyncSession = Depends(get_db)):
    article = KBArticle(**payload.model_dump())
    # Pre-compute embedding for semantic search
    text = f"{payload.title}. {payload.problem_description}"
    article.embedding = await get_embedding(text)
    db.add(article)
    await db.flush()
    await db.refresh(article)
    return article


@router.get("/", response_model=list[KBArticleOut])
async def list_articles(
    category: str | None = None,
    active_only: bool = True,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    query = select(KBArticle).order_by(KBArticle.times_used.desc())
    if active_only:
        query = query.where(KBArticle.is_active == True)
    if category:
        query = query.where(KBArticle.category == category)
    query = query.limit(limit)
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/{article_id}", response_model=KBArticleOut)
async def get_article(article_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(KBArticle).where(KBArticle.id == article_id))
    article = result.scalar_one_or_none()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    return article


@router.patch("/{article_id}", response_model=KBArticleOut)
async def update_article(
    article_id: int,
    payload: KBArticleUpdate,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(KBArticle).where(KBArticle.id == article_id))
    article = result.scalar_one_or_none()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")

    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(article, field, value)

    # Recompute embedding if content changed
    if payload.problem_description or payload.title:
        text = f"{article.title}. {article.problem_description}"
        article.embedding = await get_embedding(text)

    await db.flush()
    await db.refresh(article)
    return article


@router.delete("/{article_id}", status_code=204)
async def delete_article(article_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(KBArticle).where(KBArticle.id == article_id))
    article = result.scalar_one_or_none()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    article.is_active = False
    await db.flush()
