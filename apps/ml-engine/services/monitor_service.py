"""Live system, corpus, and Gemini pipeline monitor + built-in HTML dashboard."""

import html
import json
from datetime import datetime, timezone
from pathlib import Path

import psutil

from services import gemini_service
from services.config import ROOT_DIR
from tools.youtube_ingest import METADATA_DIR

_PROCESS = psutil.Process()


def _collect_video_progress() -> list[dict]:
    """Read provenance_*.json files to summarize per-video ingest, transcription & gender."""
    videos: list[dict] = []
    if not METADATA_DIR.exists():
        return videos

    for prov_path in sorted(METADATA_DIR.glob("provenance_*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            data = json.loads(prov_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        segs = [s for s in (data.get("segments") or []) if s.get("passed_gate")]
        kept = len(segs)
        transcribed = sum(1 for s in segs if (s.get("transcript") or "").strip())
        verified = sum(1 for s in segs if s.get("transcript_status") == "verified_human")
        in_tg = sum(1 for s in segs if s.get("storage_file_id"))
        seconds = round(sum(float(s.get("duration_s") or 0.0) for s in segs), 1)
        videos.append(
            {
                "video_id": data.get("video_id") or prov_path.stem.replace("provenance_", ""),
                "title": data.get("title") or "-",
                "speaker_gender": data.get("speaker_gender") or "unknown",
                "purpose": data.get("purpose") or "stt_only",
                "kept": kept,
                "stored_tg": in_tg,
                "transcribed": transcribed,
                "verified_human": verified,
                "pending_verify": max(0, transcribed - verified),
                "seconds": seconds,
            }
        )
    return videos


def get_system_monitor() -> dict:
    """Return a JSON snapshot of server resources, Gemini API health, and per-video progress."""
    vm = psutil.virtual_memory()
    swap = psutil.swap_memory()
    disk = psutil.disk_usage(str(Path(ROOT_DIR)))

    videos = _collect_video_progress()
    totals = {
        "videos": len(videos),
        "kept_segments": sum(v["kept"] for v in videos),
        "stored_tg": sum(v["stored_tg"] for v in videos),
        "transcribed": sum(v["transcribed"] for v in videos),
        "verified_human": sum(v["verified_human"] for v in videos),
        "minutes": round(sum(v["seconds"] for v in videos) / 60.0, 2),
        "male_videos": sum(1 for v in videos if v["speaker_gender"] == "male"),
        "female_videos": sum(1 for v in videos if v["speaker_gender"] == "female"),
        "unknown_gender_videos": sum(1 for v in videos if v["speaker_gender"] not in ("male", "female")),
    }

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "system": {
            "cpu_percent": psutil.cpu_percent(interval=None),
            "process_rss_mb": round(_PROCESS.memory_info().rss / (1024 * 1024), 1),
            "ram_used_mb": round((vm.total - vm.available) / (1024 * 1024), 1),
            "ram_total_mb": round(vm.total / (1024 * 1024), 1),
            "ram_percent": vm.percent,
            "swap_used_mb": round(swap.used / (1024 * 1024), 1),
            "swap_total_mb": round(swap.total / (1024 * 1024), 1),
            "disk_free_gb": round(disk.free / (1024**3), 2),
            "disk_percent": disk.percent,
        },
        "gemini": gemini_service.get_status(),
        "youtube_totals": totals,
        "videos": videos,
    }


def render_dashboard_html() -> str:
    """Render a zero-dependency live HTML dashboard (auto-refreshes every 10s)."""
    snap = get_system_monitor()
    sys_info = snap["system"]
    gem = snap["gemini"]
    gstats = gem["stats"]
    tot = snap["youtube_totals"]
    cooldowns = gem.get("cooldowns_seconds") or {}

    cooldown_badge = (
        f'<span class="badge warn">Cooldown: {html.escape(", ".join(f"{k} ({v}s)" for k, v in cooldowns.items()))}</span>'
        if cooldowns
        else '<span class="badge ok">No active cooldowns</span>'
    )
    key_badge = (
        '<span class="badge ok">GEMINI_API_KEY configured</span>'
        if gem["configured"]
        else '<span class="badge err">GEMINI_API_KEY missing</span>'
    )

    rows_html = []
    for v in snap["videos"]:
        pct_tx = int(round((v["transcribed"] / v["kept"]) * 100)) if v["kept"] else 0
        pct_ver = int(round((v["verified_human"] / v["kept"]) * 100)) if v["kept"] else 0
        gender = html.escape(str(v["speaker_gender"]))
        g_cls = "ok" if gender in ("male", "female") else "warn"
        rows_html.append(
            "<tr>"
            f"<td><code>{html.escape(v['video_id'])}</code></td>"
            f"<td>{html.escape(str(v['title'])[:55])}</td>"
            f"<td><span class='badge {g_cls}'>{gender}</span></td>"
            f"<td>{html.escape(str(v['purpose']))}</td>"
            f"<td>{v['stored_tg']}/{v['kept']}</td>"
            f"<td>{v['transcribed']}/{v['kept']} ({pct_tx}%)</td>"
            f"<td>{v['verified_human']}/{v['kept']} ({pct_ver}%)</td>"
            f"<td>{round(v['seconds']/60.0, 1)} min</td>"
            "</tr>"
        )

    table_body = "\n".join(rows_html) or "<tr><td colspan='8'>No YouTube provenance files yet.</td></tr>"
    last_err = html.escape(str(gstats.get("last_error") or "None"))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="refresh" content="10">
<title>AzLingo 1.0 — Live System Monitor</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; background:#0f172a; color:#e2e8f0; margin:0; padding:24px; }}
  h1 {{ margin:0 0 6px; font-size:22px; }}
  .sub {{ color:#94a3b8; font-size:13px; margin-bottom:20px; }}
  .grid {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap:14px; margin-bottom:20px; }}
  .card {{ background:#1e293b; border:1px solid #334155; border-radius:10px; padding:14px; }}
  .label {{ color:#94a3b8; font-size:12px; text-transform:uppercase; letter-spacing:.04em; }}
  .val {{ font-size:22px; font-weight:700; margin:6px 0 2px; }}
  .small {{ color:#cbd5e1; font-size:12px; }}
  .badge {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:12px; font-weight:600; }}
  .ok {{ background:#14532d; color:#86efac; }}
  .warn {{ background:#78350f; color:#fde68a; }}
  .err {{ background:#7f1d1d; color:#fca5a5; }}
  table {{ width:100%; border-collapse:collapse; background:#1e293b; border-radius:10px; overflow:hidden; }}
  th, td {{ padding:10px 12px; border-bottom:1px solid #334155; text-align:left; font-size:13px; }}
  th {{ background:#0b1220; color:#94a3b8; font-weight:600; }}
  a {{ color:#38bdf8; }}
  code {{ color:#f8fafc; background:#0f172a; padding:2px 5px; border-radius:4px; }}
</style>
</head>
<body>
  <h1>AzLingo 1.0 — Live Pipeline &amp; Resource Monitor</h1>
  <div class="sub">Auto-refreshes every 10s · Updated {html.escape(snap['generated_at'])} · <a href="/docs">FastAPI Docs</a> · <a href="/api/monitor">JSON API</a> · <a href="/metrics">Prometheus /metrics</a></div>

  <div class="grid">
    <div class="card">
      <div class="label">Server RAM / Swap</div>
      <div class="val">{sys_info['ram_used_mb']} / {sys_info['ram_total_mb']} MB</div>
      <div class="small">RAM {sys_info['ram_percent']}% · Swap {sys_info['swap_used_mb']}/{sys_info['swap_total_mb']} MB · ML RSS {sys_info['process_rss_mb']} MB</div>
    </div>
    <div class="card">
      <div class="label">CPU &amp; Disk</div>
      <div class="val">{sys_info['disk_free_gb']} GB Free</div>
      <div class="small">Disk used {sys_info['disk_percent']}% · CPU {sys_info['cpu_percent']}%</div>
    </div>
    <div class="card">
      <div class="label">YouTube Corpus</div>
      <div class="val">{tot['transcribed']} / {tot['kept_segments']} TX</div>
      <div class="small">{tot['minutes']} min · {tot['videos']} videos ({tot['male_videos']}M / {tot['female_videos']}F / {tot['unknown_gender_videos']}?) · Verified {tot['verified_human']}</div>
    </div>
    <div class="card">
      <div class="label">Gemini API Health</div>
      <div class="val">{gstats['ok']} OK / {gstats['rate_limited_429']} 429s</div>
      <div class="small">{key_badge} {cooldown_badge}<br>Model: <code>{html.escape(str(gstats.get('last_model') or gem['primary_model']))}</code> · Last error: {last_err}</div>
    </div>
  </div>

  <table>
    <thead>
      <tr>
        <th>Video ID</th><th>Title</th><th>Voice Gender</th><th>Purpose</th>
        <th>Telegram</th><th>Transcribed</th><th>Verified</th><th>Audio</th>
      </tr>
    </thead>
    <tbody>
      {table_body}
    </tbody>
  </table>
</body>
</html>
"""
