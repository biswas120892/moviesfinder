import re
from urllib.parse import urlparse

URL_REGEX = re.compile(r'(https?://[^\s]+)', re.IGNORECASE)

def extract_urls(text: str):
    if not text:
        return []
    return URL_REGEX.findall(text)

def is_whitelisted(url: str, allowed_domains: list) -> bool:
    try:
        netloc = urlparse(url).netloc.lower()
        if netloc.startswith("www."):
            netloc = netloc[4:]
        return any(netloc.endswith(dom.lower()) for dom in allowed_domains)
    except Exception:
        return False
