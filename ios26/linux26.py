"""Verify public linux-firmware blobs against the Gitiles tree. Host comparison only."""

import base64
import hashlib
import json
import subprocess
from pathlib import Path

COMMIT = "1304566db9cc447ec4192f50e7d4053426b0c295"
BASE = "https://kernel.googlesource.com/pub/scm/linux/kernel/git/iwlwifi/linux-firmware/+/" + COMMIT + "/"
GROUPS = {
    "qcom/": ("gpu", ["gmu_gen70900.bin", "gen70900_sqe.fw", "gen70900_aqe.fw"]),
    "qcom/sm8650/": ("gpu", ["gen70900_zap.mbn"]),
    "ath12k/WCN7850/hw2.0/": ("wifi", ["amss.bin", "m3.bin", "board-2.bin", "Notice.txt"]),
    "qcom/vpu/": ("iris", ["vpu33_p4_s7.mbn"]),
}


def load(lab, ref):
    stash = lab / "firmware-download"
    stash.mkdir(exist_ok=True)

    def get(path, fmt):
        tmp = stash / (path.replace("/", "_") + "." + fmt)
        if not tmp.exists():
            data = subprocess.check_output(
                ["curl", "--retry", "3", "--max-time", "60", "-fsSL", BASE + path + "?format=" + fmt]
            )
            tmp.write_bytes(data)
        return tmp.read_bytes()

    pins = {
        Path(v["path"]).name: v["sha256"]
        for v in json.loads((ref / "native/gpu-owned/firmware-pins.json").read_text()).values()
    }
    pins["vpu33_p4_s7.mbn"] = "46b7c0b75a46174ecf07ca073e224cf1fb75a0fda92b29b45a874f1f0b6c407e"
    data = {}
    for prefix, (group, files) in GROUPS.items():
        tree = json.loads(get(prefix, "JSON").split(b"\n", 1)[1])
        ids = {e["name"]: e["id"] for e in tree["entries"] if e["type"] == "blob"}
        for name in files:
            raw = base64.b64decode(get(prefix + name, "TEXT"), validate=True)
            blob = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
            if blob != ids[name]:
                raise ValueError("linux-firmware blob mismatch: " + name)
            sha = hashlib.sha256(raw).hexdigest()
            dest = lab / "linux-firmware" / group / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_bytes(raw)
            data[prefix + name] = {
                "size": len(raw),
                "git_blob": blob,
                "sha256": sha,
                "k80_match": sha == pins[name] if name in pins else None,
            }
            print(name, len(raw), sha, data[prefix + name]["k80_match"])
    (lab / "linux-firmware/WHENCE").write_bytes(base64.b64decode(get("WHENCE", "TEXT"), validate=True))
    (lab / "linux-firmware/verification.json").write_text(
        json.dumps({"source": BASE, "files": data}, indent=2) + "\n"
    )
