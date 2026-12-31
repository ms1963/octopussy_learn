import collections
import json
import re
import sys

args = json.load(sys.stdin)
text = str(args.get("text", ""))
top = int(args.get("top", 3))
words = re.findall(r"\w+", text.lower())
common = collections.Counter(words).most_common(top)
data = {"chars": len(text), "words": len(words), "lines": text.count("\n") + 1 if text else 0,
        "top": [{"word": w, "count": c} for w, c in common]}
summary = f"{data['words']} words, {data['lines']} lines, {data['chars']} chars; top: " + \
    ", ".join(f"{w} ({c})" for w, c in common)
print(json.dumps({"content": summary, "isError": False, "data": data}))
