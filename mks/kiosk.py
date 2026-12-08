"""KortexD Kiosk — central management of Windows kiosk computers (generic: not AMIGO-specific).

A kiosk is enrolled once with a one-time enrollment code an administrator creates; it then authenticates every call
with its own device credential (`Authorization: Kiosk <kiosk_id>.<secret>`; the server keeps only an HMAC of the
secret). It reads its configuration, reports a heartbeat, fetches allowlisted management commands and sends
operational logs (never visitor conversations: free text is limited and conversation-like fields are dropped).

Software releases are signed: a release manifest (version, package URL, SHA-256, size) is signed with the release
key (ECDSA P-256, private key only on the release machine: ~/.config/amigo-kms/kiosk-release-key.pem); kiosks embed
the public key and install nothing whose manifest signature or checksum does not verify.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from sqlalchemy import BigInteger, Boolean, DateTime, Integer, String, Text, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column

from .config import get_settings
from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ------------------------------------------------------------------------------------------------ configuration
DEFAULT_APP_URL = "https://amigo.kortexd.com/"
ALLOWED_ORIGINS = ("https://amigo.kortexd.com",)      # application URLs a kiosk may be assigned (HTTPS only)
ONLINE_AFTER_S = 90                                   # a kiosk is online when its last heartbeat is this recent
COMMAND_TTL = timedelta(hours=24)
LOG_RETENTION = timedelta(days=30)

DEFAULT_CONFIG = {
    "orientation": "auto",               # auto | portrait | landscape | portrait-flipped | landscape-flipped
    "volume": 80,                        # 0..100
    "inactivity_seconds": 90,            # no touch and no audio for this long → session reset
    "operating_hours": {"enabled": False, "days": [0, 1, 2, 3, 4], "open": "08:00", "close": "18:00"},
    "presence_detection": False,         # local camera motion only (no recognition, nothing recorded)
    "preferred_microphone": "",          # device name substring ("" = Windows default)
    "preferred_camera": "",
    "preferred_speaker": "",
    "heartbeat_seconds": 30,
    "update_window": {"start": "02:00", "end": "05:00"},   # updates install only when idle, preferably here
    "exit_key": "x",                     # this key (no modifier, not while typing in a field) stops the kiosk; "" = off
    # a paired Bluetooth headset (its address, AA:BB:CC:DD:EE:FF; "" = none): the kiosk service keeps it connected
    # and AMIGO's sound (and, with headset_microphone, the microphone) goes to it while it is connected
    "bluetooth_headset": "",
    "headset_microphone": True,          # False: the kiosk's own microphone (the headset then plays at full quality)
}

# commands a kiosk executes; nothing else is ever sent or run (no shell, no scripts)
COMMANDS = {
    "restart_app": "Restart the kiosk application",
    "reboot": "Restart the computer",
    "update_now": "Check for and install an update now (when no session is active)",
    "rollback": "Return to the previous installed version",
    "maintenance_on": "Show the maintenance screen",
    "maintenance_off": "Leave maintenance mode",
    "reload_config": "Reload the configuration",
    "reset_session": "End the current visitor session",
}
POWER_COMMANDS = {"reboot"}

STATES = ("STARTING", "CONNECTING", "IDLE", "USER_DETECTED", "ACTIVE_SESSION", "SESSION_RESET", "OFFLINE",
          "UPDATING", "MAINTENANCE", "ERROR")


# ------------------------------------------------------------------------------------------------ tables
class KioskDevice(Base):
    __tablename__ = "kiosk_devices"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    secret_hmac: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(120), default="")
    municipality: Mapped[str] = mapped_column(String(120), default="")
    location: Mapped[str] = mapped_column(String(200), default="")
    app_url: Mapped[str] = mapped_column(String(300), default=DEFAULT_APP_URL)
    config: Mapped[dict] = mapped_column(JSONB, default=dict)
    config_version: Mapped[int] = mapped_column(Integer, default=1)
    channel: Mapped[str] = mapped_column(String(20), default="stable")
    pinned_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    maintenance: Mapped[bool] = mapped_column(Boolean, default=False)
    # the local administrator PIN (hidden admin mode on the kiosk): PBKDF2 hash only; the PIN itself is never stored
    admin_pin_hash: Mapped[str] = mapped_column(String(200), default="")
    # reported by the kiosk
    installed_version: Mapped[str] = mapped_column(String(40), default="")
    previous_version: Mapped[str] = mapped_column(String(40), default="")
    state: Mapped[str] = mapped_column(String(20), default="STARTING")
    hostname: Mapped[str] = mapped_column(String(120), default="")
    os_version: Mapped[str] = mapped_column(String(120), default="")
    screen: Mapped[dict] = mapped_column(JSONB, default=dict)
    devices: Mapped[dict] = mapped_column(JSONB, default=dict)
    uptime_s: Mapped[int] = mapped_column(BigInteger, default=0)
    health: Mapped[dict] = mapped_column(JSONB, default=dict)
    server_connectivity: Mapped[str] = mapped_column(String(40), default="")
    last_error: Mapped[str] = mapped_column(String(500), default="")
    last_heartbeat: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_ip: Mapped[str] = mapped_column(String(60), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class KioskEnrollment(Base):
    __tablename__ = "kiosk_enrollments"
    id: Mapped[int] = mapped_column(primary_key=True)
    code_hmac: Mapped[str] = mapped_column(String(64), unique=True)
    label: Mapped[str] = mapped_column(String(200), default="")
    defaults: Mapped[dict] = mapped_column(JSONB, default=dict)     # name / municipality / location for the kiosk
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    kiosk_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class KioskRelease(Base):
    __tablename__ = "kiosk_releases"
    version: Mapped[str] = mapped_column(String(40), primary_key=True)
    channel: Mapped[str] = mapped_column(String(20), default="stable")
    manifest: Mapped[str] = mapped_column(Text)            # the exact signed bytes (UTF-8 JSON)
    signature: Mapped[str] = mapped_column(Text)           # base64 DER ECDSA P-256 / SHA-256
    status: Mapped[str] = mapped_column(String(20), default="active")    # active | withdrawn
    notes: Mapped[str] = mapped_column(Text, default="")
    published_by: Mapped[str] = mapped_column(String(120), default="")
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class KioskCommand(Base):
    __tablename__ = "kiosk_commands"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    kiosk_id: Mapped[str] = mapped_column(String(40), index=True)
    command: Mapped[str] = mapped_column(String(40))
    args: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_by: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    not_before: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="pending")   # pending | sent | done | failed | expired
    result: Mapped[str] = mapped_column(String(500), default="")
    acked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class KioskLog(Base):
    __tablename__ = "kiosk_logs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    kiosk_id: Mapped[str] = mapped_column(String(40), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    level: Mapped[str] = mapped_column(String(10))
    event: Mapped[str] = mapped_column(String(60))
    message: Mapped[str] = mapped_column(String(500), default="")
    data: Mapped[dict] = mapped_column(JSONB, default=dict)


# ------------------------------------------------------------------------------------------------ credentials
def _hmac(value: str) -> str:
    return hmac.new(get_settings().jwt_secret.encode(), value.encode(), hashlib.sha256).hexdigest()


def new_enrollment_code() -> str:
    """Twelve characters people can type (no 0/O/1/I), shown once: XXXX-XXXX-XXXX."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    raw = "".join(secrets.choice(alphabet) for _ in range(12))
    return f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"


def normalize_code(code: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (code or "").upper())


def code_hmac(code: str) -> str:
    return _hmac("enroll:" + normalize_code(code))


def new_device_secret() -> str:
    return secrets.token_urlsafe(32)


def secret_hmac(kiosk_id: str, secret: str) -> str:
    return _hmac(f"device:{kiosk_id}:{secret}")


def authenticate(db: Session, authorization: str | None) -> KioskDevice | None:
    """The kiosk the `Authorization: Kiosk <id>.<secret>` header proves, or None."""
    if not authorization or not authorization.startswith("Kiosk "):
        return None
    token = authorization[6:].strip()
    kid, _, secret = token.partition(".")
    if not kid or not secret:
        return None
    k = db.get(KioskDevice, kid)
    if not k or not hmac.compare_digest(k.secret_hmac, secret_hmac(kid, secret)):
        return None
    return k


PIN_ITERATIONS = 210_000


def pin_hash(pin: str) -> str:
    """PBKDF2-SHA256 of the local administrator PIN (verified offline on the kiosk; 5 tries, then a lockout)."""
    if not re.fullmatch(r"\d{6,12}", pin or ""):
        raise ValueError("the administrator PIN must be 6 to 12 digits")
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, PIN_ITERATIONS, 32)
    return f"pbkdf2-sha256${PIN_ITERATIONS}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def pin_ok(pin: str, stored: str) -> bool:
    try:
        _, it, salt, dk = stored.split("$")
        got = hashlib.pbkdf2_hmac("sha256", pin.encode(), base64.b64decode(salt), int(it), 32)
        return hmac.compare_digest(got, base64.b64decode(dk))
    except (ValueError, TypeError):
        return False


# ------------------------------------------------------------------------------------------------ validation
def valid_app_url(url: str) -> str:
    u = urlsplit((url or "").strip())
    origin = f"{u.scheme}://{u.netloc}".lower()
    if u.scheme != "https" or origin not in ALLOWED_ORIGINS:
        raise ValueError(f"the application URL must be on an approved HTTPS origin: {', '.join(ALLOWED_ORIGINS)}")
    return url.strip()


_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def valid_config(value: dict, previous: dict | None = None) -> dict:
    v = {**DEFAULT_CONFIG, **(previous or {}), **{k: value[k] for k in DEFAULT_CONFIG if k in (value or {})}}
    if v["orientation"] not in ("auto", "portrait", "landscape", "portrait-flipped", "landscape-flipped"):
        raise ValueError("orientation must be auto, portrait, landscape, portrait-flipped or landscape-flipped")
    for key, lo, hi in (("volume", 0, 100), ("inactivity_seconds", 15, 3600), ("heartbeat_seconds", 10, 600)):
        try:
            v[key] = int(v[key])
        except (TypeError, ValueError) as e:
            raise ValueError(f"{key} must be a whole number") from e
        if not lo <= v[key] <= hi:
            raise ValueError(f"{key} must be between {lo} and {hi}")
    oh = {**DEFAULT_CONFIG["operating_hours"], **(v.get("operating_hours") or {})}
    if not (_HHMM.match(str(oh["open"])) and _HHMM.match(str(oh["close"]))):
        raise ValueError("operating hours must be HH:MM")
    if not isinstance(oh["days"], list) or any(d not in range(7) for d in oh["days"]):
        raise ValueError("operating days are 0 (Sunday) to 6 (Saturday)")
    v["operating_hours"] = {"enabled": bool(oh["enabled"]), "days": sorted(set(oh["days"])), "open": oh["open"],
                            "close": oh["close"]}
    uw = {**DEFAULT_CONFIG["update_window"], **(v.get("update_window") or {})}
    if not (_HHMM.match(str(uw["start"])) and _HHMM.match(str(uw["end"]))):
        raise ValueError("the update window must be HH:MM")
    v["update_window"] = {"start": uw["start"], "end": uw["end"]}
    v["presence_detection"] = bool(v["presence_detection"])
    ek = str(v.get("exit_key") or "").strip().lower()
    if ek and not re.fullmatch(r"[a-z0-9]", ek):
        raise ValueError("the exit key must be one letter or digit (empty = no exit key)")
    v["exit_key"] = ek
    for key in ("preferred_microphone", "preferred_camera", "preferred_speaker"):
        v[key] = str(v[key] or "")[:120]
    v["bluetooth_headset"] = bluetooth_address(v.get("bluetooth_headset"))
    v["headset_microphone"] = bool(v.get("headset_microphone", True))
    return v


def bluetooth_address(raw) -> str:
    """A Bluetooth address as AA:BB:CC:DD:EE:FF ("" = none); accepts - or no separators and any case."""
    hexes = re.sub(r"[\s:\-.]", "", str(raw or "")).upper()
    if not hexes:
        return ""
    if not re.fullmatch(r"[0-9A-F]{12}", hexes) or hexes in ("000000000000", "FFFFFFFFFFFF"):
        raise ValueError("the Bluetooth headset address must look like AA:BB:CC:DD:EE:FF (12 hexadecimal digits)")
    return ":".join(hexes[i:i + 2] for i in range(0, 12, 2))


# ------------------------------------------------------------------------------------------------ releases
def _version_key(v: str) -> tuple:
    return tuple(int(x) if x.isdigit() else 0 for x in re.split(r"[.\-+]", v or "0"))


def latest_release(db: Session, channel: str = "stable") -> KioskRelease | None:
    rows = db.scalars(select(KioskRelease).where(KioskRelease.status == "active", KioskRelease.channel == channel)).all()
    return max(rows, key=lambda r: _version_key(r.version), default=None)


def target_release(db: Session, k: KioskDevice) -> KioskRelease | None:
    """The version this kiosk should run: its pinned version (rollback or a scheduled one), else its channel's latest."""
    if k.pinned_version:
        r = db.get(KioskRelease, k.pinned_version)
        if r and r.status == "active":
            return r
    return latest_release(db, k.channel)


def key_path() -> Path:
    return Path.home() / ".config" / "amigo-kms" / "kiosk-release-key.pem"


def generate_key() -> str:
    """Create the release signing key (once) and return the public key PEM to embed in the kiosk build."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    p = key_path()
    if p.exists():
        raise ValueError(f"{p} already exists (never replace a release key that kiosks trust)")
    key = ec.generate_private_key(ec.SECP256R1())
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()))
    p.chmod(0o600)
    return public_pem()


def public_pem() -> str:
    from cryptography.hazmat.primitives import serialization
    key = serialization.load_pem_private_key(key_path().read_bytes(), None)
    return key.public_key().public_bytes(serialization.Encoding.PEM,
                                         serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def sign(data: bytes) -> str:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key = serialization.load_pem_private_key(key_path().read_bytes(), None)
    return base64.b64encode(key.sign(data, ec.ECDSA(hashes.SHA256()))).decode()


def verify(data: bytes, signature_b64: str, public_key_pem: str) -> bool:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    pub = serialization.load_pem_public_key(public_key_pem.encode())
    try:
        pub.verify(base64.b64decode(signature_b64), data, ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError):
        return False


def build_manifest(version: str, channel: str, files: dict[str, Path], base_url: str, notes: str = "") -> bytes:
    """The release manifest: every file's URL, SHA-256 and size. Its bytes are what is signed."""
    entries = {}
    for role, path in files.items():
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        entries[role] = {"name": path.name, "url": f"{base_url.rstrip('/')}/{version}/{path.name}",
                         "sha256": h.hexdigest(), "size": path.stat().st_size}
    m = {"product": "KortexD Kiosk", "version": version, "channel": channel,
         "released_at": utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), "files": entries, "notes": notes[:2000]}
    return json.dumps(m, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


# ------------------------------------------------------------------------------------------------ logs (privacy)
_PRIVATE_KEYS = re.compile(r"text|question|answer|transcript|conversation|message_body|utterance|audio|image|frame|"
                           r"photo|password|secret|token|pin", re.I)


def clean_log(entry: dict) -> dict | None:
    """An operational log entry as stored: level/event/short message and scalar data; conversation-like or secret
    fields are dropped (visitor conversations never enter operational logs)."""
    level = str(entry.get("level") or "info").lower()
    if level not in ("debug", "info", "warn", "error"):
        level = "info"
    event = re.sub(r"[^a-z0-9_.\-]", "", str(entry.get("event") or "").lower())[:60]
    if not event:
        return None
    data = {}
    for k, v in (entry.get("data") or {}).items():
        if len(data) >= 20 or _PRIVATE_KEYS.search(str(k)):
            continue
        if isinstance(v, (int, float, bool)) or v is None:
            data[str(k)[:40]] = v
        elif isinstance(v, str):
            data[str(k)[:40]] = v[:200]
    try:
        ts = datetime.fromisoformat(str(entry.get("ts")).replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        ts = utcnow()
    return {"ts": ts, "level": level, "event": event, "message": str(entry.get("message") or "")[:500], "data": data}


def online(k: KioskDevice) -> bool:
    return bool(k.last_heartbeat and utcnow() - k.last_heartbeat < timedelta(seconds=ONLINE_AFTER_S))


def device_view(k: KioskDevice, db: Session | None = None) -> dict:
    target = target_release(db, k) if db is not None else None
    return {"id": k.id, "name": k.name, "municipality": k.municipality, "location": k.location, "app_url": k.app_url,
            "config": valid_config(k.config or {}), "config_version": k.config_version, "channel": k.channel,
            "admin_pin_set": bool(k.admin_pin_hash),
            "pinned_version": k.pinned_version, "enabled": k.enabled, "maintenance": k.maintenance,
            "installed_version": k.installed_version, "previous_version": k.previous_version,
            "available_version": target.version if target else None, "online": online(k), "state": k.state,
            "hostname": k.hostname, "os_version": k.os_version, "screen": k.screen or {}, "devices": k.devices or {},
            "uptime_s": k.uptime_s, "health": k.health or {}, "server_connectivity": k.server_connectivity,
            "last_error": k.last_error, "last_heartbeat": k.last_heartbeat.isoformat() if k.last_heartbeat else None,
            "last_ip": k.last_ip, "created_at": k.created_at.isoformat() if k.created_at else None}


# ------------------------------------------------------------------------------------------------ resident chat access
# The resident chat can be limited to the KortexD kiosks (owner 2026-12-09: "whole chat kiosk-only"; setting
# chat_access.kiosk_only). A kiosk's background service (SYSTEM) gets a short-lived chat token with its device
# credential and leaves it where the kiosk screen can read it; the screen sends it with its requests (X-Kiosk-Chat).
# The device secret itself never reaches the screen. Token: "<kiosk_id>.<expiry unix>.<hmac>", valid 24 hours.
CHAT_TOKEN_SECONDS = 24 * 3600


def chat_token(kiosk_id: str, now: float | None = None) -> tuple[str, int]:
    import time
    exp = int((now or time.time()) + CHAT_TOKEN_SECONDS)
    return f"{kiosk_id}.{exp}.{_hmac(f'chat:{kiosk_id}:{exp}')}", exp


def chat_token_kiosk(db: Session, token: str | None, now: float | None = None) -> KioskDevice | None:
    """The enrolled, enabled kiosk a valid, unexpired chat token names, or None."""
    import time
    if not token or token.count(".") != 2:
        return None
    kid, exp, mac = token.split(".")
    if not exp.isdigit() or int(exp) < (now or time.time()):
        return None
    if not hmac.compare_digest(mac, _hmac(f"chat:{kid}:{exp}")):
        return None
    k = db.get(KioskDevice, kid)
    return k if k and k.enabled else None
