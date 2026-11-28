#!/usr/bin/env bash
# Single human entry point for environment preparation.
#
# Runs on the host by default: verifies the container, optionally imports the
# local ModelScope cache into the bind-mounted workspace, then delegates all
# real work to `python3 -m lingbot_env` inside the container.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONTAINER="${LINGBOT_CONTAINER:-cuda12_8_torch_2_9_1_core_dev}"

# ModelScope has used two cache layouts across versions; accept whichever exists.
default_cache() {
  local c
  for c in \
    "$HOME/.cache/modelscope/hub/models/Robbyant/lingbot-map-v2" \
    "$HOME/.cache/modelscope/models/Robbyant--lingbot-map-v2/snapshots/master"; do
    [ -d "$c" ] && { printf '%s' "$c"; return; }
  done
  printf '%s' "$HOME/.cache/modelscope/hub/models/Robbyant/lingbot-map-v2"
}

CACHE="${LINGBOT_MODEL_CACHE:-$(default_cache)}"

# FlashInfer puts its JIT cache under $FLASHINFER_WORKSPACE_BASE/.cache/flashinfer
# (the FLASHINFER_CACHE_DIR override only applies on Windows). The container's
# /home/dev/.cache is root-owned, so point the base at the mounted workspace.
export FLASHINFER_WORKSPACE_BASE="${FLASHINFER_WORKSPACE_BASE:-$ROOT}"
mkdir -p "$ROOT/.cache"
CACHE_TARGET="$ROOT/models/Robbyant/lingbot-map-v2"
ARGS=("$@")
CMD="${1:-prepare}"

log() { printf '%s\n' "$*" >&2; }
die() { printf '错误: %s\n' "$*" >&2; exit 1; }

quote_args() {
  local out="" a
  for a in "${ARGS[@]}"; do out+=" $(printf '%q' "$a")"; done
  printf '%s' "$out"
}

run_local() {
  cd "$ROOT"
  PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}" exec python3 -m lingbot_env "$@"
}

import_cache() {
  [ -d "$CACHE" ] || return 0
  [ -e "$CACHE_TARGET" ] && return 0
  log "复制本地模型缓存到挂载目录: $CACHE_TARGET"
  PYTHONPATH="$ROOT/src" python3 -m lingbot_env.import_cache \
    --source "$CACHE" --target "$CACHE_TARGET" >/dev/null \
    || die "复制本地模型缓存失败"
}

# Already inside the container: run directly.
if [ "${LINGBOT_IN_CONTAINER:-0}" = "1" ] || [ -f /.dockerenv ]; then
  run_local "$@"
fi

command -v docker >/dev/null 2>&1 || die "宿主机未找到 docker 命令"
docker inspect "$CONTAINER" >/dev/null 2>&1 || die "容器 $CONTAINER 不存在或不可访问"

if [ "$CMD" = "prepare" ]; then
  import_cache
fi

QUOTED="$(quote_args)"
{
  printf 'cd %q && ' "$ROOT"
  printf 'LINGBOT_IN_CONTAINER=1 PYTHONPATH=%q python3 -m lingbot_env%s\n' "$ROOT/src" "$QUOTED"
} > /tmp/lingbot_env_cmd.$$
trap 'rm -f /tmp/lingbot_env_cmd.$$' EXIT

ACTUAL_NAME="$(docker inspect "$CONTAINER" --format '{{.Name}}' | sed 's#^/##')"
ACTUAL_IMAGE="$(docker inspect "$CONTAINER" --format '{{.Config.Image}}')"
ACTUAL_DIGEST="$(docker image inspect "$ACTUAL_IMAGE" --format '{{.Id}}' 2>/dev/null || echo unknown)"

docker exec \
  -e LINGBOT_IN_CONTAINER=1 \
  -e "FLASHINFER_WORKSPACE_BASE=$FLASHINFER_WORKSPACE_BASE" \
  -e LINGBOT_IDENTITY_VERIFIED=1 \
  -e "LINGBOT_CONTAINER_NAME=$ACTUAL_NAME" \
  -e "LINGBOT_IMAGE_REF=$ACTUAL_IMAGE" \
  -e "LINGBOT_IMAGE_DIGEST=$ACTUAL_DIGEST" \
  -w "$ROOT" "$CONTAINER" \
  bash -lc "$(cat /tmp/lingbot_env_cmd.$$)"
