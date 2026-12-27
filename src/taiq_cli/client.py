"""Headless async REST API. No Click dependency is used here."""
from __future__ import annotations

from typing import Any
from urllib.parse import quote

import httpx

from .config import Profile


class TaiqError(Exception):
    def __init__(self, status: int, detail: str):
        self.status = status
        super().__init__(f"HTTP {status}: {detail}")


class TaiqClient:
    def __init__(self, profile: Profile, service: str = "taiq", *, timeout: float = 30):
        self.profile = profile
        self.service = service
        headers = {"Accept": "application/json"}
        prefix = "" if service == "taiq" else service + "_"
        token = getattr(profile, prefix + "token") or profile.token
        cookie = getattr(profile, prefix + "cookie") or (profile.cookie if service == "taiq" else None)
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if cookie:
            headers["Cookie"] = cookie
        self.http = httpx.AsyncClient(base_url=profile.service_url(service), headers=headers,
                                      timeout=timeout, follow_redirects=False)

    async def __aenter__(self) -> "TaiqClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.http.aclose()

    async def request(self, method: str, path: str, *, params: dict | None = None,
                      data: Any = None) -> Any:
        response = await self.raw_request(method, path, params=params, data=data)
        if not response.content:
            return None
        if "json" in response.headers.get("content-type", ""):
            return response.json()
        return response.text

    async def raw_request(self, method: str, path: str, *, params: dict | None = None,
                          data: Any = None, form: dict | None = None,
                          files: dict | None = None) -> httpx.Response:
        response = await self.http.request(method, path, params=params, json=data,
                                           data=form, files=files)
        if response.status_code >= 400 or response.status_code in (301, 302, 303, 307, 308):
            try:
                detail = response.json()
            except ValueError:
                detail = response.text[:500]
            raise TaiqError(response.status_code, str(detail))
        return response

    async def openapi(self) -> dict:
        return await self.request("GET", "/openapi.json")

    async def list(self, path: str, **params: Any) -> Any:
        return await self.request("GET", path, params={k: v for k, v in params.items() if v is not None})

    async def get(self, path: str, identifier: str, **params: Any) -> Any:
        return await self.request("GET", f"{path.rstrip('/')}/{quote(identifier, safe='')}", params=params)

    async def create(self, path: str, data: dict) -> Any:
        return await self.request("POST", path, data=data)

    async def update(self, path: str, identifier: str, data: dict, method: str = "PUT") -> Any:
        return await self.request(method, f"{path.rstrip('/')}/{quote(identifier, safe='')}", data=data)

    async def delete(self, path: str, identifier: str) -> Any:
        return await self.request("DELETE", f"{path.rstrip('/')}/{quote(identifier, safe='')}")
