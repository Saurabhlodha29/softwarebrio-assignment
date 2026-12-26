import asyncio
import ipaddress
import re
import socket


def normalize_domain(value: str) -> str:
    domain = value.strip().lower().removesuffix(".").encode("idna").decode("ascii")
    labels = domain.split(".")
    if (len(domain) > 253 or len(labels) < 2
            or not re.fullmatch(r"[a-z]{2,}|xn--[a-z0-9-]+", labels[-1])
            or labels[-1] in {"local", "localhost", "internal", "lan", "invalid", "test"}
            or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                   for label in labels)):
        raise ValueError("Enter a public domain such as example.org without a scheme or path")
    return domain


async def public_host(host: str) -> bool:
    try:
        records = await asyncio.wait_for(
            asyncio.get_running_loop().getaddrinfo(host, 443, type=socket.SOCK_STREAM), 5
        )
        addresses = [ipaddress.ip_address(record[4][0]) for record in records]
        return bool(addresses) and all(ip.is_global and not ip.is_multicast for ip in addresses)
    except (OSError, ValueError):
        return False
