#!/usr/bin/env bash
# Python / FastAPI 项目的 init.sh（改自 learn-harness-engineering/docs/zh/resources/templates/init.sh）
# 位置：docs/harness/init.sh。用法：在项目根执行 ./docs/harness/init.sh [--skip-install]
# 环境变量：SKIP_INSTALL=1 跳过依赖安装；RUN_START_COMMAND=1 直接启动服务；APP_MODULE 覆盖入口。
# 脚本会把工作目录切到仓库根（脚本所在目录向上两级），所以在哪调用都行。
set -euo pipefail

SKIP_INSTALL="${SKIP_INSTALL:-0}"
while [ "$#" -gt 0 ]; do
  case "$1" in
    --skip-install)
      SKIP_INSTALL=1
      shift
      ;;
    -h|--help)
      echo "用法: ./docs/harness/init.sh [--skip-install]"
      echo "选项:"
      echo "  --skip-install   跳过 pip / uv 依赖安装（等价于 SKIP_INSTALL=1）"
      echo "  -h, --help       显示帮助信息"
      exit 0
      ;;
    *)
      echo "未知参数: $1" >&2
      echo "用法: ./docs/harness/init.sh [--skip-install]" >&2
      exit 2
      ;;
  esac
done

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

resolve_venv_python() {
  local venv_dir="$1"
  local candidate=""
  if [ -x "$venv_dir/Scripts/python.exe" ]; then
    candidate="$venv_dir/Scripts/python.exe"
  elif [ -x "$venv_dir/bin/python" ]; then
    candidate="$venv_dir/bin/python"
  else
    return 1
  fi

  if "$candidate" -c "import tempfile; tempfile.TemporaryFile().close()" >/dev/null 2>&1; then
    PY="$candidate"
    return 0
  fi

  # Windows 共享工作树 .venv 若因低完整性标签无法写临时目录，回退到其 pyvenv.cfg 基础解释器 + site-packages
  local cfg="$venv_dir/pyvenv.cfg"
  local site_packages="$venv_dir/Lib/site-packages"
  if [ -f "$cfg" ] && [ -d "$site_packages" ]; then
    local home_dir
    home_dir="$(sed -n 's/^[[:space:]]*home[[:space:]]*=[[:space:]]*//p' "$cfg" | head -n 1 | tr -d '\r')"
    if [ -n "$home_dir" ]; then
      local base_py="$home_dir/python.exe"
      if command -v cygpath >/dev/null 2>&1; then
        base_py="$(cygpath -u "$home_dir")/python.exe"
      fi
      if [ -x "$base_py" ] && "$base_py" -c "import tempfile; tempfile.TemporaryFile().close()" >/dev/null 2>&1; then
        local sp_native="$site_packages"
        command -v cygpath >/dev/null 2>&1 && sp_native="$(cygpath -w "$site_packages")"
        PY="$base_py"
        if [ -n "${PYTHONPATH:-}" ]; then
          export PYTHONPATH="$sp_native;$PYTHONPATH"
        else
          export PYTHONPATH="$sp_native"
        fi
        return 0
      fi
    fi
  fi

  PY="$candidate"
  return 0
}

PY=""
if ! resolve_venv_python ".venv"; then
  MAIN_WORKTREE=""
  if command -v git >/dev/null 2>&1; then
    COMMON_DIR="$(git rev-parse --git-common-dir 2>/dev/null || true)"
    if [ -n "$COMMON_DIR" ]; then
      MAIN_WORKTREE="$(cd "$COMMON_DIR/.." 2>/dev/null && pwd || true)"
    fi
  fi
  if [ -n "$MAIN_WORKTREE" ] && resolve_venv_python "$MAIN_WORKTREE/.venv"; then
    :
  else
    PY="$(command -v python || command -v python3)"
  fi
fi

APP_MODULE="${APP_MODULE:-app.main:app}"

echo "==> 当前目录: $PWD"
echo "==> 解释器: $PY"

echo "==> 同步依赖"
if [ "$SKIP_INSTALL" = "1" ]; then
  echo "    (已跳过依赖安装: --skip-install / SKIP_INSTALL=1)"
elif [ -f requirements.txt ]; then
  if "$PY" -m pip --version >/dev/null 2>&1; then
    "$PY" -m pip install -q -r requirements.txt
  elif command -v uv >/dev/null 2>&1; then
    # uv 建的 venv 里没有 pip；git-bash 下 uv 只认 Windows 路径，故用 cygpath 转换
    UV_PY="$PY"; command -v cygpath >/dev/null 2>&1 && UV_PY="$(cygpath -w "$PY")"
    uv pip install -q --python "$UV_PY" -r requirements.txt
  else
    echo "    (既没有 pip 也没有 uv，跳过依赖安装)"
  fi
else
  echo "    (没有 requirements.txt，跳过)"
fi

echo "==> 运行基础验证"
# 退出码约定：0=通过，5=pytest 没收集到测试（空项目，不算失败），
# 输出里出现 "No module named pytest"=真没装，跳过；其余一律当失败并打印原始输出。
set +e
VERIFY_OUT="$("$PY" -m pytest -q 2>&1)"; VERIFY_CODE=$?
set -e
if [ "$VERIFY_CODE" -eq 0 ]; then
  echo "$VERIFY_OUT" | tail -3
elif [ "$VERIFY_CODE" -eq 5 ]; then
  echo "    (没有测试，跳过)"
elif echo "$VERIFY_OUT" | grep -q "No module named pytest"; then
  echo "    (没装 pytest，退回语法检查)"
else
  echo "$VERIFY_OUT" | tail -20
  echo "!! 基础验证失败（退出码 $VERIFY_CODE），先修环境再干活"
  exit "$VERIFY_CODE"
fi
if [ -d app ]; then
  "$PY" -m compileall -q app
fi

echo "==> 启动命令: $PY -m uvicorn $APP_MODULE --reload"
if [ "${RUN_START_COMMAND:-0}" = "1" ]; then
  exec "$PY" -m uvicorn "$APP_MODULE" --reload
fi
echo "设 RUN_START_COMMAND=1 可直接启动；改 APP_MODULE 换入口。"
