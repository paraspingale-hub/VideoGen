import hashlib
import ipaddress
import socket
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx
import trafilatura

from .config import STATE
from .models import Source
from .store import dump_json, read_json

REGISTRY = {
    "eda": [
        "https://www.itl.nist.gov/div898/handbook/eda/section1/eda11.htm",
        "https://pandas.pydata.org/docs/user_guide/missing_data.html",
        "https://www.itl.nist.gov/div898/handbook/eda/section3/eda35h.htm",
        "https://www.itl.nist.gov/div898/handbook/eda/section3/eda33q.htm",
        "https://www.itl.nist.gov/div898/handbook/eda/section3/eda351.htm",
    ],
    "redis": [
        "https://redis.io/docs/latest/develop/get-started/data-store/",
        "https://redis.io/docs/latest/commands/expire/",
        "https://redis.io/docs/latest/develop/pubsub/",
        "https://redis.io/docs/latest/develop/get-started/search-tutorial/indexing/",
    ],
    "array": ["https://docs.python.org/3/tutorial/datastructures.html"],
    "binary search": ["https://docs.python.org/3/library/bisect.html"],
    "load balancing": ["https://www.nginx.com/resources/glossary/load-balancing/"],
}


class NeedsSources(RuntimeError):
    pass


def public_url(url):
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise NeedsSources("Sources must be public HTTPS documentation URLs")
    for address in socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(address[4][0]).is_global:
            raise NeedsSources("Private network source URLs are not supported")


def retrieve(url):
    public_url(url)
    key = hashlib.sha256(url.encode()).hexdigest()
    cache = STATE / "sources" / f"{key}.json"
    if cache.exists():
        source = Source.model_validate(read_json(cache))
        age = datetime.now(timezone.utc) - datetime.fromisoformat(source.retrieved_at)
        if age.days < 7:
            return source
    # Follow redirects explicitly, validating each destination before fetching.
    with httpx.Client(
        timeout=35, headers={"User-Agent": "BackbenchBytes/0.1 educational-source-reader"}
    ) as client:
        for _ in range(5):
            public_url(url)
            with client.stream("GET", url) as response:
                if response.is_redirect:
                    url = str(response.url.join(response.headers["location"]))
                    continue
                response.raise_for_status()
                body = bytearray()
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > 3_000_000:
                        raise NeedsSources("Source exceeds 3 MB")
                text = trafilatura.extract(body.decode("utf-8", errors="replace")) or ""
                break
        else:
            raise NeedsSources("Too many source redirects")
    if len(text) < 120:
        raise NeedsSources("Source did not contain enough readable documentation")
    source = Source(
        id=key[:12],
        url=url,
        title=urlparse(url).path.rsplit("/", 1)[-1] or urlparse(url).hostname,
        text=text[:18000],
        retrieved_at=datetime.now(timezone.utc).isoformat(),
        sha256=hashlib.sha256(bytes(body)).hexdigest(),
    )
    dump_json(cache, source.model_dump())
    return source


def registered_urls(topic):
    lower = topic.lower()
    key = (
        "eda"
        if "exploratory" in lower or lower.strip() == "eda"
        else next((k for k in REGISTRY if k in lower), None)
    )
    return list(REGISTRY.get(key, []))


def research(topic, urls=None):
    chosen = list(urls or registered_urls(topic))
    if not chosen:
        raise NeedsSources("Add official source URLs in optional_source_urls for this subject")
    sources, failures = [], []
    for url in chosen[:6]:
        try:
            sources.append(retrieve(url))
        except (httpx.HTTPError, NeedsSources, OSError) as exc:
            failures.append(type(exc).__name__)
    if not sources:
        raise NeedsSources("No readable official sources available: " + ", ".join(failures))
    return sources
