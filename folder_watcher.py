import subprocess
import time
import threading
from pathlib import Path

import msvcrt
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler


# ================== CONFIG ==================

WATCH_PATH = Path(r"M:\Peliculas")

PYTHON_EXE = "python"  # or full path to python.exe
SCRIPT_PATH = r"C:\dev\imdb_classifier\main.py"

VIDEO_EXTS = {".avi", ".mkv", ".mpg", ".mp4"}
MIN_SIZE_MB = 5

CHECK_INTERVAL = 2        # seconds between checks
STABLE_CHECKS = 3         # required consecutive stable checks
MAX_WAIT_SECONDS = 600    # max wait per file (10 minutes)

# ============================================


def is_file_unlocked(path: Path) -> bool:
    """
    Returns True if file is not locked by another process (Windows).
    """
    try:
        with open(path, "rb") as f:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        return True
    except OSError:
        return False


def wait_until_stable(file_path: Path) -> bool:
    """
    Wait until file size, mtime are stable AND file is unlocked.
    """
    last_size = -1
    last_mtime = -1
    stable_count = 0
    waited = 0

    while waited < MAX_WAIT_SECONDS:
        try:
            stat = file_path.stat()
        except FileNotFoundError:
            print(f"[{file_path.name}] disappeared while waiting")
            return False

        size = stat.st_size
        mtime = stat.st_mtime
        unlocked = is_file_unlocked(file_path)
        size_mb = size / (1024 * 1024)

        print(
            f"[{file_path.name}] "
            f"size={size_mb:.2f} MB "
            f"mtime={mtime} "
            f"unlocked={unlocked} "
            f"stable={stable_count}/{STABLE_CHECKS}"
        )

        if (
            size == last_size
            and mtime == last_mtime
            and unlocked
        ):
            stable_count += 1
            if stable_count >= STABLE_CHECKS:
                print(f"[{file_path.name}] file is stable")
                return True
        else:
            stable_count = 0
            last_size = size
            last_mtime = mtime

        time.sleep(CHECK_INTERVAL)
        waited += CHECK_INTERVAL

    print(f"[{file_path.name}] timed out waiting for stability")
    return False


def process_file(file_path: Path):
    print(f"[{file_path.name}] waiting for completion...")

    if not wait_until_stable(file_path):
        return

    size_mb = file_path.stat().st_size / (1024 * 1024)
    if size_mb < MIN_SIZE_MB:
        print(f"[{file_path.name}] file too small, skipping")
        return

    print(f"[{file_path.name}] running imdb classifier")

    subprocess.run(
        [PYTHON_EXE, SCRIPT_PATH, "-f", str(file_path)],
        check=False
    )


class NewFileHandler(FileSystemEventHandler):
    def on_created(self, event):
        if event.is_directory:
            return

        file_path = Path(event.src_path)

        if file_path.suffix.lower() not in VIDEO_EXTS:
            return

        print(f"[{file_path.name}] detected")

        t = threading.Thread(
            target=process_file,
            args=(file_path,),
            daemon=True
        )
        t.start()


def main():
    observer = Observer()
    observer.schedule(NewFileHandler(), str(WATCH_PATH), recursive=False)
    observer.start()

    print(f"Watching {WATCH_PATH}...")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("Stopping watcher...")
        observer.stop()

    observer.join()


if __name__ == "__main__":
    main()
