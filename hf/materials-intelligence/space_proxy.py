"""Port 7860 front door: /rag/* goes to the standards desk, everything else to Streamlit."""

import asyncio
import os

from aiohttp import ClientSession, ClientTimeout, WSMsgType, web

RAG_ORIGINS = {
    "https://shyam-sunder-chiliveri-materials-standards.static.hf.space",
    "https://huggingface.co",
    "https://shyam-gupta-chiliveri.github.io",
} | {o.strip() for o in os.getenv("RAG_CORS_EXTRA", "").split(",") if o.strip()}

HOP_BY_HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailer", "trailers", "transfer-encoding", "upgrade", "host",
}


def _request_headers(request):
    headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP_BY_HOP}
    headers.pop("Content-Length", None)
    return headers


def _cors(request, headers):
    origin = request.headers.get("Origin", "")
    if origin in RAG_ORIGINS:
        headers["Access-Control-Allow-Origin"] = origin
        headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        headers["Access-Control-Allow-Headers"] = "Content-Type"
        headers["Access-Control-Max-Age"] = "600"
    headers["Vary"] = "Origin"


async def _forward(request, base, path, cors=False):
    session = request.app["session"]
    body = await request.read()
    try:
        upstream = await session.request(
            request.method,
            base + path,
            headers=_request_headers(request),
            data=body if body else None,
            allow_redirects=False,
        )
    except Exception:
        headers = {"Content-Type": "text/plain; charset=utf-8", "Retry-After": "5"}
        if cors:
            _cors(request, headers)
        return web.Response(status=502, text="Starting up. Try again in a moment.", headers=headers)
    async with upstream:
        headers = {k: v for k, v in upstream.headers.items() if k.lower() not in HOP_BY_HOP}
        if cors:
            _cors(request, headers)
        response = web.StreamResponse(status=upstream.status, headers=headers)
        await response.prepare(request)
        async for chunk in upstream.content.iter_chunked(65536):
            await response.write(chunk)
        await response.write_eof()
        return response


async def _websocket(request, base):
    session = request.app["session"]
    protocols = [p.strip() for p in request.headers.get("Sec-WebSocket-Protocol", "").split(",") if p.strip()]
    keep = ("cookie", "origin", "user-agent", "accept-language")
    headers = {k: v for k, v in request.headers.items() if k.lower() in keep}
    url = base.replace("http://", "ws://", 1) + request.raw_path
    try:
        upstream = await session.ws_connect(url, protocols=protocols, headers=headers, max_msg_size=0)
    except Exception:
        return web.Response(status=502, text="Starting up. Try again in a moment.")
    client = web.WebSocketResponse(protocols=[upstream.protocol] if upstream.protocol else (), max_msg_size=0)
    await client.prepare(request)

    async def pump(source, target):
        async for msg in source:
            if msg.type == WSMsgType.TEXT:
                await target.send_str(msg.data)
            elif msg.type == WSMsgType.BINARY:
                await target.send_bytes(msg.data)
            else:
                break

    tasks = [asyncio.ensure_future(pump(client, upstream)), asyncio.ensure_future(pump(upstream, client))]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        await upstream.close()
        await client.close()
    return client


def build_app(streamlit_url, rag_url):
    async def handle(request):
        path = request.path
        if path == "/rag" or path.startswith("/rag/"):
            if request.method == "OPTIONS":
                headers = {}
                _cors(request, headers)
                return web.Response(status=204, headers=headers)
            inner = request.raw_path[len("/rag"):] or "/"
            if not inner.startswith("/"):
                inner = "/" + inner
            return await _forward(request, rag_url, inner, cors=True)
        if request.headers.get("Upgrade", "").lower() == "websocket":
            return await _websocket(request, streamlit_url)
        return await _forward(request, streamlit_url, request.raw_path)

    async def on_startup(app):
        app["session"] = ClientSession(
            auto_decompress=False,
            timeout=ClientTimeout(total=None, connect=10, sock_read=600),
        )

    async def on_cleanup(app):
        await app["session"].close()

    app = web.Application(client_max_size=1024 ** 3)
    app.router.add_route("*", "/{tail:.*}", handle)
    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    return app
