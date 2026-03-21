# MiragePot

MiragePot 是一个基于 SSH 的蜜罐服务，通过兼容 OpenAI Chat Completions 接口的 LLM 模拟终端输出。

## 安装

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
python -m pip install -e .
```

安装后可使用命令 `miragepot`。

## 配置

默认配置模板： [etc/miragepot.cfg.dist](etc/miragepot.cfg.dist)

建议复制为本地配置：

```bash
cp etc/miragepot.cfg.dist etc/miragepot.cfg
```

加载顺序：

1. `etc/miragepot.cfg.dist`
2. `etc/miragepot.cfg`（存在时覆盖）

常改配置段：

- `[ssh]`：监听地址与端口
- `[llm]`：模型与 API 参数
- `[honeypot]`：banner、超时、pidfile
- `[output_jsonlog]`：日志路径与脱敏开关

## 常用命令

```bash
miragepot --help
miragepot -h
miragepot start
miragepot restart
miragepot status
miragepot stop
miragepot run
```

默认端口是 2222，连接示例：

```bash
ssh -p 2222 root@127.0.0.1
```
