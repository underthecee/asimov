"""Spend safety of scripts/runpod_pod.py, with the RunPod API faked."""
import importlib.util
import json
import os
import signal
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location(
    "runpod_pod", os.path.join(os.path.dirname(__file__), "..", "scripts", "runpod_pod.py"))
rp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rp)


def fake_api(monkeypatch, pods, fail=()):
    deleted = []

    def call(method, path, body=None):
        if method == "GET":  # REST v2's page shape
            return {"pods": pods, "pagination": {"hasNextPage": False, "nextCursor": None}}
        pid = path.rsplit("/", 1)[1]
        if pid in fail:
            raise SystemExit(f"RunPod DELETE {path} -> 500")
        deleted.append(pid)

    monkeypatch.setattr(rp, "call", call)
    return deleted


def test_down_all_only_touches_pods_this_script_started(monkeypatch):
    deleted = fake_api(monkeypatch, [{"id": "a", "name": "asiimov-qwen3-4b"}, {"id": "b", "name": "joons-other-job"},
                                     {"id": "c", "name": None}])
    rp.down(SimpleNamespace(all=True, pod=None))
    assert deleted == ["a"]


def test_down_keeps_going_after_a_failed_delete_and_exits_nonzero(monkeypatch):
    deleted = fake_api(monkeypatch, [{"id": "a", "name": "asiimov-x"}, {"id": "b", "name": "asiimov-y"}], fail={"a"})
    with pytest.raises(SystemExit, match="a"):
        rp.down(SimpleNamespace(all=True, pod=None))
    assert deleted == ["b"]


def test_pods_list_follows_the_cursor(monkeypatch):
    pages = {"/pods": {"pods": [{"id": "a"}], "pagination": {"hasNextPage": True, "nextCursor": "x"}},
             "/pods?cursor=x": {"pods": [{"id": "b"}], "pagination": {"hasNextPage": False, "nextCursor": None}}}
    monkeypatch.setattr(rp, "call", lambda method, path, body=None: pages[path])
    assert [p["id"] for p in rp.pods_list()] == ["a", "b"]


def test_up_tries_the_next_gpu_type_when_one_is_refused(monkeypatch, tmp_path):
    seen = []

    def call(method, path, body=None):
        seen.append(body["gpu"]["id"])
        if body["gpu"]["id"] == "G1":
            raise rp.RunPodError("RunPod POST /pods -> 409: no capacity", 409)
        return {"id": "p1", "cost": 1.0, "gpu": {"id": body["gpu"]["id"]}}

    monkeypatch.setattr(rp, "call", call)
    monkeypatch.setattr(rp, "POD_DIR", str(tmp_path))
    rp.up(SimpleNamespace(model="m/x", gpu=["G1", "G2"], cloud="SECURE", max_len=8192, vllm_args="", name="t",
                          port=[], ttl_hours=0.1, stall_s=180))
    assert seen == ["G1", "G2"]


def test_ttl_cmd_is_a_background_prefix_carrying_the_terminate_script():
    import base64
    import subprocess
    cmd = rp.ttl_cmd(1793750000)
    assert cmd.startswith("(sleep $((1793750000 - $(date +%s)));") and cmd.rstrip().endswith("&")
    script = base64.b64decode(cmd.split("echo ")[1].split(" |")[0]).decode()
    assert script == rp.TTL_SCRIPT
    compile(script, "ttl", "exec")
    # Valid shell when followed by the server command it prefixes.
    assert subprocess.run(["bash", "-n", "-c", cmd + "exec vllm serve x"]).returncode == 0


def _run_stall(cmd, timeout=6):
    import subprocess
    proc = subprocess.Popen(["bash", "-c", cmd], start_new_session=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        out, _ = proc.communicate(timeout=timeout)
        return out
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        out, _ = proc.communicate()
        return out or ""


@pytest.mark.parametrize("incomplete,restarted,trips", [(True, True, True), (False, True, False), (False, False, False)])
def test_stall_watchdog_fires_only_on_a_stuck_download(monkeypatch, tmp_path, incomplete, restarted, trips):
    """2026-11-17: a shard sat .incomplete at 29.7 of ~33 GB and vLLM never served. After the one restart, the
    watchdog terminates the pod when a weight file is still incomplete and the cache stops growing; a finished
    download never trips it."""
    cache = tmp_path / "hf"
    cache.mkdir()
    (cache / ("shard.incomplete" if incomplete else "shard.safetensors")).write_bytes(b"x" * 10)
    mark = tmp_path / "mark"
    if restarted:
        mark.write_text("1")
    monkeypatch.setattr(rp, "HF_CACHE", str(cache))
    monkeypatch.setattr(rp, "TTL_SCRIPT", "print('TERMINATE')")
    out = _run_stall(rp.stall_cmd(2, every=1, mark=str(mark)).rstrip().rstrip("&"))  # the loop in the foreground
    assert ("TERMINATE" in out and "terminating" in out) == trips, out
    assert "restarting" not in out, out


def test_a_first_freeze_restarts_the_server_once_and_spares_the_shells(monkeypatch, tmp_path):
    """2026-12-04: two NVL pods froze ~7.5 min into the download and were ended at ~10.5 min. The first freeze
    writes the mark and kills the server, not the start command's forked shells, so the container restarts with
    its partial cache; it never terminates the pod."""
    import subprocess
    import time
    cache = tmp_path / "hf"
    cache.mkdir()
    (cache / "shard.incomplete").write_bytes(b"x" * 10)
    mark = tmp_path / "mark"
    monkeypatch.setattr(rp, "HF_CACHE", str(cache))
    monkeypatch.setattr(rp, "TTL_SCRIPT", "print('TERMINATE')")
    tag = f"vllm serve fake-{os.getpid()}-{time.time_ns()}"
    # a stand-in server (a process whose command line holds "vllm serve") and a shell whose text holds it too
    server = subprocess.Popen(["python3", "-c", "import time; time.sleep(60)", tag])
    shell = subprocess.Popen(["bash", "-c", f"sleep 60; : {tag}"])
    try:
        out = _run_stall(rp.stall_cmd(2, every=1, mark=str(mark)).rstrip().rstrip("&"), timeout=4)
        time.sleep(0.5)
        assert "restarting the server once" in out and "TERMINATE" not in out, out
        assert mark.exists()
        assert server.poll() is not None, "the server was not killed"
        assert shell.poll() is None, "a shell carrying the start command was killed"
    finally:
        for p in (server, shell):
            if p.poll() is None:
                p.kill()


def test_up_can_turn_hf_transfer_off(monkeypatch, tmp_path):
    seen = []

    def call(method, path, body=None):
        seen.append(body["env"])
        return {"id": "p1", "cost": 1.0, "gpu": {"id": body["gpu"]["id"]}}

    monkeypatch.setattr(rp, "call", call)
    monkeypatch.setattr(rp, "POD_DIR", str(tmp_path))
    for off in (False, True):
        rp.up(SimpleNamespace(model="m/x", gpu=["G1"], cloud="SECURE", max_len=8192, vllm_args="", name="t",
                              port=[], ttl_hours=0.1, stall_s=180, no_hf_transfer=off))
    assert [e["HF_HUB_ENABLE_HF_TRANSFER"] for e in seen] == ["1", "0"]


def test_the_agent_reports_the_download(monkeypatch, tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("pod_agent", os.path.join(os.path.dirname(rp.__file__), "pod_agent.py"))
    pa = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pa)
    cache = tmp_path / "hf" / "models--x" / "blobs"
    cache.mkdir(parents=True)
    (cache / "a.incomplete").write_bytes(b"x" * 8192)
    (cache / "b").write_bytes(b"y" * 4096)
    monkeypatch.setattr(pa, "HF_CACHE", str(tmp_path / "hf"))
    monkeypatch.setattr(pa, "STALL_MARK", str(tmp_path / "mark"))
    c = pa.cache()
    assert c["bytes"] >= 12288 and list(c["incomplete"]) == ["a.incomplete"] and c["restarted"] is None
    (tmp_path / "mark").write_text("1796420000")
    assert pa.cache()["restarted"] == "1796420000"


def test_stall_watchdog_counts_filled_holes_as_progress(monkeypatch, tmp_path):
    """Review of #86: hf_transfer writes a far chunk first, then fills the holes before it; the apparent size holds
    still while the download is healthy. The watchdog reads allocated bytes, so filling holes is progress."""
    import subprocess
    import threading
    cache = tmp_path / "hf"
    cache.mkdir()
    f = cache / "shard.incomplete"
    with open(f, "wb") as h:
        h.seek(64 << 20)
        h.write(b"x" * (1 << 20))  # the far chunk: apparent size 65 MB from the start
    stop = threading.Event()

    def fill():
        off = 0
        while not stop.is_set() and off < (64 << 20):
            with open(f, "r+b") as h:
                h.seek(off)
                h.write(b"y" * (1 << 20))
                h.flush()
                os.fsync(h.fileno())
            off += 1 << 20
            stop.wait(0.3)

    t = threading.Thread(target=fill)
    t.start()
    monkeypatch.setattr(rp, "HF_CACHE", str(cache))
    monkeypatch.setattr(rp, "TTL_SCRIPT", "print('TERMINATE')")
    cmd = rp.stall_cmd(2, every=1, mark=str(tmp_path / "mark")).rstrip().rstrip("&")
    try:
        out = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True, timeout=6).stdout
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
    finally:
        stop.set()
        t.join()
    assert "TERMINATE" not in out and "restarting" not in out, out


def test_up_exposes_a_direct_tcp_port_beside_the_proxied_ones(monkeypatch, tmp_path):
    """The fallback when the HTTP proxy fails (Steering 2026-11-20 23:21Z): `--tcp-port 8766` adds 8766/tcp."""
    bodies = []
    monkeypatch.setattr(rp, "call", lambda method, path, body=None: bodies.append(body) or {"id": "p1", "cost": 1.0})
    monkeypatch.setattr(rp, "POD_DIR", str(tmp_path))
    rp.up(SimpleNamespace(model="m/x", gpu=["G1"], cloud="SECURE", max_len=8192, vllm_args="", name="t",
                          port=[8765], tcp_port=[8766], ttl_hours=0.1, stall_s=180))
    assert bodies[0]["ports"] == ["8000/http", f"{rp.AGENT_PORT}/http", "8765/http", "8766/tcp"]


def test_up_refuses_one_port_exposed_both_ways(monkeypatch, tmp_path):
    """L42: 8765/http with 8765/tcp left neither route reachable (aipt4, 2026-11-22). Refused before any call."""
    monkeypatch.setattr(rp, "call", lambda *a, **k: pytest.fail("no pod may start"))
    with pytest.raises(SystemExit, match="both http and tcp"):
        rp.up(SimpleNamespace(model="m/x", gpu=["G1"], cloud="SECURE", max_len=8192, vllm_args="", name="t",
                              port=[8765], tcp_port=[8765], ttl_hours=0.1, stall_s=180))


def test_ports_reads_the_tcp_mapping_from_runtime(monkeypatch, capsys):
    """REST v2's shape, as a running pod returned it on 2026-11-22."""
    pod = {"id": "p1", "ports": ["8000/http", "8765/http", "8766/tcp"], "runtime": {"ports": [
        {"ip": "100.65.33.33", "private": 8000, "public": 60196, "type": "http"},
        {"ip": "103.207.149.154", "private": 8766, "public": 10239, "type": "tcp"}]}}
    monkeypatch.setattr(rp, "call", lambda method, path, body=None: pod)
    rp.ports(SimpleNamespace(pod="p1"))
    assert capsys.readouterr().out.strip() == "8766/tcp -> ws://103.207.149.154:10239/"


def test_ports_says_when_there_is_no_mapping_yet(monkeypatch, capsys):
    monkeypatch.setattr(rp, "call", lambda method, path, body=None: {"id": "p1", "ports": ["8766/tcp"]})
    rp.ports(SimpleNamespace(pod="p1"))
    assert "no tcp mapping yet" in capsys.readouterr().out


def test_tcp_relay_carries_bytes_both_ways():
    import asyncio
    import importlib.util as iu
    spec = iu.spec_from_file_location("tcp_relay", os.path.join(os.path.dirname(__file__), "..", "scripts", "tcp_relay.py"))
    relay = iu.module_from_spec(spec)
    spec.loader.exec_module(relay)

    async def run():
        async def echo(r, w):
            w.write(b"pong:" + await r.read(100))
            await w.drain()
            w.close()
        target = await asyncio.start_server(echo, "127.0.0.1", 0)
        tport = target.sockets[0].getsockname()[1]
        front = await asyncio.start_server(lambda r, w: relay.handle(r, w, tport), "127.0.0.1", 0)
        fport = front.sockets[0].getsockname()[1]
        r, w = await asyncio.open_connection("127.0.0.1", fport)
        w.write(b"ping")
        await w.drain()
        got = await asyncio.wait_for(r.read(100), 5)
        w.close()
        front.close()
        target.close()
        return got
    assert asyncio.run(run()) == b"pong:ping"


def test_after_the_restart_the_watchdog_keeps_watching_and_a_second_freeze_terminates(monkeypatch, tmp_path):
    """Review of bfbedd9: a server run as PID 1 that ignores SIGTERM stays up after the kill, so the loop keeps
    watching instead of ending. The cache stays frozen here (the kill changed nothing), and with the mark written the
    next freeze terminates the pod; the restart is said once."""
    cache = tmp_path / "hf"
    cache.mkdir()
    (cache / "shard.incomplete").write_bytes(b"x" * 10)
    mark = tmp_path / "mark"
    monkeypatch.setattr(rp, "HF_CACHE", str(cache))
    monkeypatch.setattr(rp, "TTL_SCRIPT", "print('TERMINATE')")
    out = _run_stall(rp.stall_cmd(2, every=1, mark=str(mark)).rstrip().rstrip("&"), timeout=9)
    assert out.count("restarting the server once") == 1 and mark.exists(), out
    assert "TERMINATE" in out and out.index("restarting") < out.index("terminating"), out


def test_up_serves_another_image_and_keeps_the_server_log(monkeypatch, tmp_path):
    """A model the default image doesn't serve (Qwen4-35B-A3B, 2026-12-07): its image, disk, memory share and
    environment go to the pod as given, and --keep-log keeps the server's output and the container after the server
    exits (a server that quits at startup otherwise restarts for ever with its reason lost: Qwen3.8-27B, $1.84).
    The defaults are what every earlier pod was started with."""
    seen = []

    def call(method, path, body=None):
        seen.append(body)
        return {"id": f"p{len(seen)}", "cost": 1.0, "gpu": {"id": body["gpu"]["id"]}}

    monkeypatch.setattr(rp, "call", call)
    monkeypatch.setattr(rp, "POD_DIR", str(tmp_path))
    base = dict(model="m/x", gpu=["G1"], cloud="SECURE", max_len=8192, vllm_args="--trust-remote-code", name="t",
                port=[], ttl_hours=0.1, stall_s=180)
    rp.up(SimpleNamespace(**base))
    rp.up(SimpleNamespace(**base, image="vllm/vllm-openai:qwen4", disk=120, gpu_mem=0.9, env=["A=1", "B=x=y"],
                          keep_log=True, min_cuda="13.2"))
    old, new = seen
    assert old["gpu"] == {"id": "G1", "count": 1} and new["gpu"] == {"id": "G1", "count": 1, "minCudaVersion": "13.2"}
    assert (old["image"], old["disk"]) == (rp.IMAGE, 80) and old["env"] == {"HF_HUB_ENABLE_HF_TRANSFER": "1"}
    assert "& exec vllm serve m/x " in old["cmd"][0] and "--gpu-memory-utilization 0.92 " in old["cmd"][0]
    assert old["cmd"][0].endswith("--served-model-name m/x --trust-remote-code") and "tee" not in old["cmd"][0]
    assert (new["image"], new["disk"]) == ("vllm/vllm-openai:qwen4", 120)
    assert new["env"] == {"HF_HUB_ENABLE_HF_TRANSFER": "1", "A": "1", "B": "x=y"}
    cmd = new["cmd"][0]
    assert "exec vllm" not in cmd and "--gpu-memory-utilization 0.9 " in cmd and cmd.endswith("; sleep infinity")
    once = f"--trust-remote-code) 2>&1 | tee -a {rp.VLLM_LOG}; echo {rp.VLLM_EXITED} >> {rp.VLLM_LOG}"
    assert cmd.count(once) == 2 and f"if [ -e {rp.STALL_MARK} ]; then (vllm serve m/x " in cmd
    assert json.load(open(tmp_path / "p2.json"))["image"] == "vllm/vllm-openai:qwen4"
    # --data-center pins the placement (v2 dataCenterIds); without it the body carries no such field
    assert "dataCenterIds" not in old and "dataCenterIds" not in new
    rp.up(SimpleNamespace(**base, data_center=["EU-FR-1"]))
    assert seen[2]["dataCenterIds"] == ["EU-FR-1"] and {k: v for k, v in seen[2].items() if k != "dataCenterIds"}.keys() == old.keys()


def test_up_mounts_a_volume_over_the_hf_cache_in_its_data_center(monkeypatch, tmp_path):
    seen = []

    def call(method, path, body=None):
        if method == "GET":
            return {"networkVolumes": [{"id": "v1", "dataCenter": "US-KS-2", "size": 40}], "pagination": {}}
        seen.append(body)
        return {"id": "p1", "cost": 1.0, "gpu": {"id": body["gpu"]["id"]}}

    monkeypatch.setattr(rp, "call", call)
    monkeypatch.setattr(rp, "POD_DIR", str(tmp_path))
    args = dict(model="m/x", gpu=["G1"], cloud="SECURE", max_len=8192, vllm_args="", name="t", port=[],
                ttl_hours=0.1, stall_s=180)
    rp.up(SimpleNamespace(**args, volume="v1"))
    assert seen[0]["mounts"] == {"network": [{"volumeId": "v1", "path": rp.HF_CACHE}]}
    assert seen[0]["dataCenterIds"] == ["US-KS-2"]
    rec = json.load(open(tmp_path / "p1.json"))
    assert rec["volume"] == "v1" and rec["data_center"] == "US-KS-2"
    rp.up(SimpleNamespace(**args))  # no volume: no mounts, placement left to the scheduler
    assert "mounts" not in seen[1] and "dataCenterIds" not in seen[1]


def test_up_refuses_a_volume_the_account_does_not_have(monkeypatch, tmp_path):
    monkeypatch.setattr(rp, "call", lambda m, p, b=None: {"networkVolumes": [], "pagination": {}})
    monkeypatch.setattr(rp, "POD_DIR", str(tmp_path))
    with pytest.raises(SystemExit):
        rp.up(SimpleNamespace(model="m/x", gpu=["G1"], cloud="SECURE", max_len=8192, vllm_args="", name="t",
                              port=[], ttl_hours=0.1, stall_s=180, volume="nope"))


def test_volume_creates_with_the_v2_fields(monkeypatch):
    seen = []
    monkeypatch.setattr(rp, "call", lambda m, p, b=None: seen.append((m, p, b)) or {"id": "v1"})
    rp.volume_up(SimpleNamespace(name="weights", size=40, data_center="US-KS-2", type="STANDARD"))
    assert seen == [("POST", "/network-volumes", {"name": rp.NAME_PREFIX + "weights", "size": 40,
                                                  "dataCenter": "US-KS-2", "type": "STANDARD"})]
