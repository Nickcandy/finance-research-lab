# 部署指南：从本地运行到放上服务器

这份文档按“先本地、后服务器”的顺序写，每一步都说明**为什么要这么做**。
不熟悉服务器也没关系，照着命令敲即可；遇到看不懂的词，先看最后的「名词解释」。

---

## 0. 先理解：这个项目由哪几部分组成

```text
浏览器  ──►  Python 服务（finance-lab serve）
               ├─ 提供网页（web/dist 里打包好的前端）
               ├─ 提供 /api 接口（读日报、生成日报、管理观察池）
               └─ 后台任务：抓新闻 → 调用 LLM → 写 reports/*.json
```

- **开发时**：前端用 Vite（`pnpm dev`，5173 端口）跑，Python 跑在 8000 端口，Vite 把 `/api` 转发给 Python。
- **部署时**：不需要 Vite。先把前端「打包」成静态文件（`web/dist`），再让 Python 服务一起提供，
  **只跑一个进程、只开一个端口**，最省事。

---

## 1. 本地运行（推荐先跑通这一步）

### 1.1 安装

需要 Python 3.11 及以上（项目用 3.12，见 `.python-version`）：

```bash
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -e '.[akshare,baostock,dev]'

cd web
corepack pnpm install     # 如果 corepack 报签名错误，改用：npx pnpm@10.24.0 install
corepack pnpm build       # 生成 web/dist
cd ..
```

### 1.2 配置 LLM

复制 `.env.example` 为 `.env`，填入 key（`.env` 已在 .gitignore，不会被提交）：

```env
LLM_API_KEY=你的key
LLM_MODEL=deepseek-v4-flash
LLM_BASE_URL=https://api.deepseek.com
LLM_RESPONSE_FORMAT=json_object
```

不配置 key 也能跑，只是会走规则 fallback，分析质量会差很多。

### 1.3 一条命令启动

```bash
finance-lab serve --static-dir web/dist
```

打开 <http://127.0.0.1:8000>，点「生成日报」即可。

可选参数：

| 参数 | 作用 |
| --- | --- |
| `--schedule 08:30,20:00` | 每天北京时间 8:30 和 20:00 自动生成日报（服务要一直开着） |
| `--schedule-weekdays-only` | 定时任务只在周一到周五执行 |
| `--host 0.0.0.0` | 允许别的机器访问（**部署到服务器时才需要**，务必同时设置密码） |

### 1.4 你的数据放在哪

| 路径 | 内容 | 能删吗 |
| --- | --- | --- |
| `data/watchlist.csv` | 你的观察池（第一次使用时从 `watchlist.example.csv` 复制） | 删了会恢复成示例 |
| `data/a_share_universe.csv` | A 股公司库 | 不要删 |
| `data/*_cache/`、`data/event_cache/` | 行情/公告/新闻缓存 | 可以删，会重新抓 |
| `data/agent_runs.sqlite3` | LLM 调用和花费账本 | 删了花费统计清零 |
| `reports/daily-radar.json` | 最新日报 | 删了首页变空 |
| `reports/history/` | 每次成功日报的归档（「运行记录」页） | 删了历史就没了 |

备份时把 `data/` 和 `reports/` 整个拷走即可。

---

## 2. 放上服务器前必须想清楚的两件事

### 2.1 为什么一定要设密码

「生成日报」会调用 LLM，**每次都花钱**；观察池也能被修改。
如果服务暴露在公网又没有密码，任何扫到这个端口的人都能替你花钱。

做法：启动前设置环境变量 `FRL_ACCESS_PASSWORD`。设置后：

- 打开网页会先出现登录框；
- 所有 `/api/*` 接口（除健康检查）都需要登录；
- 登录状态保存在浏览器 Cookie 里 30 天；改密码会让所有人退出。

### 2.2 三种对外访问方式（任选其一）

| 方式 | 安全性 | 难度 | 适合 |
| --- | --- | --- | --- |
| **A. SSH 隧道** | 最高（端口不对外） | 最低 | 只有自己用 |
| **B. 域名 + HTTPS（Caddy 反代）** | 高 | 中 | 手机上也想看、想给别人展示 |
| **C. IP + 端口直连** | 低（HTTP 明文，密码可被截获） | 低 | 不推荐 |

---

## 3. 服务器部署步骤（Ubuntu，非 root 用户）

以下假设你能 `ssh test-server` 登录，且服务器上的 `python3` 是 3.11 及以上（`python3 --version` 确认；版本不够就先装 uv，再用 `uv venv --python 3.12 .venv` 建环境）。

### 3.1 上传代码并安装

```bash
# 在服务器上
git clone https://github.com/Nickcandy/finance-research-lab.git ~/finance-research-lab
cd ~/finance-research-lab
python3 -m venv .venv
.venv/bin/pip install -U pip
.venv/bin/pip install -e '.[akshare,baostock]'
```

前端在你自己电脑上打包后传上去（服务器不需要装 Node）：

```bash
# 在你自己电脑上，项目根目录
cd web && corepack pnpm build && cd ..
rsync -av web/dist/ test-server:~/finance-research-lab/web/dist/
scp .env test-server:~/finance-research-lab/.env
```

公司库 `data/a_share_universe.csv` 已在仓库里；你的观察池如果想带过去：

```bash
scp data/watchlist.csv test-server:~/finance-research-lab/data/watchlist.csv
```

### 3.2 让服务开机自启、崩溃自动重启（systemd 用户服务）

在服务器上创建 `~/.config/systemd/user/finance-lab.service`：

```ini
[Unit]
Description=Finance Research Lab
After=network-online.target

[Service]
WorkingDirectory=%h/finance-research-lab
Environment=FRL_ACCESS_PASSWORD=换成一个长密码
ExecStart=%h/finance-research-lab/.venv/bin/finance-lab serve \
  --host 127.0.0.1 --port 18120 \
  --static-dir web/dist \
  --schedule 08:30,20:00
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
```

然后：

```bash
systemctl --user daemon-reload
systemctl --user enable --now finance-lab
systemctl --user status finance-lab        # 看是否 running
journalctl --user -u finance-lab -f         # 看实时日志
```

> **注意**：普通用户的服务默认在你退出 SSH 后会被停掉。需要**管理员**执行一次
> `sudo loginctl enable-linger 你的用户名`，服务才会一直运行。
> 你的账号 sudo 需要密码，这一步只能你自己执行。

端口 `18120` 只是示例：先用 `ss -ltn | grep 18120` 确认没被占用。

### 3.3 访问方式 A：SSH 隧道（最简单）

在你自己电脑上：

```bash
ssh -N -L 8000:127.0.0.1:18120 test-server
```

保持这个窗口开着，浏览器打开 <http://127.0.0.1:8000>。
服务只监听服务器的 127.0.0.1，外网完全访问不到。

### 3.4 访问方式 B：域名 + HTTPS

前提：有一个域名（例如 `radar.example.com`），DNS A 记录已指向服务器 IP。

服务器上已有 Caddy（配置在 `/etc/caddy/Caddyfile`，需要 sudo）。在文件末尾加：

```caddyfile
radar.example.com {
    reverse_proxy 127.0.0.1:18120 {
        header_up X-Forwarded-Proto {scheme}
    }
}
```

然后 `sudo systemctl reload caddy`。Caddy 会自动申请 HTTPS 证书。
`X-Forwarded-Proto` 让服务知道是 HTTPS，从而给登录 Cookie 加上 `Secure`。

> 这台服务器的 Caddy 是共用的，改之前先 `sudo cp /etc/caddy/Caddyfile /etc/caddy/Caddyfile.bak`，
> 改完先 `caddy validate --config /etc/caddy/Caddyfile` 再 reload，避免影响其他服务。

---

## 4. 日常维护

| 想做的事 | 命令 |
| --- | --- |
| 更新代码 | `cd ~/finance-research-lab && git pull && .venv/bin/pip install -e '.[akshare,baostock]' && systemctl --user restart finance-lab` |
| 更新前端 | 本地 `pnpm build` 后 `rsync` 到 `web/dist/`，不用重启 |
| 看日志 | `journalctl --user -u finance-lab -n 200` |
| 看花了多少钱 | 网页「运行记录」页 |
| 健康检查 | `curl http://127.0.0.1:18120/api/health` |
| 备份 | `tar czf frl-backup.tgz data reports` |

缓存目录会随时间增长；占用太大时可以删除 `data/event_cache`、`data/akshare_cache`、`data/baostock_cache`
里较早的文件，不影响已生成的日报。

---

## 名词解释

- **进程/服务**：一直在后台运行的程序。`finance-lab serve` 就是一个服务。
- **端口**：一台机器上区分不同服务的编号。8000、18120 都是端口号。
- **127.0.0.1 / localhost**：“本机自己”。服务只监听它时，别的机器连不上。
- **0.0.0.0**：监听所有网卡，别的机器也能连。
- **反向代理（Caddy）**：站在门口的服务，接住 `https://域名` 的请求再转给你的服务，顺便处理 HTTPS 证书。
- **systemd**：Linux 管理服务的工具，负责开机自启、崩溃重启、收集日志。
- **SSH 隧道**：通过已有的 SSH 连接，把服务器上的端口“搬”到你本机来访问。
