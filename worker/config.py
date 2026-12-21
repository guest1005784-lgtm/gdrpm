import json
import os
import tempfile
from pathlib import Path

BASE_DIR = Path(os.environ.get("GDRPM_DATA_DIR") or Path.cwd() / "data").resolve()
CONFIG_PATH = BASE_DIR / "config.json"
STATE_PATH = BASE_DIR / "state.json"
VAPID_PATH = BASE_DIR / "vapid.json"

DEFAULT_CONFIG = {
    "alerts": {
        "enabled": True,
        "minutes": [10],
        "checkIntervalSec": 30,
        "notifyOnAssign": True,
        "notifyOnError": True,
    },
    "autoExtend": {
        "enabled": True,
        "defaultMinutes": 60,
        "maxTotalMinutes": 120,
        "notifyOnExtend": True,
        "nicknames": [],
    },
    "scheduler": {
        "enabled": False,
        "intervalMinutes": 10,
        "productSeq": None,
        "excludedBays": [],
        "rules": [
            {
                "id": "weekday",
                "label": "평일",
                "enabled": True,
                "days": [1, 2, 3, 4, 5],
                "start": "09:00",
                "end": "21:00",
            },
            {
                "id": "weekend",
                "label": "주말",
                "enabled": False,
                "days": [0, 6],
                "start": "09:00",
                "end": "20:00",
            },
        ],
    },
}

DEFAULT_STATE = {
    "auth": None,
    "subscriptions": [],
    "sentAlerts": {},
    "extendedAssignIds": {},
    "lastSchedulerRun": 0,
    "lastAlertRun": 0,
}


def _refresh_paths():
    global BASE_DIR, CONFIG_PATH, STATE_PATH, VAPID_PATH
    BASE_DIR = Path(os.environ.get("GDRPM_DATA_DIR") or Path.cwd() / "data").resolve()
    CONFIG_PATH = BASE_DIR / "config.json"
    STATE_PATH = BASE_DIR / "state.json"
    VAPID_PATH = BASE_DIR / "vapid.json"


def load_dotenv(env_path=None):
    path = Path(env_path) if env_path else (Path.cwd() / ".env")
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value
    _refresh_paths()


def ensure_data_dir():
    BASE_DIR.mkdir(parents=True, exist_ok=True)


def atomic_write_json(path: Path, data, mode=0o600):
    ensure_data_dir()
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.chmod(tmp_name, mode)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _deep_merge(default, incoming):
    if not isinstance(default, dict) or not isinstance(incoming, dict):
        return incoming if incoming is not None else default
    out = {}
    for k, v in default.items():
        if k in incoming:
            out[k] = _deep_merge(v, incoming[k]) if isinstance(v, dict) else incoming[k]
        else:
            out[k] = json.loads(json.dumps(v))
    for k, v in incoming.items():
        if k not in out:
            out[k] = v
    return out


def load_config():
    ensure_data_dir()
    if not CONFIG_PATH.is_file():
        cfg = json.loads(json.dumps(DEFAULT_CONFIG))
        atomic_write_json(CONFIG_PATH, cfg, mode=0o600)
        return cfg
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        return _deep_merge(DEFAULT_CONFIG, raw)
    except Exception:
        return json.loads(json.dumps(DEFAULT_CONFIG))


def save_config(cfg):
    merged = _deep_merge(DEFAULT_CONFIG, cfg)
    atomic_write_json(CONFIG_PATH, merged, mode=0o600)
    return merged


def load_state():
    ensure_data_dir()
    if not STATE_PATH.is_file():
        return json.loads(json.dumps(DEFAULT_STATE))
    try:
        raw = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        return _deep_merge(DEFAULT_STATE, raw)
    except Exception:
        return json.loads(json.dumps(DEFAULT_STATE))


def save_state(state):
    atomic_write_json(STATE_PATH, state, mode=0o600)
