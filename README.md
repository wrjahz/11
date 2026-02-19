# 广告观看反作弊压测脚本（仅用于你自己的项目）

这个仓库现在提供的是**反作弊测试脚本**，用于你在自有系统里验证风控与拦截策略是否生效。

> 仅限你拥有/授权的测试环境（如 `localhost`、内网测试服、预发布环境）。
> 不要用于第三方平台的真实广告任务。

## 功能

- 模拟“开始观看 -> 心跳上报 -> 完成观看”流程。
- 支持三种行为模式：
  - `human`: 更接近真人（心跳间隔抖动、总时长随机）；
  - `bot`: 固定节奏，便于验证规则命中；
  - `mixed`: 混合模式（可配置 bot 占比）。
- 支持并发 worker，便于做简单压测。
- 生成本地 JSON 报告，统计成功率与各类失败。

## 快速开始

```bash
python ad_watch_simulator.py \
  --base-url http://127.0.0.1:8080 \
  --sessions 30 \
  --workers 5 \
  --mode mixed \
  --report report.json
```

## 你的服务需要提供的接口（可通过参数改路径）

- `POST /api/ad/start`
- `POST /api/ad/ping`
- `POST /api/ad/finish`

默认请求体是 JSON，并包含这些字段：

- `session_id`
- `user_id`
- `device_id`
- `ad_id`
- `event_ts`
- `mode`
- （`ping` 额外含 `elapsed_sec`）

你可以先按这个协议接入，或者在脚本里按你的后端字段改造。

## 示例：用 bot 模式专门打异常样本

```bash
python ad_watch_simulator.py \
  --base-url http://127.0.0.1:8080 \
  --sessions 100 \
  --workers 10 \
  --mode bot \
  --min-watch 20 \
  --max-watch 20 \
  --bot-ratio 1.0
```
