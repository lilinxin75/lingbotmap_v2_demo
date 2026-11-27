"""Container identity verification through the mounted Docker socket."""

from __future__ import annotations

import os
import socket
import subprocess
from pathlib import Path
from typing import Callable, Mapping

from .config import EnvironmentConfig
from .errors import LingbotError

Runner = Callable[[list[str]], subprocess.CompletedProcess]


def _default_runner(command: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True, timeout=20)


def _normalise_image(reference: str) -> str:
    reference = reference.strip()
    for prefix in ("docker.io/library/", "docker.io/", "index.docker.io/"):
        if reference.startswith(prefix):
            reference = reference[len(prefix) :]
    return reference


def _assert_matches(config: EnvironmentConfig, actual_name: str, actual_image: str) -> None:
    if actual_name != config.container_name:
        raise LingbotError(
            "identity",
            f"容器名 {config.container_name}",
            f"实际容器名 {actual_name or '<unknown>'}",
            "通过 scripts/bootstrap.sh 使用 LINGBOT_CONTAINER 指定正确容器",
        )
    if _normalise_image(actual_image) != _normalise_image(config.container_image):
        raise LingbotError(
            "identity",
            f"镜像 {config.container_image}",
            f"实际镜像 {actual_image or '<unknown>'}",
            "使用 config/environment.yaml 声明的镜像重建容器",
        )


def verify_container(
    config: EnvironmentConfig,
    runner: Runner | None = None,
    environ: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Return container identity facts, or raise LingbotError (fail closed).

    The host entry point performs the authoritative docker inspect (the container
    user may not have socket access) and passes the results through
    LINGBOT_IDENTITY_VERIFIED / LINGBOT_CONTAINER_NAME / LINGBOT_IMAGE_REF.
    Direct in-container runs fall back to the mounted docker socket.
    """
    runner = runner or _default_runner
    environ = environ or os.environ
    if not Path("/.dockerenv").exists():
        raise LingbotError(
            "identity",
            "运行在容器内",
            "未检测到 /.dockerenv",
            "请通过 scripts/bootstrap.sh 在宿主机执行，或进入目标容器后重试",
        )

    if environ.get("LINGBOT_IDENTITY_VERIFIED") == "1":
        actual_name = environ.get("LINGBOT_CONTAINER_NAME", "")
        actual_image = environ.get("LINGBOT_IMAGE_REF", "")
        digest = environ.get("LINGBOT_IMAGE_DIGEST", "") or "unknown"
        _assert_matches(config, actual_name, actual_image)
        return {
            "name": actual_name,
            "image_ref": actual_image,
            "image_digest": digest,
            "workspace": str(config.workspace),
        }

    hostname = socket.gethostname()
    try:
        name_proc = runner(["docker", "inspect", hostname, "--format", "{{.Name}}"])
        image_proc = runner(["docker", "inspect", hostname, "--format", "{{.Config.Image}}"])
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        raise LingbotError(
            "identity",
            "可访问 /var/run/docker.sock 与 docker CLI",
            f"调用 docker inspect 失败: {exc}",
            "确认容器启动时挂载了 docker.sock，或改用宿主入口执行",
        ) from exc

    if name_proc.returncode != 0:
        raise LingbotError(
            "identity",
            "可通过 docker socket 查询自身容器",
            (name_proc.stderr or "docker inspect 失败").strip(),
            "挂载 /var/run/docker.sock 与 docker CLI 后重试",
        )

    actual_name = name_proc.stdout.strip().lstrip("/")
    actual_image = image_proc.stdout.strip()
    if actual_name != config.container_name:
        raise LingbotError(
            "identity",
            f"容器名 {config.container_name}",
            f"实际容器名 {actual_name or '<unknown>'}",
            "通过 scripts/bootstrap.sh 使用 LINGBOT_CONTAINER 指定正确容器",
        )
    if _normalise_image(actual_image) != _normalise_image(config.container_image):
        raise LingbotError(
            "identity",
            f"镜像 {config.container_image}",
            f"实际镜像 {actual_image or '<unknown>'}",
            "使用 config/environment.yaml 声明的镜像重建容器",
        )

    digest_proc = runner(["docker", "image", "inspect", actual_image, "--format", "{{.Id}}"])
    digest = digest_proc.stdout.strip() if digest_proc.returncode == 0 else "unknown"
    return {
        "name": actual_name,
        "image_ref": actual_image,
        "image_digest": digest or "unknown",
        "workspace": str(config.workspace),
    }
