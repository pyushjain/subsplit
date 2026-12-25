"""Read-only Streamable HTTP connections for untrusted marketplace listings."""

import asyncio
import socket
from contextlib import asynccontextmanager
from ipaddress import ip_address

import httpx2 as http
from mcp.client.streamable_http import streamable_http_client

from backend.core.config import get_settings
from backend.services.sarvam import InputError

LIMIT = 1024 * 1024


def endpoint(value: str) -> http.URL:
    try:
        url = http.URL(value)
    except (http.InvalidURL, ValueError):
        raise InputError("Invalid MCP endpoint.") from None
    if (
        not url.host
        or url.userinfo
        or url.fragment
        or url.query
        or "%" in url.host
        or "\\" in value
        or not url.is_absolute_url
    ):
        raise InputError("Use a public MCP URL without credentials, query or fragment.")
    if (
        str(url) == get_settings().mcp_local_bridge
        and url.host == "127.0.0.1"
        and url.scheme == "http"
    ):
        return url
    if url.scheme != "https":
        raise InputError("Remote MCP endpoints require HTTPS.")
    return url


async def resolve(url):
    if str(url) == get_settings().mcp_local_bridge and url.host == "127.0.0.1":
        return url.host
    try:
        records = await asyncio.get_running_loop().getaddrinfo(
            url.raw_host.decode(), url.port or 443, type=socket.SOCK_STREAM
        )
        addresses = [ip_address(r[4][0]) for r in records]
    except (OSError, ValueError):
        raise InputError("Could not resolve the MCP host.") from None
    if not addresses or any(
        not ip.is_global
        or ip.is_multicast
        or (
            ip.version == 6
            and (ip.ipv4_mapped or ip.sixtofour or ip.teredo or ip.is_site_local)
        )
        for ip in addresses
    ):
        raise InputError("Only public MCP addresses are allowed.")
    return str(addresses[0])


class BoundedStream(http.AsyncByteStream):
    def __init__(self, stream):
        self.stream = stream

    async def __aiter__(self):
        size = 0
        async for chunk in self.stream:
            size += len(chunk)
            if size > LIMIT:
                raise http.TransportError("Response too large")
            yield chunk

    async def aclose(self):
        await self.stream.aclose()


class PinnedTransport(http.AsyncHTTPTransport):
    def __init__(self, url: http.URL, address: str):
        super().__init__(trust_env=False)
        self.url, self.address = url, address

    async def handle_async_request(self, request):
        if request.url != self.url:
            raise http.TransportError("Unexpected endpoint")
        # Connect only to the checked address. Preserve Host and TLS hostname.
        request.extensions["sni_hostname"] = self.url.raw_host.decode()
        request.url = self.url.copy_with(host=self.address)
        response = await super().handle_async_request(request)
        if (
            response.is_redirect
            or response.headers.get("Content-Encoding", "identity") != "identity"
        ):
            await response.aclose()
            raise http.TransportError("Unsupported response")
        response.stream = BoundedStream(response.stream)
        return response


@asynccontextmanager
async def remote_streams(value):
    url = endpoint(value)
    address = await resolve(url)
    async with (
        http.AsyncClient(
            transport=PinnedTransport(url, address),
            trust_env=False,
            timeout=5,
            headers={"Accept-Encoding": "identity"},
        ) as client,
        streamable_http_client(str(url), http_client=client) as streams,
    ):
        yield streams
