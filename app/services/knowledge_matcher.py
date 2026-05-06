import json
import anthropic
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.knowledge_base import KBArticle

client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)


async def get_embedding(text: str) -> list[float]:
    """Generate a text embedding using Claude's embedding-compatible approach via voyage."""
    # Using Anthropic's recommended Voyage AI embeddings
    # Fallback: return empty list and rely on category-based matching
    try:
        import voyageai
        vo = voyageai.Client()
        result = vo.embed([text], model="voyage-3")
        return result.embeddings[0]
    except Exception:
        return []


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x ** 2 for x in a) ** 0.5
    norm_b = sum(x ** 2 for x in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


async def find_matching_articles(
    db: AsyncSession,
    category: str,
    title: str,
    description: str,
    top_k: int = 5,
) -> list[dict]:
    """Find the most relevant KB articles for a ticket using category + semantic similarity."""
    # Step 1: Category-filtered candidates
    query = select(KBArticle).where(
        KBArticle.category == category,
        KBArticle.is_active == True,
    ).limit(50)
    result = await db.execute(query)
    candidates = result.scalars().all()

    if not candidates:
        # Broaden search across all categories
        query = select(KBArticle).where(KBArticle.is_active == True).limit(100)
        result = await db.execute(query)
        candidates = result.scalars().all()

    if not candidates:
        return []

    # Step 2: Semantic re-ranking
    query_text = f"{title}. {description}"
    query_embedding = await get_embedding(query_text)

    scored = []
    for article in candidates:
        if query_embedding and article.embedding:
            score = cosine_similarity(query_embedding, article.embedding)
        else:
            # Fallback: category match gives 0.5 base score
            score = 0.5 if article.category == category else 0.2
        scored.append((score, article))

    scored.sort(key=lambda x: x[0], reverse=True)

    return [
        {
            "id": a.id,
            "title": a.title,
            "category": a.category,
            "problem_description": a.problem_description,
            "solution_steps": a.solution_steps,
            "automated_workflow_id": a.automated_workflow_id,
            "success_rate": a.success_rate,
            "similarity_score": score,
        }
        for score, a in scored[:top_k]
    ]


async def update_article_stats(db: AsyncSession, article_id: int, success: bool):
    """Update KB article usage stats after resolution attempt."""
    result = await db.execute(select(KBArticle).where(KBArticle.id == article_id))
    article = result.scalar_one_or_none()
    if not article:
        return

    article.times_used += 1
    # Rolling weighted average
    weight = min(article.times_used, 100)
    article.success_rate = (
        (article.success_rate * (weight - 1) + (1.0 if success else 0.0)) / weight
    )
    await db.flush()
