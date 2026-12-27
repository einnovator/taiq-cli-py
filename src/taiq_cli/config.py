"""Small, dependency free profile store under ~/.taiq."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path


DEFAULT_URLS = {
    "cloud": {"url": "https://taiq.einnovator.org", "gw_url": "https://taiq-gw.einnovator.org",
              "datalab_url": "https://taiq-datalab.einnovator.org"},
    "local": {"url": "http://127.0.0.1:8280", "gw_url": "http://127.0.0.1:8281", "datalab_url": "http://127.0.0.1:8282"},
}


@dataclass
class Profile:
    url: str
    gw_url: str
    datalab_url: str
    token: str | None = None
    cookie: str | None = None
    gw_token: str | None = None
    gw_cookie: str | None = None
    datalab_token: str | None = None
    datalab_cookie: str | None = None

    def service_url(self, service: str) -> str:
        value = {"taiq": self.url, "gw": self.gw_url, "datalab": self.datalab_url}[service].rstrip("/")
        if not value:
            raise ValueError(f"{service} URL is not configured; run 'taiq config -P cloud set' with service URLs")
        return value


class ConfigStore:
    def __init__(self, directory: Path | None = None):
        self.directory = directory or Path(os.environ.get("TAIQ_CONFIG_DIR", "~/.taiq")).expanduser()
        self.path = self.directory / "config.json"

    def read(self) -> dict:
        if not self.path.exists():
            self.init()
        with self.path.open(encoding="utf-8") as stream:
            return json.load(stream)

    def write(self, data: dict) -> None:
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        with temp.open("w", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2)
            stream.write("\n")
        if os.name != "nt":
            os.chmod(temp, 0o600)
        temp.replace(self.path)

    def init(self) -> dict:
        if self.path.exists():
            return self.read()
        data = {"default_profile": "cloud", "profiles": DEFAULT_URLS}
        self.write(data)
        return data

    def profile(self, name: str | None = None) -> Profile:
        data = self.read()
        selected = name or data["default_profile"]
        if selected not in data["profiles"]:
            raise ValueError(f"Unknown profile: {selected}")
        values = data["profiles"][selected]
        return Profile(**{**DEFAULT_URLS["cloud"], **values})

    def set_profile(self, name: str, **values: str | None) -> Profile:
        data = self.read()
        existing = data["profiles"].get(name, DEFAULT_URLS["cloud"].copy())
        existing.update({key: value for key, value in values.items() if value is not None})
        data["profiles"][name] = existing
        self.write(data)
        return self.profile(name)

    def set_default(self, name: str) -> None:
        data = self.read()
        if name not in data["profiles"]:
            raise ValueError(f"Unknown profile: {name}")
        data["default_profile"] = name
        self.write(data)
