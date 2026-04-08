"""Tests for ptc_tools.research.confidence — claim-level scoring logic."""

from ptc_tools.testing.runner import test


@test(tags=["fast"])
def test_single_source_caps_at_05():
    """Core rule: single-source claims never exceed 0.5 confidence."""
    from ptc_tools.research.confidence import score_claim

    # Even a top-ranked, deep, fresh single source should cap at 0.5
    sources = [{"url": "https://example.com/2026/guide", "title": "Guide 2026",
                "rank": 1, "content_chars": 5000}]
    confidence, signals, agreement = score_claim("some claim", sources, total_sources_fetched=1)
    assert confidence <= 0.5, f"Single source should cap at 0.5, got {confidence}"
    assert agreement == "single-source"


@test(tags=["fast"])
def test_corroboration_increases_score():
    """More sources mentioning a claim → higher confidence."""
    from ptc_tools.research.confidence import score_claim

    base_source = {"url": "https://a.com", "title": "A", "rank": 1, "content_chars": 1000}

    # 1 source out of 5
    conf_1, _, _ = score_claim("claim", [base_source], total_sources_fetched=5)

    # 4 sources out of 5
    four_sources = [
        {**base_source, "url": f"https://{c}.com", "title": c}
        for c in "abcd"
    ]
    conf_4, _, _ = score_claim("claim", four_sources, total_sources_fetched=5)

    assert conf_4 > conf_1, (
        f"4/5 sources ({conf_4}) should score higher than 1/5 ({conf_1})"
    )


@test(tags=["fast"])
def test_unanimous_agreement():
    """All sources agree → 'unanimous'."""
    from ptc_tools.research.confidence import classify_agreement

    assert classify_agreement(5, 5) == "unanimous"
    assert classify_agreement(3, 3) == "unanimous"


@test(tags=["fast"])
def test_disputed_when_contradictions():
    """Contradictions override any source count → 'disputed'."""
    from ptc_tools.research.confidence import classify_agreement

    # Even with all sources "supporting", contradictions → disputed
    assert classify_agreement(5, 5, has_contradictions=True) == "disputed"
    assert classify_agreement(1, 1, has_contradictions=True) == "disputed"


@test(tags=["fast"])
def test_freshness_from_url_patterns():
    """URLs with /2026/ score higher freshness than /2020/."""
    from ptc_tools.research.confidence import _freshness_score

    recent = [
        {"url": "https://example.com/2026/guide", "title": "Guide"},
        {"url": "https://blog.com/2025/tips", "title": "Tips"},
    ]
    old = [
        {"url": "https://example.com/2020/guide", "title": "Guide"},
        {"url": "https://blog.com/2019/tips", "title": "Tips"},
    ]
    no_date = [
        {"url": "https://example.com/guide", "title": "Guide"},
    ]

    assert _freshness_score(recent) > _freshness_score(old), "Recent URLs should score higher"
    assert _freshness_score(no_date) == 0.5, "No date signals → neutral 0.5"


@test(tags=["fast"])
def test_weights_must_sum_to_one():
    """Validation: weights that don't sum to ~1.0 raise ValueError."""
    from ptc_tools.research.confidence import score_claim

    sources = [{"url": "https://a.com", "title": "A", "rank": 1, "content_chars": 100}]
    try:
        score_claim("claim", sources, total_sources_fetched=1, weights=(0.5, 0.5, 0.5, 0.5))
        assert False, "Should have raised ValueError for weights summing to 2.0"
    except ValueError as e:
        assert "sum to" in str(e).lower()


@test(tags=["fast"])
def test_cluster_sentences_dedup():
    """Similar sentences should group into one claim."""
    from ptc_tools.research.confidence import cluster_sentences_to_claims

    sentences = [
        {"text": "FastAPI is built on top of Starlette for web handling",
         "source": "src1", "keywords": ["FastAPI", "Starlette"], "keyword_count": 2},
        {"text": "FastAPI is built on Starlette for the web layer",
         "source": "src2", "keywords": ["FastAPI", "Starlette"], "keyword_count": 2},
        {"text": "Django uses its own ORM for database access",
         "source": "src3", "keywords": ["Django"], "keyword_count": 1},
    ]

    claims = cluster_sentences_to_claims(sentences, similarity_threshold=70)
    # The two FastAPI sentences should merge into one claim
    assert len(claims) <= 2, f"Expected ≤2 claims after dedup, got {len(claims)}"
    # Django sentence should be separate
    django_claims = [c for c in claims if "Django" in c["text"]]
    assert len(django_claims) == 1


@test(tags=["fast"])
def test_cluster_preserves_sources():
    """Clustered claim tracks all contributing source URLs."""
    from ptc_tools.research.confidence import cluster_sentences_to_claims

    sentences = [
        {"text": "Python async is fast and efficient for IO-bound tasks",
         "source": "blog_a", "keywords": ["async"], "keyword_count": 1},
        {"text": "Python async is fast and efficient for IO bound workloads",
         "source": "blog_b", "keywords": ["async"], "keyword_count": 1},
    ]

    claims = cluster_sentences_to_claims(sentences, similarity_threshold=70)
    assert len(claims) == 1, f"Expected 1 merged claim, got {len(claims)}"
    assert "blog_a" in claims[0]["source_urls"]
    assert "blog_b" in claims[0]["source_urls"]
    assert claims[0]["sentence_count"] == 2
