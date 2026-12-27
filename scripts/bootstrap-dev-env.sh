#!/usr/bin/env bash
# bootstrap-dev-env.sh - 开发环境初始化脚本（macOS / Debian / Ubuntu / Fedora）
# 幂等：已安装的包会跳过，可重复执行。
# 用法:
#   bash scripts/bootstrap-dev-env.sh --dry-run   # 只打印将要执行的操作
#   bash scripts/bootstrap-dev-env.sh             # 实际执行

set -euo pipefail

DRY_RUN=0
[[ "${1:-}" == "--dry-run" || "${1:-}" == "-n" ]] && DRY_RUN=1

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMUX_SRC="${REPO_DIR}/tmux/tmux.conf"

log()  { printf '\033[1;34m[env]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[warn]\033[0m %s\n' "$*"; }
run()  {
  if [[ $DRY_RUN -eq 1 ]]; then
    printf '  (dry-run) %s\n' "$*"
  else
    "$@"
  fi
}

has() { command -v "$1" >/dev/null 2>&1; }

# ---------- 1. 包管理器 ----------
install_brew() {
  if ! has brew; then
    log "未检测到 Homebrew，准备安装"
    run /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    # Apple Silicon / Intel 的 PATH 补齐
    for p in /opt/homebrew/bin/brew /usr/local/bin/brew; do
      [[ -x "$p" ]] && eval "$("$p" shellenv)"
    done
  fi
}

install_macos() {
  install_brew
  local pkgs=(git curl wget jq ripgrep fzf tmux htop tree python@3.12 node)
  local missing=()
  for p in "${pkgs[@]}"; do
    brew list --formula "$p" >/dev/null 2>&1 || missing+=("$p")
  done
  if [[ ${#missing[@]} -eq 0 ]]; then
    log "brew 包已齐全"
  else
    log "安装: ${missing[*]}"
    run brew install "${missing[@]}"
  fi
}

install_linux() {
  local pkgs=(git curl wget jq ripgrep fzf tmux htop tree python3 python3-pip nodejs npm)
  if has apt-get; then
    log "使用 apt-get 安装: ${pkgs[*]}"
    run sudo apt-get update -qq
    run sudo apt-get install -y -qq "${pkgs[@]}"
  elif has dnf; then
    log "使用 dnf 安装: ${pkgs[*]}"
    run sudo dnf install -y -q "${pkgs[@]}"
  elif has yum; then
    log "使用 yum 安装: ${pkgs[*]}"
    run sudo yum install -y -q "${pkgs[@]}"
  else
    warn "未识别的包管理器，请手动安装: ${pkgs[*]}"
    return 1
  fi
}

# ---------- 2. 主流程 ----------
case "$(uname -s)" in
  Darwin) install_macos ;;
  Linux)  install_linux ;;
  *)      warn "仅支持 macOS / Linux，当前: $(uname -s)"; exit 1 ;;
esac

# ---------- 3. 链接 tmux 配置 ----------
if [[ -f "$TMUX_SRC" ]]; then
  if [[ -L "$HOME/.tmux.conf" ]]; then
    run ln -sfn "$TMUX_SRC" "$HOME/.tmux.conf"
    [[ $DRY_RUN -eq 1 ]] && log "将更新 ~/.tmux.conf -> $TMUX_SRC" || log "已更新 ~/.tmux.conf -> $TMUX_SRC"
  elif [[ -f "$HOME/.tmux.conf" ]]; then
    warn "~/.tmux.conf 已存在且不是软链，保留原文件；如需使用本仓库配置请手动备份后执行:"
    warn "  ln -sfn \"$TMUX_SRC\" ~/.tmux.conf"
  else
    run ln -sfn "$TMUX_SRC" "$HOME/.tmux.conf"
    [[ $DRY_RUN -eq 1 ]] && log "将创建 ~/.tmux.conf -> $TMUX_SRC" || log "已创建 ~/.tmux.conf -> $TMUX_SRC"
  fi
fi

# ---------- 4. 汇报版本 ----------
log "安装结果："
for c in git curl jq rg fzf tmux python3 node; do
  if has "$c"; then
    v=""
    if [[ "$c" == "tmux" ]]; then v="$(tmux -V 2>/dev/null)"; else v="$("$c" --version 2>/dev/null | head -n1)"; fi
    printf '  %-8s %s\n' "$c" "${v:-installed}"
  else
    printf '  %-8s %s\n' "$c" "未安装"
  fi
done

log "完成。重载 tmux 配置: tmux source-file ~/.tmux.conf"
