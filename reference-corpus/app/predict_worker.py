"""Run one voter in its installed model environment."""
import json
from pathlib import Path
import sys
import voting

if __name__ == "__main__":
    batch, engine, cache = sys.argv[1:]
    items = json.loads(Path(batch).read_text(encoding="utf-8"))
    voting.predict(engine, [voting.Sentence(*r) for r in items], Path(cache))
