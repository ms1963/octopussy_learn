import os
from typing import List, Dict, Optional

class KarpathyLLMWiki:
    """
    Andrey Karpathy's LLM Wiki Knowledge Architecture.
    A structured, interlinked markdown knowledge base where agents continuously
    synthesize learnings, create cross-linked wiki pages, and query concepts.
    """
    def __init__(self, root_dir: str, auto_synthesis: bool = False):
        # auto_synthesis: rebuild INDEX.md from the pages on disk after every write
        # (memory.auto_synthesis); otherwise the new page is only appended to the index.
        self.root_dir = root_dir
        self.auto_synthesis = auto_synthesis
        os.makedirs(self.root_dir, exist_ok=True)
        self.index_file = os.path.join(self.root_dir, "INDEX.md")
        self._ensure_index()

    def _ensure_index(self):
        if not os.path.exists(self.index_file):
            with open(self.index_file, "w", encoding="utf-8") as f:
                f.write("# LLM Wiki Knowledge Index\n\n- [[Home]] - Root Index\n")

    def read_page(self, title: str) -> Optional[str]:
        fname = f"{title.strip().replace(' ', '_')}.md"
        path = os.path.join(self.root_dir, fname)
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
        return None

    def add_page(self, title: str, content: str, tags: Optional[List[str]] = None) -> str:
        self.write_page(title, content, tags)
        fname = f"{title.strip().replace(' ', '_')}.md"
        return os.path.join(self.root_dir, fname)

    def write_page(self, title: str, content: str, tags: Optional[List[str]] = None):
        fname = f"{title.strip().replace(' ', '_')}.md"
        path = os.path.join(self.root_dir, fname)
        tags_line = f"\n**Tags:** {', '.join(tags)}\n" if tags else ""
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"# {title}\n{tags_line}\n{content}\n")
        if self.auto_synthesis:
            self.reindex()
        else:
            self._link_in_index(title)

    def _link_in_index(self, title: str):
        with open(self.index_file, "a+", encoding="utf-8") as f:
            f.seek(0)
            existing = f.read()
            link = f"[[{title}]]"
            if link not in existing:
                f.write(f"- {link}\n")

    def reindex(self) -> List[str]:
        """Rebuild INDEX.md from the pages that really exist on disk; returns their titles."""
        titles = sorted(f[:-3].replace("_", " ") for f in os.listdir(self.root_dir)
                        if f.endswith(".md") and f != "INDEX.md")
        lines = ["# LLM Wiki Knowledge Index", ""] + [f"- [[{t}]]" for t in titles]
        tmp = self.index_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        os.replace(tmp, self.index_file)
        return titles

    def search(self, query: str) -> List[Dict[str, str]]:
        q = query.lower()
        results = []
        for fname in os.listdir(self.root_dir):
            if fname.endswith(".md"):
                path = os.path.join(self.root_dir, fname)
                with open(path, "r", encoding="utf-8") as f:
                    content = f.read()
                    if q in content.lower() or q in fname.lower():
                        results.append({
                            "title": fname[:-3].replace('_', ' '),
                            "path": path,
                            "snippet": content[:200]
                        })
        return results
