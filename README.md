# config-kit

个人配置文件与日常脚本合集：把常用工具的配置集中管理，换机器时 clone 下来就能恢复。

## 目录结构

```
config-kit/
├── shadowrocket/                      # Shadowrocket 分流 + 去广告规则
│   ├── sr_top500_banlist_ad.conf      # 修补后的成品（直接订阅/导入这个）
│   ├── apply_patch.py                 # 从上游每日构建重新生成成品
│   └── README.md                      # 修补内容与验证结果
├── tmux/
│   └── tmux.conf                      # tmux 基础配置（可自行替换）
├── scripts/
│   └── bootstrap-dev-env.sh           # macOS / Linux 开发环境初始化脚本
└── .github/workflows/
    └── refresh-shadowrocket.yml       # 每周自动同步上游规则
```

## 快速开始

### Shadowrocket

在 Shadowrocket →「配置」→ 右上角 `+`，粘贴下面的 URL 下载即可（建议同时开启自动更新）：

```
https://raw.githubusercontent.com/leidwangx/config-kit/main/shadowrocket/sr_top500_banlist_ad.conf
```

规则说明、修补明细和残余局限见 [shadowrocket/README.md](shadowrocket/README.md)。

### tmux

```bash
ln -sfn "$(pwd)/tmux/tmux.conf" ~/.tmux.conf
tmux source-file ~/.tmux.conf
```

### 环境初始化脚本

```bash
bash scripts/bootstrap-dev-env.sh --dry-run   # 先看会装什么
bash scripts/bootstrap-dev-env.sh             # 实际执行（幂等，可重复运行）
```

- macOS：缺 Homebrew 会先装 Homebrew，再用 `brew install` 安装 `git curl wget jq ripgrep fzf tmux htop tree python@3.12 node`；
- Debian/Ubuntu：用 `apt-get` 安装同名包；Fedora/RHEL 系走 `dnf`；
- 最后会把仓库里的 `tmux/tmux.conf` 链接到 `~/.tmux.conf`（已存在且不是软链时会跳过，不覆盖你的配置）。

## 自动更新

`.github/workflows/refresh-shadowrocket.yml` 每周一 01:15 UTC 拉取上游最新构建并重新打补丁，有变化才提交；也可以手动在 Actions 页面点 `Run workflow`。

本地手动更新：

```bash
python3 shadowrocket/apply_patch.py            # 下载上游 + 生成
python3 shadowrocket/apply_patch.py --check    # 只检查是否落后于上游
```

## 说明

- 仓库内不保存任何账号、密码、节点或订阅凭据；
- Shadowrocket 规则文件来自开源项目 [Johnshall/Shadowrocket-ADBlock-Rules-Forever](https://github.com/Johnshall/Shadowrocket-ADBlock-Rules-Forever)（原作者 Moshel），遵循其原始许可，本仓库只做规则层面的修补；
- 规则仅用于个人设备的分流与广告过滤，请遵守所在地法律法规及服务条款。
