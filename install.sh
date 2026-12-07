#!/usr/bin/env bash
# 油册（Youce）全能润滑油 AI Skill 一键安装脚本（v6.0 · 23 MCP 工具 + 5 专家模板 + 5 只读资源）
# 用法：curl -fsSL https://kyouce.com/skills/install.sh | bash
# 可选指定目录：YOUCE_SKILL_DIR="$HOME/.codex/skills" curl -fsSL https://kyouce.com/skills/install.sh | bash
set -euo pipefail

BASE_URL="${YOUCE_SITE_BASE:-https://kyouce.com}"
ZIP_URL="${BASE_URL%/}/skills/downloads/youce-oil-lookup-skill.zip"
SKILL_NAME="youce-oil-lookup"

pick_target_dir() {
  if [ -n "${YOUCE_SKILL_DIR:-}" ]; then
    echo "$YOUCE_SKILL_DIR"
    return
  fi
  for cand in "$HOME/.claude/skills" "$HOME/.codex/skills" "$HOME/.cursor/skills" "$HOME/.agents/skills"; do
    if [ -d "$cand" ]; then
      echo "$cand"
      return
    fi
  done
  echo "$HOME/.claude/skills"
}

TARGET_ROOT="$(pick_target_dir)"
mkdir -p "$TARGET_ROOT"
TMP_DIR="$(mktemp -d 2>/dev/null || mktemp -d -t youce_skill)"
trap 'rm -rf "$TMP_DIR"' EXIT

echo "正在下载油册全能 AI Skill（${SKILL_NAME}）..."
if command -v curl >/dev/null 2>&1; then
  curl -fsSL "$ZIP_URL" -o "$TMP_DIR/skill.zip"
elif command -v wget >/dev/null 2>&1; then
  wget -qO "$TMP_DIR/skill.zip" "$ZIP_URL"
else
  echo "错误：未检测到 curl 或 wget，请直接浏览器下载：$ZIP_URL" >&2
  exit 1
fi

echo "正在解压安装到：${TARGET_ROOT}/${SKILL_NAME}"
rm -rf "${TARGET_ROOT:?}/${SKILL_NAME}"
if command -v unzip >/dev/null 2>&1; then
  unzip -qo "$TMP_DIR/skill.zip" -d "$TARGET_ROOT"
elif command -v python3 >/dev/null 2>&1; then
  python3 -c "import zipfile,sys; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" "$TMP_DIR/skill.zip" "$TARGET_ROOT"
else
  echo "错误：需要 unzip 或 python3 以解压安装包。" >&2
  exit 1
fi

echo ""
echo "安装完成：${TARGET_ROOT}/${SKILL_NAME}"
echo "快速验证："
echo "  python3 \"${TARGET_ROOT}/${SKILL_NAME}/scripts/youce_cli.py\" stats"
echo "  python3 \"${TARGET_ROOT}/${SKILL_NAME}/scripts/youce_cli.py\" search --q \"46号液压油\""
echo ""
echo "如使用 MCP 客户端（免装 Python 也可直接连接远程端点）：${BASE_URL%/}/mcp"
