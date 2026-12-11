"""Server-owned job history. Older jobs without a project ID are never guessed."""
from datetime import datetime, timezone
import json
import re

ID = re.compile(r'[0-9a-f]{32}')
FORMATS = ('m4b', 'mp3', 'wav')


def decorate(obj, data, live):
    """Derive display fields, never trust an unrelated URL or stale active state."""
    key = obj["id"]
    if not isinstance(key, str) or not ID.fullmatch(key):
        raise ValueError("无效的任务编号。")
    project = obj.get("project_id")
    if isinstance(project, str) and ID.fullmatch(project):
        scope = "project"
    elif obj.get("scope") == "standalone" and not project:
        scope = "standalone"
    else:
        scope = "legacy"
    fmt = obj.get("format")
    if fmt not in FORMATS:
        fmt = next((x for x in FORMATS if obj.get("url") == f"/media/exports/{key}.{x}"), "")
    obj.update(scope=scope, format=fmt)
    if not obj.get("title"):
        obj["title"] = "旧版制作任务 · " + key[:8]
    if obj.get("status") in ("queued", "running") and not live:
        obj.update(status="failed", error="上次运行已中断，任务不会自动继续。重新生成会复用已完成的配音。")
    if obj.get("status") == "complete":
        file = data / "exports" / (key + "." + fmt)
        if fmt and file.is_file() and file.stat().st_size > 0:
            obj["url"] = f"/media/exports/{key}.{fmt}"
        else:
            obj.update(status="failed", url="", error="导出文件不存在或为空，请重新生成。")
    else:
        obj["url"] = ""
    return obj


def list_jobs(studio, scope, project_id=None):
    if scope == "project":
        studio.project(project_id)  # verify project ID and existence
    items = []
    with studio.lock:
        for path in (studio.data / "jobs").glob("*.json"):
            if not ID.fullmatch(path.stem):
                continue
            try:
                job = studio.job(path.stem)
                if job["id"] != path.stem or job.get("hidden") or job["scope"] != scope:
                    continue
                if scope == "project" and job.get("project_id") != project_id:
                    continue
                if not job.get("created_at"):
                    job["created_at"] = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
                items.append(job)
            except (OSError, ValueError, KeyError, TypeError):
                # One unreadable old file must not hide unrelated valid downloads.
                continue
    return sorted(items, key=lambda j: (j["created_at"], j["id"]), reverse=True)
