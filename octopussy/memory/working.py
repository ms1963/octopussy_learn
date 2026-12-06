from typing import List, Dict, Any, Optional

class WorkingMemory:
    """Short-term working memory maintaining conversation turns, attachments, and task state."""
    def __init__(self, max_turns: int = 20):
        self.max_turns = max_turns
        self.turns: List[Dict[str, Any]] = []

    def add_turn(self, role: str, content: str, attachments: Optional[List[Dict[str, Any]]] = None):
        turn = {
            "role": role,
            "content": content,
            "attachments": attachments or []
        }
        self.turns.append(turn)
        if len(self.turns) > self.max_turns:
            self.turns.pop(0)

    def get_context(self) -> List[Dict[str, Any]]:
        return list(self.turns)

    def clear(self):
        self.turns.clear()
