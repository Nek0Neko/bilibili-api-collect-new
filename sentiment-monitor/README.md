# B站舆情监控系统

基于 [bilibili-API-collect](https://github.com/SocialSisterYi/bilibili-API-collect) 文档中的API，实现对指定B站用户的动态/视频评论进行舆情分析和监控。

## 功能

- **内容监控**：定时轮询指定UP主的动态和视频
- **评论抓取**：全量分页抓取评论（含子评论）
- **情感分析**：SnowNLP快速初筛 + 大模型（Claude）二次确认负面评论
- **可视化仪表盘**：ECharts展示情感趋势、评论分布、负面评论列表
- **舆情预警**：检测情感波动，通过Webhook推送通知（企业微信/钉钉/飞书/Telegram）

## 快速开始

### 1. 安装依赖

```bash
cd sentiment-monitor
pip install -r requirements.txt
```

### 2. 配置

```bash
cp config.example.yaml config.yaml
```

编辑 `config.yaml`，填写：

- `bilibili.sessdata`：从浏览器登录B站后，在Cookie中获取 `SESSDATA` 值
- `watch_users`：要监控的UP主 mid 列表
- `notify.webhook.url`：通知推送的Webhook地址
- `sentiment.llm`（可选）：大模型API配置，用于二次确认负面评论

### 3. 运行

```bash
python main.py
```

访问 `http://localhost:8080` 查看仪表盘。

## 配置说明

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `bilibili.sessdata` | B站登录Cookie | 必填 |
| `watch_users[].mid` | UP主UID | 必填 |
| `scheduler.interval_minutes` | 轮询间隔（分钟） | 10 |
| `scheduler.max_comments_per_item` | 单内容最大评论数 | 1000 |
| `sentiment.fluctuation_threshold` | 情感分下降预警阈值 | 0.15 |
| `sentiment.negative_ratio_threshold` | 负面比例上升预警阈值 | 0.20 |
| `sentiment.llm.enabled` | 是否启用大模型二次确认 | false |
| `sentiment.llm.api_key` | Anthropic API Key | - |
| `sentiment.llm.model` | 使用的模型 | claude-haiku-4-5-20251001 |
| `notify.webhook.url` | Webhook推送地址 | - |
| `notify.webhook.platform` | 平台类型 | wechat |

## 获取 SESSDATA

1. 在浏览器中登录 [bilibili.com](https://www.bilibili.com)
2. 按 F12 打开开发者工具
3. 切换到「Application」→「Cookies」→ `https://www.bilibili.com`
4. 找到 `SESSDATA` 字段，复制其值

## 预警机制

当满足以下任一条件时触发预警：

- 平均情感分下降超过阈值（默认0.15）
- 负面评论比例上升超过阈值（默认20%）

## 技术栈

- **API请求**：requests + WBI签名
- **情感分析**：SnowNLP + Anthropic Claude API
- **Web框架**：FastAPI + Jinja2
- **可视化**：ECharts
- **数据库**：SQLite
- **调度**：APScheduler

## 项目结构

```
sentiment-monitor/
├── main.py              # 入口
├── config.yaml          # 配置（需自建）
├── bilibili/            # B站API封装
│   ├── wbi.py           # WBI签名
│   ├── client.py        # HTTP客户端
│   ├── dynamics.py      # 动态API
│   ├── videos.py        # 视频API
│   └── comments.py      # 评论API
├── analysis/
│   └── sentiment.py     # 情感分析
├── storage/
│   └── database.py      # 数据库
├── notify/
│   └── notifier.py      # 通知
├── scheduler/
│   └── jobs.py          # 调度任务
└── web/
    ├── app.py           # Web应用
    └── templates/       # 页面模板
```
