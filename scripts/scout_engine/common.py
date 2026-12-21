"""Shared constants and helpers. Pure functions only: no network, no cloud I/O."""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
CONFIG = json.loads((ROOT / "config" / "drive.json").read_text(encoding="utf-8"))

IST = ZoneInfo("Asia/Kolkata")
MASTER_ID = CONFIG["master_sheet_id"]
RECIPIENT = CONFIG["recipient"]
TRACKER_TITLE = CONFIG["tracker_title"]
RECORDS_TITLE = CONFIG["records_title"]
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

TRACKER_HEADERS = ["Name", "URL", "Relevance to viAct", "Deadline for submission"]
# The 13 output columns of the reference specification (Step 5A), kept in the records workbook.
REFERENCE_HEADERS = [
    "Name", "Source", "Place", "Type", "Date / Deadline", "Master Score (/100)", "Priority",
    "Business Impact", "Engagement Type", "Owner", "Timeline", "Official Link", "Remark",
]
FILTER_REASON = {"F1": "NOT-OPEN", "F2": "EARLY-STAGE", "F3": "THEME", "F4": "FEE",
                 "F5": "TRAVEL", "F6": "ENTITY", "F7": "DUPLICATE"}
# D14: tenders, procurement notices and government "I&T wishes" are not opportunities.
EXCLUSIONS = json.loads((ROOT / "config" / "exclusions.json").read_text(encoding="utf-8"))
TENDER_PATTERNS = [re.compile(x, re.IGNORECASE) for x in EXCLUSIONS["tender_patterns"]]
RETRACT_KEYS = list(EXCLUSIONS.get("retract_programme_keys", []))
TENDER = "TENDER"
ROLLING = "Rolling applications"
UNCONFIRMED = "Deadline not confirmed"
CHANNELS = [f"C{i}" for i in range(1, 7)]
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def tender_match(c: dict) -> str:
    """Return the matched tender/procurement pattern for a candidate or tracker entry, else ''."""
    if c.get("kind") == "tender":
        return "kind = tender"
    if norm(c.get("programme_key", "")) in {norm(k) for k in RETRACT_KEYS}:
        return "listed in config/exclusions.json retract_programme_keys"
    text = " | ".join(str(c.get(f, "")) for f in ("name", "type", "engagement_type"))
    for rx in TENDER_PATTERNS:
        m = rx.search(text)
        if m:
            return m.group(0)
    return ""


def today_ist() -> dt.date:
    return dt.datetime.now(IST).date()


def now_utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def is_iso_date(value: str) -> bool:
    return bool(ISO_DATE.match(value or ""))


def norm(text: str) -> str:
    """Case/width/punctuation-insensitive form used for identity comparisons."""
    text = unicodedata.normalize("NFKC", text or "").casefold()
    return re.sub(r"[^\w]+", " ", text).strip()


def url_norm(url: str) -> str:
    """Normalise a public http(s) URL for comparison; raises ValueError otherwise."""
    parts = urlsplit((url or "").strip())
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
        raise ValueError(f"Expected a public http(s) URL, got: {url!r}")
    query = sorted(
        (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid", "ref", "trk"}
    )
    host = parts.hostname.lower().removeprefix("www.")
    return urlunsplit(("https", host, parts.path.rstrip("/") or "/", urlencode(query), ""))


def read_json(path) -> dict:
    """Read JSON, transparently handling .gz files (the format used for Drive state)."""
    data = Path(path).read_bytes()
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    return json.loads(data.decode("utf-8"))


def write_json(path, obj, compress: bool = False) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(obj, ensure_ascii=False, indent=None if compress else 2, default=str).encode("utf-8")
    if compress:
        raw = gzip.compress(raw, mtime=0)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(raw)
    tmp.replace(path)
    return path


def sha256_file(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def file_ref(path) -> str:
    """Connector file reference: lets Drive/Gmail tools read a local file without base64 in context."""
    path = Path(path).resolve()
    return f"sha256:{sha256_file(path)}:{path.as_posix()}"
