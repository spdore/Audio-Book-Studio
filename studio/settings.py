"""Device-local writing-provider settings. Never serialize credentials to clients."""
import json
import os
from pathlib import Path
import tempfile
import threading
import urllib.parse

from . import story


def field(value, limit, name, *, required=True):
    if (not isinstance(value, str) or len(value) > limit or (required and not value.strip())
            or any(ord(x) < 32 or ord(x) == 127 for x in value)):
        raise ValueError(f"{name}格式无效。")
    return value.strip()


class WritingSettings:
    def __init__(self, data: Path):
        self.path = data / "writing-provider.json"
        self.lock = threading.RLock()

    def _get(self):
        try:
            raw = json.loads(self.path.read_text("utf8"))
        except FileNotFoundError:
            raw = None
        if raw is None:
            cfg = {"base_url": os.getenv("STORY_BASE_URL", ""), "model": os.getenv("STORY_MODEL", ""),
                   "api_key": os.getenv("STORY_API_KEY", ""), "models": {"cast": os.getenv("STORY_CAST_MODEL", "")}}
            return cfg, "environment" if any(cfg.get(k) for k in ("base_url", "model", "api_key")) else "none"
        return {k:raw[k] for k in ("base_url", "model", "api_key")}, "local"

    def current(self):
        with self.lock:
            return self._get()[0]

    def view(self):
        with self.lock:
            cfg, source = self._get()
        base, model = cfg["base_url"], cfg["model"]
        # Never return legacy environment URLs containing credentials, queries, or fragments.
        ready = False
        try:
            story._endpoint(base)
        except ValueError:
            base = ""
        else:
            try:
                story._provider(cfg)
                ready = bool(field(model, 160, "模型名称"))
            except ValueError:
                pass
        return {"base_url":base, "model":model, "has_key":bool(cfg["api_key"]), "source":source, "ready":ready}

    def save(self, obj):
        if set(obj) - {"base_url", "model", "api_key", "reset"}:
            raise ValueError("设置字段无效。")
        with self.lock:
            if obj == {"reset": True}:
                self.path.unlink(missing_ok=True)
                return self.view()
            if "reset" in obj:
                raise ValueError("重置参数无效。")
            base = field(obj.get("base_url"), 2048, "服务地址")
            endpoint = story._endpoint(base)
            model = field(obj.get("model"), 160, "模型名称")
            old, src = self._get()
            key = field(obj.get("api_key",""), 4096, "密钥", required=False)
            if not key and src == "local" and endpoint == story._endpoint(old["base_url"]):
                key = old["api_key"]
            if key and not key.isascii():
                raise ValueError("密钥含有无效字符。")
            cfg = {"base_url":base, "model":model, "api_key":key}
            story._provider(cfg)
            # mkstemp creates private (0600) even with a permissive umask.
            fd, tmp = tempfile.mkstemp(prefix=".writing-provider-", dir=self.path.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf8") as f:
                    json.dump(cfg, f, ensure_ascii=False)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, self.path)
            finally:
                Path(tmp).unlink(missing_ok=True)
            return self.view()

    def test(self):
        cfg = self.current()
        endpoint, key = story._provider(cfg)
        model = field(cfg["model"], 160, "模型名称")
        story._complete(endpoint, key, model, [{"role":"user","content":"Reply OK."}], 12, max_tokens=16)
        return {"ok":True}
