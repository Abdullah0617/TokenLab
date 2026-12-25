from benchmark.analysis import compare
from benchmark.runner import summarize_trace


def test_usage_counts_cached_input_once():
    trace = [
        '{"type":"item.completed","item":{"type":"agent_message","text":"diagnosis"}}',
        '{"type":"turn.completed","usage":{"input_tokens":1000,"cached_input_tokens":400,"output_tokens":200}}',
    ]
    result = summarize_trace(trace)
    assert result["total_tokens"] == 1200
    assert result["usage"]["cached_input_tokens"] == 400
    assert result["answer"] == "diagnosis"
    assert summarize_trace([])["total_tokens"] is None


def test_paired_ratios_and_missing_usage():
    rows = [
        {"task": task, "arm": arm, "total_tokens": tokens, "grading": 2}
        for task in range(3) for arm, tokens in [("A3", 100), ("B", 50)]
    ]
    result = compare(rows, "B", "A3", samples=100)
    assert result["token_savings"] == 0.5
    assert result["one_sided_accuracy_lower95"] == 0
    assert result["complete_pair_accounting"]
    rows[0]["total_tokens"] = None
    result = compare(rows, "B", "A3", samples=100)
    assert not result["complete_pair_accounting"]
    assert "one_sided_savings_lower95" not in result
