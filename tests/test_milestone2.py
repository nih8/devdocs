"""Milestone 2 tests: eval metrics, caching, held-out filtering, judge, calibration."""

from __future__ import annotations

from pathlib import Path

from evals.calibrate_judge import compute_agreement
from evals.judge import judge_groundedness, parse_judge_verdict
from evals.run_evals import load_golden_set, recall_at_k, reciprocal_rank, run_eval
from src.gateway import LLMResponse
from src.schemas import Chunk, FinalAnswer, GoldenRecord, JudgeVerdict, Retrieved


def _make_chunk(cid: str, ver: str = "0.168.4") -> Chunk:
    return Chunk(
        chunk_id=cid,
        text=f"Heading\n\nContent for {cid}",
        version=ver,
        source_path="a.md",
        url="",
        heading_path="Heading",
        content_hash="0" * 64,
        has_code=False,
        token_count=10,
    )


def test_recall_and_mrr_metrics() -> None:
    assert recall_at_k(["a", "b"], ["x", "y", "a"], k=3) == 1.0
    assert recall_at_k(["a"], ["x", "y", "z", "w", "q", "a"], k=5) == 0.0
    assert recall_at_k(["a"], ["x", "y", "z", "w", "q", "a"], k=10) == 1.0
    assert reciprocal_rank(["a", "b"], ["x", "b", "a"]) == 0.5
    assert reciprocal_rank(["a"], ["x", "y"]) == 0.0


def test_golden_set_schema_and_counts() -> None:
    dev = load_golden_set(held_out=False)
    held = load_golden_set(held_out=True)
    all_records = dev + held

    assert len(all_records) == 50
    assert len(held) == 10
    assert len(dev) == 40
    counts: dict[str, int] = {}
    for r in all_records:
        counts[r.type] = counts.get(r.type, 0) + 1
    assert counts == {
        "single": 30,
        "multi": 5,
        "exact_term": 5,
        "version_sensitive": 5,
        "unanswerable": 5,
    }


def test_eval_cache_prevents_second_llm_call(tmp_path: Path) -> None:
    records = [
        GoldenRecord(
            id="t1",
            question="How do I do X?",
            version="0.168.4",
            type="single",
            expected_chunk_ids=["c1"],
            answerable=True,
            held_out=False,
        ),
        GoldenRecord(
            id="t2",
            question="Capital of Mars?",
            version="0.168.4",
            type="unanswerable",
            expected_chunk_ids=[],
            answerable=False,
            held_out=False,
        ),
    ]
    calls = {"retrieve": 0, "answer": 0, "judge": 0}

    def fake_retrieve(query, mode="vector", version=None, top_k=10):
        calls["retrieve"] += 1
        return [Retrieved(chunk=_make_chunk("c1"), score=0.9, source="vector")]

    def fake_answer(question, version=None, mode="vector", top_k=5, retrieved_override=None):
        calls["answer"] += 1
        is_ans = "Mars" not in question
        return FinalAnswer(
            query_id="qid",
            question=question,
            version=version or "0.168.4",
            retrieval_mode=mode,
            answerable=is_ans,
            answer="Use X." if is_ans else "I don't know based on the docs.",
            citations=[1] if is_ans else [],
            cited_chunks=[_make_chunk("c1")] if is_ans else [],
            est_cost_usd=0.001,
            input_tokens=100,
            output_tokens=20,
            latency_ms_total=50,
        )

    def fake_judge(question, cited_chunks, answer):
        calls["judge"] += 1
        resp = LLMResponse(
            content='{"grounded": true, "unsupported_claims": []}',
            model="judge",
            route="escalated",
            input_tokens=50,
            output_tokens=10,
            cached_input_tokens=0,
            est_cost_usd=0.0005,
            latency_ms=30,
        )
        return JudgeVerdict(grounded=True, unsupported_claims=[]), resp

    m1, _ = run_eval(
        records,
        mode="vector",
        use_judge=True,
        use_cache=True,
        cache_dir=tmp_path,
        retrieve_fn=fake_retrieve,
        answer_fn=fake_answer,
        judge_fn=fake_judge,
    )
    assert calls == {"retrieve": 2, "answer": 2, "judge": 1}
    assert m1["recall_at_5"] == 1.0
    assert m1["mrr"] == 1.0
    assert m1["abstention_accuracy"] == 1.0
    assert m1["false_abstain_rate"] == 0.0
    assert m1["groundedness"] == 1.0
    assert m1["cache_hits"] == 0
    assert m1["total_cost_usd"] > 0

    m2, _ = run_eval(
        records,
        mode="vector",
        use_judge=True,
        use_cache=True,
        cache_dir=tmp_path,
        retrieve_fn=fake_retrieve,
        answer_fn=fake_answer,
        judge_fn=fake_judge,
    )
    assert calls == {"retrieve": 2, "answer": 2, "judge": 1}
    assert m2["cache_hits"] == 2
    assert m2["judge_cache_hits"] == 1
    assert m2["total_cost_usd"] == 0.0


def test_judge_parsing_and_empty_citations() -> None:
    v = parse_judge_verdict('```json\n{"grounded": false, "unsupported_claims": ["extra"]}\n```')
    assert v.grounded is False
    assert v.unsupported_claims == ["extra"]

    v_empty, resp = judge_groundedness("Q?", [], "Claim without source.")
    assert v_empty.grounded is False
    assert resp is None


def test_calibrate_judge_agreement() -> None:
    records = [
        {"id": "1", "judge_grounded": True, "human_grounded": True, "question": "a"},
        {"id": "2", "judge_grounded": False, "human_grounded": False, "question": "b"},
        {"id": "3", "judge_grounded": True, "human_grounded": False, "question": "c"},
        {"id": "4", "judge_grounded": True, "human_grounded": None, "question": "unlabeled"},
    ]
    stats = compute_agreement(records)
    assert stats["total_labeled"] == 3
    assert stats["matches"] == 2
    assert abs(stats["agreement_rate"] - (2 / 3)) < 1e-9
    assert stats["tp"] == 1
    assert stats["tn"] == 1
    assert stats["fp"] == 1
    assert stats["fn"] == 0
    assert len(stats["disagreements"]) == 1
