"""Bounded HTTPS fetching from explicitly trusted hosts only."""
from urllib.parse import urlparse
import ipaddress
import socket

import requests


def validate_url(url, allowed_hosts):
    parsed = urlparse(url)
    host = parsed.hostname
    if (
        parsed.scheme != "https" or not host or host.lower() not in allowed_hosts
        or parsed.username or parsed.password or parsed.port not in (None, 443)
    ):
        raise ValueError("URL is not an approved HTTPS host.")
    # Reject hostnames resolving to loopback, local or otherwise non-public ranges.
    for result in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM):
        if not ipaddress.ip_address(result[4][0]).is_global:
            raise ValueError("Approved host resolved to a non-public address.")


def fetch(url, allowed_hosts, max_bytes=2 * 1024 * 1024):
    validate_url(url, allowed_hosts)
    with requests.Session() as session:
        session.trust_env = False
        with session.get(url, timeout=(5, 10), stream=True, allow_redirects=False) as response:
            if not 200 <= response.status_code < 300:
                raise ValueError("Request failed or tried to redirect.")
            data = bytearray()
            for chunk in response.iter_content(chunk_size=65536):
                data.extend(chunk)
                if len(data) > max_bytes:
                    raise ValueError("Response exceeds the size limit.")
            return bytes(data)
