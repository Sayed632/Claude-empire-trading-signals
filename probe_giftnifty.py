import requests

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "*/*",
}

candidates = [
    ("Groww", "https://groww.in/indices/gift-nifty"),
    ("NSEIX official", "https://www.nseix.com/"),
    ("Investing.com", "https://in.investing.com/indices/sgx-nifty"),
    ("5paisa", "https://www.5paisa.com/share-market-today/gift-nifty"),
]

for name, url in candidates:
    print("=" * 60)
    print(name, "-", url)
    try:
        r = requests.get(url, headers=headers, timeout=10)
        print("Status:", r.status_code, "| Length:", len(r.text))
        upper_text = r.text.upper()
        found_gift = "GIFT NIFTY" in upper_text or "GIFT-NIFTY" in upper_text
        found_next_data = "__NEXT_DATA__" in r.text
        print("Contains 'GIFT NIFTY' text:", found_gift)
        print("Contains __NEXT_DATA__ (JS state blob):", found_next_data)
        if found_gift:
            idx = upper_text.find("GIFT NIFTY")
            print("Snippet:", r.text[idx:idx+200])
    except Exception as e:
        print("FAILED:", e)
    print()
