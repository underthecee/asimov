#!/bin/sh
set -eu

DATA_DIR="${ASIIMOV_DATA_DIR:-/data}"
OUT_DIR="${ASIIMOV_OUT:-${DATA_DIR}/world}"
DIGEST_PATH="${ASIIMOV_DIGEST:-${DATA_DIR}/world.digest.md}"
BUILD_DIR="${ASIIMOV_BUILD:-/app/build/web-live}"
PORT="${PORT:-8080}"
AGENTS="${ASIIMOV_AGENTS:-25}"
SEED="${ASIIMOV_SEED:-17}"
TPS="${ASIIMOV_TPS:-2}"
START_TICK="${ASIIMOV_START_TICK:-48}"
INVITE_FILE="/tmp/asiimov-invite"

mkdir -p "$DATA_DIR"

set -- --build "$BUILD_DIR" --host 0.0.0.0 --port "$PORT"

if [ -n "${ASIIMOV_INVITE:-}" ]; then
  umask 077
  printf '%s\n' "$ASIIMOV_INVITE" > "$INVITE_FILE"
  unset ASIIMOV_INVITE
  set -- "$@" --invite-file "$INVITE_FILE"
elif [ "${ASIIMOV_ALLOW_NO_INVITE:-0}" != "1" ]; then
  echo "error: ASIIMOV_INVITE secret is not set (refusing to start an open village)" >&2
  exit 2
fi

if [ -n "${ASIIMOV_PUBLIC_URLS:-}" ]; then
  old_ifs=$IFS
  IFS=','
  for u in $ASIIMOV_PUBLIC_URLS; do
    if [ -n "$u" ]; then
      set -- "$@" --public-url "$u"
    fi
  done
  IFS=$old_ifs
fi

if [ -n "${FLY_APP_NAME:-}" ]; then
  fly_url="https://${FLY_APP_NAME}.fly.dev"
  case ",${ASIIMOV_PUBLIC_URLS:-}," in
    *",${fly_url},"*) ;;
    *) set -- "$@" --public-url "$fly_url" ;;
  esac
fi

PRESET_FLAG="--sandbox"
if [ "${ASIIMOV_CORE_V2:-0}" = "1" ]; then
  PRESET_FLAG="--core-v2"
fi

# ASIIMOV_PER_VISITOR=1: each visitor gets a world of their own, copied from a template warmed once (nothing
# runs while nobody plays); else one shared world, at ASIIMOV_UPSTREAM or launched here.
# ASIIMOV_WARM_WAIT (default 600): the wall seconds a warm-up to START_TICK may take. A per-visitor gateway listens
# while its template warms (/healthz says ok, every page 503 until it is warm), and exits 3 if it runs out.
if [ "${ASIIMOV_PER_VISITOR:-0}" = "1" ]; then
  set -- "$@" --per-visitor --out "$OUT_DIR" \
    --sessions-dir "${ASIIMOV_SESSIONS_DIR:-${DATA_DIR}/sessions}" \
    --digests-dir "${ASIIMOV_DIGESTS_DIR:-${DATA_DIR}/digests}" \
    --template-dir "${ASIIMOV_TEMPLATE_DIR:-${DATA_DIR}/templates}" \
    --max-worlds "${ASIIMOV_MAX_WORLDS:-4}" --idle-timeout "${ASIIMOV_IDLE_TIMEOUT:-600}" \
    --max-session-s "${ASIIMOV_MAX_SESSION_S:-2700}" --keep-sessions "${ASIIMOV_KEEP_SESSIONS:-15}" \
    --start-tick "$START_TICK" --warm-wait "${ASIIMOV_WARM_WAIT:-600}" \
    --agents "$AGENTS" --seed "$SEED" --tps "$TPS" "$PRESET_FLAG"
  # ASIIMOV_RESUMABLE=1 (P2-A): a visitor's world is theirs to come back to for a week (an aw_world cookie): parked
  # under ASIIMOV_WORLDS_DIR with nothing running while they are away, reopened paused at their next hello, evicted
  # past ASIIMOV_WORLD_TTL_DAYS (7) or the oldest first past ASIIMOV_WORLDS_MAX_BYTES (600 MiB) / ASIIMOV_WORLDS_MAX (100).
  if [ "${ASIIMOV_RESUMABLE:-0}" = "1" ]; then
    set -- "$@" --resumable --worlds-dir "${ASIIMOV_WORLDS_DIR:-${DATA_DIR}/worlds}" \
      --worlds-max-bytes "${ASIIMOV_WORLDS_MAX_BYTES:-629145600}" --worlds-max "${ASIIMOV_WORLDS_MAX:-100}" \
      --world-ttl-days "${ASIIMOV_WORLD_TTL_DAYS:-7}"
  fi
  LAUNCHES=1
elif [ -n "${ASIIMOV_UPSTREAM:-}" ]; then
  set -- "$@" --upstream "$ASIIMOV_UPSTREAM"
  if [ -n "${ASIIMOV_LIVE_TOKEN:-}" ]; then
    TOKEN_FILE="/tmp/asiimov-upstream-token"
    umask 077
    printf '%s\n' "$ASIIMOV_LIVE_TOKEN" > "$TOKEN_FILE"
    unset ASIIMOV_LIVE_TOKEN
    set -- "$@" --upstream-token-file "$TOKEN_FILE"
  fi
  LAUNCHES=0
else
  set -- "$@" --launch --out "$OUT_DIR" --start-tick "$START_TICK" --warm-wait "${ASIIMOV_WARM_WAIT:-600}" \
    --digest "$DIGEST_PATH" --agents "$AGENTS" --seed "$SEED" --tps "$TPS" "$PRESET_FLAG"
  LAUNCHES=1
fi

# A hosted mind for the worlds this gateway starts (after --, for asiimov.live). Never echoed: the key is a secret.
if [ "$LAUNCHES" = "1" ]; then
  set -- "$@" --
  if [ -n "${ASIIMOV_MIND:-}" ]; then
    set -- "$@" --mind "$ASIIMOV_MIND"
  fi
  if [ -n "${ASIIMOV_LLM_URL:-}" ]; then
    set -- "$@" --llm-url "$ASIIMOV_LLM_URL"
  fi
  if [ -n "${ASIIMOV_LLM_MODEL:-}" ]; then
    set -- "$@" --llm-model "$ASIIMOV_LLM_MODEL"
  fi
  if [ -n "${ASIIMOV_LLM_KEY:-}" ]; then
    set -- "$@" --llm-key "$ASIIMOV_LLM_KEY"
  fi
  if [ -n "${ASIIMOV_LLM_BODY:-}" ]; then
    set -- "$@" --llm-body "$ASIIMOV_LLM_BODY"
  fi
  if [ -n "${ASIIMOV_LLM_EXTRA:-}" ]; then
    set -f  # split on blanks only: no globbing of the words
    for a in $ASIIMOV_LLM_EXTRA; do
      set -- "$@" "$a"
    done
    set +f
  fi
fi
unset ASIIMOV_LLM_KEY

if [ "$(id -u)" -eq 0 ]; then
  chown -R 10001:10001 "$DATA_DIR"
  [ -f "$INVITE_FILE" ] && chown 10001:10001 "$INVITE_FILE"
  [ -f /tmp/asiimov-upstream-token ] && chown 10001:10001 /tmp/asiimov-upstream-token
  exec setpriv --reuid=10001 --regid=10001 --init-groups python3 /app/scripts/web_play.py "$@"
else
  exec python3 /app/scripts/web_play.py "$@"
fi
