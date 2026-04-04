import copy, time

def capture_message(msg: dict) -> dict:
    """Tag a captured message with timestamp"""
    captured = copy.deepcopy(msg)
    captured["capture_time"] = time.time()
    return captured

def replay_message(captured_msg: dict, delay_seconds: float = 5.0) -> dict:
    """Re-inject a captured message after delay"""
    replayed = copy.deepcopy(captured_msg)
    replayed["replay_delay"] = delay_seconds
    replayed["is_replay"] = True
    return replayed

def detect_replay(msg: dict, message_history: list,
                  time_window: float = 10.0) -> bool:
    """Check if exact bit sequence was seen recently"""
    current_bits = msg["bits"]
    current_time = time.time()
    for old_msg in message_history:
        age = current_time - old_msg.get("capture_time", 0)
        if age < time_window and old_msg["bits"] == current_bits:
            return True  # Replay detected
    return False