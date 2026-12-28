def resolve_follow_up(question: str, history: list[dict]) -> str:
    recent = [m["content"] for m in history[-6:] if m["role"] == "user"]
    lowered = question.casefold().strip()
    if not recent or not lowered.startswith(
        ("what about", "and ", "how about", "also ", "does that")
    ):
        return question
    return f"{' '.join(recent[-3:])}\nFollow-up: {question}"
