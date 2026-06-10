import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.knowledge_matcher import (
    cosine_similarity,
    get_embedding,
    find_matching_articles,
    update_article_stats,
)
from app.models.knowledge_base import KBArticle


# ---------------------------------------------------------------------------
# cosine_similarity
# ---------------------------------------------------------------------------

def test_cosine_similarity_identical_vectors():
    v = [1.0, 0.0, 0.0]
    assert cosine_similarity(v, v) == pytest.approx(1.0)


def test_cosine_similarity_orthogonal_vectors():
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)


def test_cosine_similarity_opposite_vectors():
    assert cosine_similarity([1.0, 0.0], [-1.0, 0.0]) == pytest.approx(-1.0)


def test_cosine_similarity_empty_vectors():
    assert cosine_similarity([], [1.0]) == 0.0
    assert cosine_similarity([1.0], []) == 0.0
    assert cosine_similarity([], []) == 0.0


def test_cosine_similarity_length_mismatch():
    assert cosine_similarity([1.0, 0.0], [1.0]) == 0.0


def test_cosine_similarity_zero_vector():
    assert cosine_similarity([0.0, 0.0], [1.0, 0.0]) == 0.0


def test_cosine_similarity_known_value():
    a = [1.0, 1.0]
    b = [1.0, 0.0]
    # cos(45°) ≈ 0.707
    assert cosine_similarity(a, b) == pytest.approx(0.7071, abs=1e-3)


# ---------------------------------------------------------------------------
# get_embedding
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_embedding_success():
    mock_result = MagicMock()
    mock_result.embeddings = [[0.1, 0.2, 0.3]]

    with patch("app.services.knowledge_matcher.asyncio.to_thread", new_callable=AsyncMock) as mock_thread:
        mock_thread.return_value = mock_result
        result = await get_embedding("test text")

    assert result == [0.1, 0.2, 0.3]
    mock_thread.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_embedding_exception_returns_empty():
    with patch("app.services.knowledge_matcher.asyncio.to_thread", side_effect=Exception("API down")):
        result = await get_embedding("test text")

    assert result == []


# ---------------------------------------------------------------------------
# find_matching_articles
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_find_matching_articles_returns_top_k_by_similarity(db_session):
    articles = [
        KBArticle(title="Password Reset", category="password_reset",
                  problem_description="Can't log in", solution_steps="Reset at /portal",
                  embedding=[1.0, 0.0, 0.0], is_active=True),
        KBArticle(title="VPN Issue", category="vpn_issue",
                  problem_description="VPN fails", solution_steps="Reinstall client",
                  embedding=[0.0, 1.0, 0.0], is_active=True),
        KBArticle(title="Hardware Fail", category="hardware",
                  problem_description="Disk dead", solution_steps="Replace disk",
                  embedding=[0.0, 0.0, 1.0], is_active=True),
    ]
    db_session.add_all(articles)
    await db_session.flush()

    # Query embedding matches first article perfectly
    with patch("app.services.knowledge_matcher.get_embedding", return_value=[1.0, 0.0, 0.0]):
        results = await find_matching_articles(
            db=db_session,
            category="password_reset",
            title="Reset my password",
            description="I forgot",
            top_k=1,
        )

    assert len(results) == 1
    assert results[0]["title"] == "Password Reset"
    assert results[0]["similarity_score"] == pytest.approx(1.0)


@pytest.mark.asyncio
async def test_find_matching_articles_falls_back_when_no_category_match(db_session):
    article = KBArticle(
        title="General Guide", category="general",
        problem_description="Generic issue", solution_steps="Try rebooting",
        is_active=True,
    )
    db_session.add(article)
    await db_session.flush()

    with patch("app.services.knowledge_matcher.get_embedding", return_value=[]):
        results = await find_matching_articles(
            db=db_session,
            category="hardware",  # no hardware articles exist
            title="My computer is slow",
            description="It just hangs",
        )

    # Falls back to all active articles
    assert len(results) >= 1


@pytest.mark.asyncio
async def test_find_matching_articles_skips_inactive(db_session):
    db_session.add(KBArticle(
        title="Inactive Article", category="general",
        problem_description="x", solution_steps="y",
        is_active=False,
    ))
    await db_session.flush()

    with patch("app.services.knowledge_matcher.get_embedding", return_value=[]):
        results = await find_matching_articles(
            db=db_session, category="general", title="t", description="d"
        )

    assert results == []


@pytest.mark.asyncio
async def test_find_matching_articles_empty_db(db_session):
    with patch("app.services.knowledge_matcher.get_embedding", return_value=[]):
        results = await find_matching_articles(
            db=db_session, category="unknown", title="t", description="d"
        )

    assert results == []


@pytest.mark.asyncio
async def test_find_matching_articles_result_shape(db_session):
    db_session.add(KBArticle(
        title="Email Setup", category="email",
        problem_description="Email not working", solution_steps="Reconfigure",
        embedding=[1.0, 0.0], is_active=True, automated_workflow_id=None, success_rate=0.8,
    ))
    await db_session.flush()

    with patch("app.services.knowledge_matcher.get_embedding", return_value=[1.0, 0.0]):
        results = await find_matching_articles(
            db=db_session, category="email", title="Email broken", description="Outbox stuck"
        )

    assert len(results) == 1
    r = results[0]
    assert "id" in r
    assert "title" in r
    assert "category" in r
    assert "solution_steps" in r
    assert "similarity_score" in r
    assert "success_rate" in r


# ---------------------------------------------------------------------------
# update_article_stats
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_update_article_stats_increments_times_used(db_session):
    article = KBArticle(
        title="Test", category="general",
        problem_description="p", solution_steps="s",
        times_used=0, success_rate=1.0, is_active=True,
    )
    db_session.add(article)
    await db_session.flush()

    await update_article_stats(db_session, article.id, success=True)

    assert article.times_used == 1


@pytest.mark.asyncio
async def test_update_article_stats_success_keeps_rate_high(db_session):
    article = KBArticle(
        title="Test", category="general",
        problem_description="p", solution_steps="s",
        times_used=0, success_rate=1.0, is_active=True,
    )
    db_session.add(article)
    await db_session.flush()

    await update_article_stats(db_session, article.id, success=True)

    assert article.success_rate == pytest.approx(1.0)


@pytest.mark.asyncio
async def test_update_article_stats_failure_lowers_rate(db_session):
    article = KBArticle(
        title="Test", category="general",
        problem_description="p", solution_steps="s",
        times_used=0, success_rate=1.0, is_active=True,
    )
    db_session.add(article)
    await db_session.flush()

    await update_article_stats(db_session, article.id, success=False)

    assert article.success_rate == pytest.approx(0.0)


@pytest.mark.asyncio
async def test_update_article_stats_rolling_average(db_session):
    article = KBArticle(
        title="Test", category="general",
        problem_description="p", solution_steps="s",
        times_used=1, success_rate=1.0, is_active=True,
    )
    db_session.add(article)
    await db_session.flush()

    # Second use: failure → rolling avg of [1.0, 0.0] = 0.5
    await update_article_stats(db_session, article.id, success=False)

    assert article.success_rate == pytest.approx(0.5)


@pytest.mark.asyncio
async def test_update_article_stats_nonexistent_id(db_session):
    # Should silently return without error
    await update_article_stats(db_session, 99999, success=True)
