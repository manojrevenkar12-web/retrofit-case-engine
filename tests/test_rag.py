from rce.core.settings import load_yaml
from rce.rag.rulebook import Index, answer, evaluate, passages


def test_every_passage_has_a_source():
    ps = passages()
    assert len(ps) >= 10 and all(p.source for p in ps)


def test_rule_book_answers_and_refuses():
    cfg = load_yaml("rag_questions.yaml")
    idx = Index()
    a = answer(
        idx, "What is the cap per square metre on modernisation rent increases within six years?", cfg["threshold"], cfg["min_coverage"]
    )
    assert a["cited"] == "rent-559" and "3 euros" in a["answer"]
    no = answer(idx, "What is the property transfer tax in Berlin?", cfg["threshold"], cfg["min_coverage"])
    assert no["cited"] is None


def test_german_questions_find_the_same_rules():
    cfg = load_yaml("rag_questions.yaml")
    a = answer(Index(), "Wer zahlt den CO2-Preis bei Gebäuden mit über 52 kg CO2 pro Quadratmeter?", cfg["threshold"], cfg["min_coverage"])
    assert a["cited"] == "co2-split"


def test_rule_book_beats_model_memory_on_the_dev_questions():
    r = evaluate(1)
    assert r["rule_book"]["wrong"] < r["model_memory"]["wrong"]
    assert r["rule_book"]["right"] >= 27
