"""Seçilen adreslerin (tag) listesi. Saf Python; ~/PLCScope/tags.json içinde saklanır."""
import json, os
DIR = os.path.join(os.path.expanduser("~"), "PLCScope")
FILE = os.path.join(DIR, "tags.json")

class TagStore:
    def __init__(self, path=FILE):
        self.path, self.tags, self.listeners = path, [], []
        self.load()

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                self.tags = json.load(f)
        except Exception:
            self.tags = []

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.tags, f, ensure_ascii=False, indent=1)
        except Exception:
            pass

    def _notify(self):
        for fn in self.listeners:
            fn()

    def add(self, items):
        """items: [{'address','type','source'}]. Dönüş: (eklenen, zaten_vardı)"""
        have = {(t["address"].upper(), t["type"]) for t in self.tags}
        added = dup = 0
        for it in items:
            k = (it["address"].upper(), it["type"])
            if k in have:
                dup += 1; continue
            have.add(k); added += 1
            self.tags.append({"address": it["address"], "type": it["type"], "desc": it.get("desc", ""),
                              "source": it.get("source", "")})
        if added:
            self.save(); self._notify()
        return added, dup

    def remove(self, idxs):
        for i in sorted(set(idxs), reverse=True):
            if 0 <= i < len(self.tags):
                del self.tags[i]
        self.save(); self._notify()

    def clear(self):
        self.tags = []; self.save(); self._notify()

    def set_desc(self, i, text):
        if 0 <= i < len(self.tags):
            self.tags[i]["desc"] = text; self.save()

STORE = TagStore()
