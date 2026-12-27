"""Use an existing Docker endpoint or a private, temporary Podman API socket."""

from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time


def engine(home):
    """Respect an explicitly configured Docker endpoint before Forge defaults."""
    path = home / "container-engine"
    if os.environ.get("DOCKER_HOST") or os.environ.get("DOCKER_CONTEXT"):
        return "docker"
    value = os.environ.get("FORGE_CONTAINER_ENGINE") or (
        path.read_text(encoding="utf-8").strip() if path.is_file() else "docker"
    )
    if value not in {"docker", "podman"}:
        raise ValueError("FORGE_CONTAINER_ENGINE must be docker or podman")
    return value


@contextmanager
def container_env(home):
    """Keep the socket local to the calling command and preserve upstream run flags."""
    env = os.environ.copy()
    if not shutil.which("docker") and (home / "docker-cli/bin/docker").is_file():
        env["PATH"] = str(home / "docker-cli/bin") + os.pathsep + env.get("PATH", "")
    if engine(home) == "docker":
        yield env
        return
    if not shutil.which("podman") or not shutil.which("docker", path=env["PATH"]):
        raise ValueError("Podman mode requires both podman and the real Docker CLI")
    if os.geteuid() == 0:
        raise ValueError("Forge's Podman service is restricted to rootless users")
    with tempfile.TemporaryDirectory(prefix="forge-api-", dir="/tmp") as tmp:
        sock = Path(tmp) / "engine.sock"
        env["DOCKER_HOST"] = "unix://" + str(sock)
        service = subprocess.Popen(
            ["podman", "system", "service", "--time", "0", env["DOCKER_HOST"]],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
        )
        try:
            until = time.monotonic() + 10
            while not sock.is_socket():
                if service.poll() is not None or time.monotonic() >= until:
                    raise ValueError("Local Podman API did not start")
                time.sleep(0.05)
            yield env
        finally:
            if service.poll() is None:
                service.terminate()
                try:
                    service.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    service.kill()
                    service.wait()


def probe(home, image):
    """Check the actual server and image without pulling images or running containers."""
    try:
        with container_env(home) as env:
            if not shutil.which("docker", path=env.get("PATH")):
                return "missing", "Docker CLI missing"
            name = engine(home)
            for args, reason in [
                (["info"], "container endpoint unreachable"),
                (["image", "inspect", image], "agent image missing or inaccessible"),
            ]:
                result = subprocess.run(
                    ["docker", *args],
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=15,
                )
                if result.returncode:
                    return "missing", f"{name} · {reason}"
            if name == "podman":
                # An accessible API does not imply support for the final evaluator's
                # UID mapping, resource limits, mounts or GPU flags.
                return (
                    "unverified",
                    "Podman API and image found. Verify the evaluator's isolation on the actual worker.",
                )
            return "present", "Docker API and configured agent image found"
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return "missing", "Container host check failed. Verify the selected engine."
