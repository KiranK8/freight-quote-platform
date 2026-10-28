"""The client's IP address behind Caddy (phase 11, decision 121).

All traffic comes through Caddy, so the direct peer of the API is Caddy itself. Caddy
writes the real client address into X-Forwarded-For (it replaces whatever the client sent
there). The API believes that header ONLY when the direct peer is a trusted proxy
(config/api.yaml trusted_proxies: host names, addresses or networks); otherwise anybody
could choose their own IP and escape the guest rate limit.
"""

from __future__ import annotations

import ipaddress
import socket
import time
from collections.abc import Iterable

RESOLVE_SECONDS = 60


class TrustedProxies:
    def __init__(self, entries: Iterable[str]):
        self.networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
        self.hosts: list[str] = []
        for entry in entries:
            try:
                self.networks.append(ipaddress.ip_network(entry, strict=False))
            except ValueError:
                self.hosts.append(entry)
        self._resolved: set[str] = set()
        self._resolved_at = 0.0

    def _host_addresses(self) -> set[str]:
        if self.hosts and time.monotonic() - self._resolved_at > RESOLVE_SECONDS:
            found: set[str] = set()
            for host in self.hosts:
                try:
                    found |= {info[4][0] for info in socket.getaddrinfo(host, None)}
                except OSError:
                    continue  # not resolvable (e.g. tests outside Docker): not trusted
            self._resolved, self._resolved_at = found, time.monotonic()
        return self._resolved

    def is_trusted(self, ip: str | None) -> bool:
        if not ip:
            return False
        try:
            address = ipaddress.ip_address(ip)
        except ValueError:
            return False
        return any(address in n for n in self.networks) or ip in self._host_addresses()

    def client_ip(self, peer: str | None, forwarded_for: str | None) -> str | None:
        """The last address of X-Forwarded-For (written by Caddy) if the peer is trusted."""
        if forwarded_for and self.is_trusted(peer):
            last = forwarded_for.split(",")[-1].strip()
            try:
                return str(ipaddress.ip_address(last))
            except ValueError:
                return peer
        return peer


def client_ip(scope: dict) -> str | None:
    """Client IP of an ASGI request scope (uses app.state.proxies when present)."""
    client = scope.get("client")
    peer = client[0] if client else None
    app = scope.get("app")
    proxies = getattr(getattr(app, "state", None), "proxies", None)
    if proxies is None:
        return peer
    forwarded = None
    for name, value in scope.get("headers") or []:
        if name == b"x-forwarded-for":
            forwarded = value.decode("latin-1")
    return proxies.client_ip(peer, forwarded)
