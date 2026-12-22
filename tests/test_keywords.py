from paperfinder import keywords


def test_intent_not_anchor():
    topic = "recent review of bone density loss in astronauts during microgravity spaceflight"
    phrases = keywords.extract_keyphrases(topic)
    flags = keywords.flag_keyphrases(phrases)
    anchors = keywords.select_anchors(flags)
    anchor_phrases = {a.phrase for a in anchors}
    assert "recent" not in anchor_phrases
    assert "review" not in anchor_phrases
    assert len(anchors) >= 1
    assert all(f.role != keywords.Role.intent for f in anchors)


def test_anchors_capped_at_5():
    phrases = [
        "microgravity", "spaceflight", "osteoclast", "osteoblast",
        "trabecular", "cortisol", "calcaneus", "biomechanics",
    ]
    flags = [
        keywords.KeywordFlag(
            phrase=p,
            tokens=[p],
            rarity=0.9 - 0.01 * i,
            role=keywords.Role.entity,
            weight=1.0,
        )
        for i, p in enumerate(phrases)
    ]
    anchors = keywords.select_anchors(flags)
    assert len(anchors) == 4 or len(anchors) <= 5
    # With 12 equal-rarity entities, all qualify the median check and cap must fire at 5.
    uniform_flags = [
        keywords.KeywordFlag(
            phrase=f"term{i}",
            tokens=[f"term{i}"],
            rarity=0.8,
            role=keywords.Role.entity,
            weight=1.0,
        )
        for i in range(12)
    ]
    capped = keywords.select_anchors(uniform_flags)
    assert len(capped) == 5
    assert sum(1 for f in uniform_flags if f.is_anchor) == 5


def test_all_generic_summary():
    topic = "study of effect and impact analysis factor change relationship"
    phrases = keywords.extract_keyphrases(topic)
    flags = keywords.flag_keyphrases(phrases)
    assert all(f.role == keywords.Role.generic for f in flags)
    assert keywords.select_anchors(flags) == []


def test_no_bigrams_across_stopwords():
    phrases = keywords.extract_keyphrases("long duration of spaceflight and loss of bone density")
    assert all("duration spaceflight" not in p for p in phrases)
    assert all("loss bone" not in p for p in phrases)


def test_pool_idf_overrides_static_rarity():
    common_in_pool = ["microgravity astronaut bone study"] * 12
    # "microgravity" appears in all 12 docs; "osteoclast" in 0 docs.
    flags = keywords.flag_keyphrases(["microgravity", "osteoclast"], pool_texts=common_in_pool)
    by_phrase = {f.phrase: f for f in flags}
    assert by_phrase["osteoclast"].rarity > by_phrase["microgravity"].rarity


def test_role_classifier_hook_safe():
    def bad_hook(_p):
        raise RuntimeError("boom")

    assert keywords.classify_role("trabecular", role_classifier=bad_hook) == keywords.Role.entity
    assert keywords.classify_role("review", role_classifier=lambda _p: "entity") == keywords.Role.intent
    assert keywords.classify_role("study", role_classifier=lambda _p: "entity") == keywords.Role.entity


def test_build_query_order_and_no_bigrams():
    q = keywords.build_query("recent review of bone density loss in astronauts during spaceflight")
    words = q.split()
    assert "review" not in words
    assert "recent" not in words
    assert words == ["bone", "density", "loss", "astronauts", "spaceflight"]


def test_intent_flags_and_max_age():
    assert keywords.detect_intent_flags("foundational survey of graph networks") == {"foundational", "review"}
    assert keywords.detect_intent_flags("latest advances in transformers") == {"recency"}
    assert keywords.derive_max_age("bone loss since 2018", current_year=2026) == (8, True)
    assert keywords.derive_max_age("bone loss in the last 5 years", current_year=2026) == (5, True)
    assert keywords.derive_max_age("bone loss over the past decade", current_year=2026) == (10, True)
    assert keywords.derive_max_age("bone loss 2015-2020", current_year=2026) == (11, True)
    assert keywords.derive_max_age("bone loss in astronauts", default=30, current_year=2026) == (30, False)


def test_count_anchor_hits_stemmed():
    anchors = keywords.flag_keyphrases(["bone density", "astronaut"])
    hits_one = keywords.count_anchor_hits(
        "Bone loss in astronauts",
        "Measured during flight",
        anchors,
    )
    assert hits_one == 1  # "astronauts" stems to "astronaut"; "bone density" missing
    hits_two = keywords.count_anchor_hits(
        "Bones densities in astronauts",
        "Measured during flight",
        anchors,
    )
    assert hits_two == 2  # stemmed tokens: ["bone", "density", "in", "astronaut"]
