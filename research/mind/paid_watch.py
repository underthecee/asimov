"""The day's paid run's watchdog (POD SPEND rule: hard cap, 3-minute stall watchdog, kill when done). Every 10 s it
sums the spend in each world's costs.jsonl. It stops every world when the total reaches --cap, or when no world has
finished a model call for --stall seconds while one still runs. It exits when no world runs. It writes its own log;
it reads no key.

  python3 -I paid_watch.py --cap 4.6 --stall 180 --log LOG --dirs DIR [DIR ...] --pids PID [PID ...]
"""
import argparse
import json
import os
import signal
import time


def alive(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:  # a finished child that no one reaped is not running
        with open(f"/proc/{pid}/stat") as f:
            return f.read().split(") ", 1)[1].split()[0] != "Z"
    except OSError:
        return False


def spent(dirs):
    total, last = 0.0, 0.0
    for d in dirs:
        p = os.path.join(d, "costs.jsonl")
        if os.path.exists(p):
            last = max(last, os.path.getmtime(p))
            with open(p) as f:
                for line in f:
                    try:
                        total += json.loads(line).get("cost") or 0
                    except ValueError:
                        pass  # a line being written
    return total, last


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cap", type=float, required=True)
    ap.add_argument("--stall", type=int, default=180)
    ap.add_argument("--log", required=True)
    ap.add_argument("--dirs", nargs="+", required=True)
    ap.add_argument("--pids", nargs="+", type=int, required=True)
    a = ap.parse_args()
    start = time.time()
    log = open(a.log, "a")

    def note(msg):
        log.write(f"{time.strftime('%H:%M:%SZ', time.gmtime())} {msg}\n")
        log.flush()

    def stop(why):
        note(f"STOP: {why}")
        for sig, wait in ((signal.SIGTERM, 15), (signal.SIGKILL, 0)):
            for pid in a.pids:
                if alive(pid):
                    try:
                        os.kill(pid, sig)
                    except OSError:
                        pass
            time.sleep(wait)
        note(f"stopped; running now: {[p for p in a.pids if alive(p)]}")

    note(f"start: cap ${a.cap}, stall {a.stall} s, worlds {a.pids}")
    beat = 0
    while True:
        total, last = spent(a.dirs)
        running = [p for p in a.pids if alive(p)]
        if not running:
            note(f"all worlds done: ${total:.4f}")
            return
        if total >= a.cap:
            stop(f"total ${total:.4f} reached the cap ${a.cap}")
            return
        if time.time() - max(last, start) > a.stall:
            stop(f"no model call finished for {a.stall} s (total ${total:.4f})")
            return
        beat += 1
        if beat % 30 == 0:
            note(f"${total:.4f}, running {running}")
        time.sleep(10)


if __name__ == "__main__":
    main()
