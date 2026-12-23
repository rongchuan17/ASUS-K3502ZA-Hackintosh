from pathlib import Path
import signal
import sqlite3
import subprocess
import time

directory = Path(__file__).resolve().parent
application = directory / "CameraCompare.app"
database = Path.home() / "Library/Application Support/com.apple.TCC/TCC.db"
report = directory / "camera-compare.log"
requirement = (directory / "camera.csreq").read_bytes()
client = "local.asus.camera-frame-check"
service = "kTCCServiceCamera"
selector = "service = ? AND client = ? AND client_type = 0"
identity = (service, client)

def interrupt(signum, frame):
    raise SystemExit(f"Interrupted by signal {signum}")

signal.signal(signal.SIGTERM, interrupt)
signal.signal(signal.SIGINT, interrupt)
subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(application)], check=True)
signature = subprocess.run(
    ["/usr/bin/codesign", "-d", "-r-", str(application)],
    capture_output=True, text=True, check=True,
)
if 'cdhash H"0a34b82aad48ef18cfa728afa0c66d24872fa7f5"' not in signature.stdout:
    raise SystemExit("The checked program signature changed")

connection = sqlite3.connect(database, timeout=5)
modified = int(time.time())
granted = False
try:
    with connection:
        if connection.execute(f"SELECT 1 FROM access WHERE {selector}", identity).fetchone():
            raise SystemExit("An existing camera permission needs to be preserved")
        connection.execute(
            """INSERT INTO access (
                service, client, client_type, auth_value, auth_reason, auth_version,
                csreq, policy_id, indirect_object_identifier_type,
                indirect_object_identifier, indirect_object_code_identity, flags,
                last_modified, pid, pid_version, boot_uuid, last_reminded
            ) VALUES (?, ?, 0, 2, 2, 1, ?, NULL, 0, 'UNUSED', NULL, 0,
                ?, NULL, NULL, 'UNUSED', ?)""",
            (service, client, requirement, modified, modified),
        )
    granted = True
    print("Temporary camera permission added for the checked program.", flush=True)
    previous_size = report.stat().st_size if report.exists() else 0
    subprocess.run(["/usr/bin/open", "-n", str(application)], check=True)
    deadline = time.monotonic() + 65
    while time.monotonic() < deadline:
        if report.exists():
            with report.open("rb") as stream:
                stream.seek(previous_size)
                new_report = stream.read().decode("utf-8", errors="replace")
            if "FINISH " in new_report:
                print(new_report.strip(), flush=True)
                break
        time.sleep(0.5)
    else:
        print("The test reached its time limit.", flush=True)
finally:
    if granted:
        subprocess.run(
            ["/usr/bin/tccutil", "reset", "Camera", client],
            capture_output=True, text=True,
        )
        with connection:
            connection.execute(
                f"DELETE FROM access WHERE {selector} AND csreq = ? AND last_modified = ?",
                (*identity, requirement, modified),
            )
        remaining = connection.execute(f"SELECT 1 FROM access WHERE {selector}", identity).fetchone()
        print(f"Temporary camera permission removed: {remaining is None}", flush=True)
    connection.close()
