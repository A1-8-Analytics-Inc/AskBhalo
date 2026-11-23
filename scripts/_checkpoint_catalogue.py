import json
import urllib.request

req = urllib.request.Request("http://localhost:8000/api/v1/products")
with urllib.request.urlopen(req, timeout=30) as resp:
    body = json.loads(resp.read().decode())
print("summary", json.dumps(body.get("summary"), indent=2))
print("beta_products")
for item in body.get("data") or body.get("products") or []:
    if item.get("lifecycle") == "BETA" or item.get("status") == "BETA":
        print(" ", item.get("slug") or item.get("product_id"), item.get("lifecycle"), item.get("data_available"), item.get("api_available"), item.get("download_available"), (item.get("history") or item.get("coverage") or "")[:80])
