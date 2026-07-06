import requests
import re

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "*/*",
}

url = "https://www.5paisa.com/share-market-today/gift-nifty"
r = requests.get(url, headers=headers, timeout=10)
text = r.text

print("Status:", r.status_code, "| Length:", len(text))

# Look for any JSON-looking script blocks that might carry the live price
json_scripts = re.findall(r'<script[^>]*type=["\']application/(?:ld\+json|json)["\'][^>]*>(.*?)</script>', text, re.DOTALL)
print("\nJSON-type script blocks found:", len(json_scripts))
for i, block in enumerate(json_scripts[:3]):
    print(f"--- block {i} (first 300 chars) ---")
    print(block[:300])

# Look for common price-holding patterns: numbers near words like 'LTP', 'price', 'value'
patterns_to_try = [
    r'(?:LTP|ltp)["\s:>]+([\d,]+\.\d+)',
    r'(?:current[_\s]?price|currentPrice)["\s:>]+([\d,]+\.\d+)',
    r'class=["\'][^"\']*price[^"\']*["\'][^>]*>\s*([\d,]+\.\d+)',
    r'data-price=["\']([\d,]+\.\d+)["\']',
]
print("\nPattern matches:")
for pat in patterns_to_try:
    matches = re.findall(pat, text)
    print(f"  Pattern: {pat}")
    print(f"  Matches: {matches[:5]}")

# Show raw context around first 'GIFT NIFTY' mention beyond the meta tag
idx = text.upper().find("GIFT NIFTY", text.upper().find("GIFT NIFTY") + 10)
if idx != -1:
    print("\nSecond mention context:")
    print(text[idx-100:idx+400])
