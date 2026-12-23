"""Trace decoding for the A/B runner: read a stream-json trace and query its events."""

import json

UTF8 = "utf-8"


def read_trace(run_dir):
    events = []
    text = (run_dir / "trace.jsonl").read_text(encoding=UTF8, errors="replace")
    for line in text.splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return events


def tool_uses(events):
    """Ordered list of (tool name, input) for every tool call."""
    return [(name, inp) for name, inp, _ in tool_interactions(events)]


def _message_content(event):
    message = event.get("message")
    return message.get("content", []) if isinstance(message, dict) else []


def _blocks_of_type(content, block_type):
    return [
        block
        for block in content
        if isinstance(block, dict) and block.get("type") == block_type
    ]


def _result_record(block):
    value = block.get("content")
    if value is None:
        text = ""
    else:
        text = value if isinstance(value, str) else json.dumps(value)
    return {"content": text, "is_error": bool(block.get("is_error"))}


def _index_tool_results(events):
    """Return tool results keyed by call identifier, and all of them in trace order."""
    results_by_id = {}
    sequential_results = []
    for event in events:
        if event.get("type") != "user":
            continue
        content = _message_content(event)
        if not isinstance(content, list):
            continue
        for block in _blocks_of_type(content, "tool_result"):
            record = _result_record(block)
            tool_use_id = block.get("tool_use_id")
            if tool_use_id is not None:
                results_by_id[tool_use_id] = record
            sequential_results.append(record)
    return results_by_id, sequential_results


def _correlate_result(block, position, results_by_id, sequential_results):
    """Match by identifier; only a call without one falls back to its position."""
    tool_id = block.get("id")
    if tool_id is not None:
        return results_by_id.get(tool_id)
    if position < len(sequential_results):
        return sequential_results[position]
    return None


def tool_interactions(events):
    """Ordered list of (tool name, input, result_dict_or_none) for every tool call."""
    results_by_id, sequential_results = _index_tool_results(events)
    calls = []
    for event in events:
        if event.get("type") != "assistant":
            continue
        for block in _blocks_of_type(_message_content(event), "tool_use"):
            result = _correlate_result(
                block, len(calls), results_by_id, sequential_results
            )
            calls.append((block["name"], block.get("input", {}), result))
    return calls


def tool_outputs(events):
    outputs = []
    for event in events:
        if event.get("type") == "user":
            message = event.get("message")
            content = message.get("content", []) if isinstance(message, dict) else []
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_result":
                        value = block.get("content")
                        outputs.append(
                            value if isinstance(value, str) else json.dumps(value)
                        )
    return outputs


def final_message(events):
    for event in reversed(events):
        if event.get("type") == "result":
            return event.get("result") or ""
    return ""


def bash_commands(calls):
    return [(i, c.get("command", "")) for i, (n, c) in enumerate(calls) if n == "Bash"]
