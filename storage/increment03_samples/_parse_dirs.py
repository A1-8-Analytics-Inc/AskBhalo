import re
from collections import Counter
from pathlib import Path

def filenames(html: str) -> list[str]:
    return re.findall(r'href="([^"]+)"', html)

for name in ["da_dir", "pd_dir", "rt_dir"]:
    html = Path(f"storage/increment03_samples/{name}.html").read_text(encoding="latin-1", errors="replace")
    hrefs = [h for h in filenames(html) if h.endswith((".xml", ".csv"))]
    print("===", name, "files", len(hrefs))
    bases = [h.rsplit("/", 1)[-1] for h in hrefs]
    print("sample", bases[:12])
    versions = [b for b in bases if "_v" in b.lower()]
    print("versioned", len(versions), versions[:12])
    stems: Counter[str] = Counter()
    for base in bases:
        m = re.match(r"(PUB_[A-Za-z]+)_(\d{8})(?:_v(\d+))?(\.\w+)$", base)
        if m:
            key = f"{m.group(1)}{m.group(4)}:{'v' if m.group(3) else 'plain'}"
            stems[key] += 1
        else:
            stems[base] += 1
    print("patterns", stems.most_common(20))
    print()
