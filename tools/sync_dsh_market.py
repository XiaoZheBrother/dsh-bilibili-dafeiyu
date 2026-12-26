"""Refresh the six author-maintained DSH entries without executing npm code."""
import base64
import hashlib
import io
import json
import re
import tarfile
import time
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen

INDEX = Path(__file__).resolve().parents[1] / "docs/dsh-market.json"
NAMES = {"@xiaozhebrother/dsh-" + suffix for suffix in (
    "bilibili-dafeiyu", "agent-growth", "live-studio", "game-agent",
    "reaction-studio", "singing-studio",
)}
REGISTRY = "https://registry.npmjs.org/"
VERSION = re.compile(r"\d+\.\d+\.\d+(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?")


def fetch(url):
    for attempt in range(3):
        try:
            with urlopen(url, timeout=25) as response:
                data = response.read(32 * 1024 * 1024 + 1)
            if len(data) > 32 * 1024 * 1024:
                raise ValueError(f"Oversized download: {url}")
            return data
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def latest(name):
    repo = name.split("/")[1]
    metadata = json.loads(fetch(REGISTRY + name.replace("/", "%2f")))
    version = metadata["dist-tags"]["latest"]
    if not VERSION.fullmatch(version):
        raise ValueError(f"Not an exact version: {name}")
    manifest = metadata["versions"][version]
    url = f"{REGISTRY}{name}/-/{repo}-{version}.tgz"
    if manifest["dist"]["tarball"] != url:
        raise ValueError(f"Unexpected tarball: {name}")
    data = fetch(url)
    integrity = "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode()
    if integrity != manifest["dist"]["integrity"]:
        raise ValueError(f"Integrity mismatch: {name}")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        # Inspect the archive in memory, without extracting or importing plugins.
        files = {m.name: m for m in archive if m.isfile()}
        item = files["package/package.json"]
        if item.size > 1024 * 1024:
            raise ValueError(f"Oversized manifest: {name}")
        package = json.load(archive.extractfile(item))
        repository = package["repository"]["url"].removeprefix("git+").removesuffix(".git")
        if (package["name"] != name or package["version"] != version or
                repository.lower() != f"https://github.com/xiaozhebrother/{repo}"):
            raise ValueError(f"Unexpected package identity: {name}")
        for path in (package["dsh"]["bundle"]["patch"], package["main"]):
            if ".." in path.split("/") or "package/" + path.removeprefix("./") not in files:
                raise ValueError(f"Missing DSH entry: {name} {path}")
    stamp = datetime.fromisoformat(metadata["time"][version].replace("Z", "+00:00"))
    return {"version": version, "publishTimestamp": int(stamp.timestamp()),
            "source": {"type": "npm"}}


def sync(path=INDEX):
    index = json.loads(path.read_bytes())
    plugins = index["plugins"]
    if (index["format"] != 1 or len(plugins) != len(NAMES) or
            {p["name"] for p in plugins} != NAMES):
        raise ValueError("Unexpected DSH package list")
    changed = False
    for plugin in plugins:
        name = plugin["name"]
        release = latest(name)
        print(name, release["version"])
        if plugin["versions"] != [release]:
            plugin["versions"] = [release]
            changed = True
    if changed:
        temp = path.with_suffix(".json.tmp")
        temp.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
        temp.replace(path)
    print("Index updated" if changed else "Already current")


if __name__ == "__main__":
    sync()
