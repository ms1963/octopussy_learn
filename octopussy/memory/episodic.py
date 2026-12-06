import math
from typing import List, Dict, Any

class EpisodicMemory:
    """Long-term semantic & episodic memory with lexical TF-IDF similarity indexing."""
    def __init__(self):
        self.episodes: List[Dict[str, Any]] = []

    def store(self, content: str, metadata: Dict[str, Any] = None):
        self.episodes.append({
            "content": content,
            "metadata": metadata or {},
            "words": set(content.lower().split())
        })

    def retrieve(self, query: str, top_k: int = 3) -> List[Dict[str, Any]]:
        q_words = set(query.lower().split())
        if not q_words:
            return self.episodes[:top_k]

        scored = []
        for ep in self.episodes:
            overlap = len(ep["words"].intersection(q_words))
            similarity = overlap / (math.sqrt(len(ep["words"]) + 1) * math.sqrt(len(q_words) + 1))
            scored.append((similarity, ep))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [item[1] for item in scored[:top_k] if item[0] > 0]
