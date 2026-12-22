# 图译 v0.4.0 内网与隔离网部署

一台装有 Python 3.10+ 和图译的主机即可为浏览器和 PLM / ERP / OA 提供服务。HTTP 层只用标准库，CAD、表格和 PDF 仍需 wheel 声明的依赖。DXF 可直接使用。DWG 需另装 ODA File Converter，设置 `CAD_ODA_EXEC` 指向可执行文件。

## 先在本机验收

```sh
tuyi doctor --json
tuyi serve --offline --provider off --max-upload-mb 100
curl -fsS http://127.0.0.1:8765/api/v1/health
```

另开终端执行 curl。浏览器打开 **http://127.0.0.1:8765/**。拖入 DXF，选方向和词库，先导出 Excel，补齐译文后按审校表回填。直接翻译只会写入已命中的译文，未命中时可用审校表。

- `TUYI_OFFLINE=1` 或 `--offline` 禁止公有云翻译，拒绝 DeepL、Azure 和公网模型地址。默认服务使用 `off`。允许本地和内网模型。图译无遥测，网页无 CDN，脚本、样式均内嵌。离线安装后无需访问包索引。
- 隔离网应在防火墙限制出站连接，只放行可信的模型地址。使用内网 DNS 或固定私有 IP，确认内部模型本身不会转发外网。离线开关只约束图译，外部 AI 助手另行管理。
- 内网监听用 `--host 0.0.0.0 --port 8765`。先设置随机的 `TUYI_API_TOKEN`，也可用 `--api-token`。首页和 health 公开，包括 ODA 路径与词库名称。其余接口要求 Bearer 或 X-API-Key。未设置令牌时不鉴权。仅供受信内网使用，跨主机请在前面配置 HTTPS 反向代理和访问限制。
- 每次请求独立临时目录，响应后清理。已有语言资产和翻译记忆可能保存在服务账户的本机数据库。每进程串行调用 ODA。单次请求体默认上限 100 MiB，ZIP 展开总量也受限。最多 256 张图，压平路径后文件名须唯一。

## Docker 部署与离线搬运

在联网构建机的仓库根目录运行。将随机令牌写入本地 `.env` 中的 `TUYI_API_TOKEN`，不要提交。镜像不含 ODA。

```sh
mkdir company-glossaries
docker compose up --build -d
docker save -o tuyi-0.4.0.tar tuyi:0.4.0
```

向同架构隔离主机传输 tar、`docker-compose.yml` 和词库目录。在目标机单独配置 `.env`，然后执行以下命令。

```sh
docker load -i tuyi-0.4.0.tar
docker compose up -d --no-build --pull never
curl -fsS http://127.0.0.1:8765/api/v1/health
```

处理 DWG 时，在私有运行环境预装对应的 Qt 运行库、xvfb、xauth。将独立安装的 Linux ODA 目录只读挂载至 `/opt/oda`，把 `CAD_ODA_EXEC` 设置为容器内实际路径。检查 `oda_available` 并用样图验证转换。

## Python 离线安装包

联网机器和目标机器须匹配操作系统、CPU 架构、Python 小版本和运行库。Windows 和 Linux 分别构建。使用空输出目录。

```sh
python scripts/pack_offline.py --dry-run
python scripts/pack_offline.py -o dist/kit
```

复制整个 `dist/kit`。目标机预装 Python 和 pip，激活虚拟环境，在包目录运行 Windows 的 `.\install_offline.ps1` 或 Linux 的 `sh install_offline.sh`。等效手动命令如下。

```sh
pip install --no-index --find-links ./wheels tuyi
tuyi doctor --json
tuyi serve --offline
```

## 内部模型和共享词库

以下为环境变量示例。Compose 可写入 `.env`，本机服务在启动前用 shell 设置。模型名和地址改成实际部署值。容器内的 127.0.0.1 仅指容器自身。

| 模型 | 配置 |
| --- | --- |
| Ollama | `TUYI_PROVIDER=ollama`、`TUYI_OLLAMA_HOST=http://10.0.0.8:11434`、`TUYI_OLLAMA_MODEL=qwen2.5` |
| vLLM / SGLang / LocalAI / Ollama 兼容接口 | `TUYI_PROVIDER=openai`、`TUYI_OPENAI_BASE=http://10.0.0.8:8000/v1`、`TUYI_OPENAI_MODEL=qwen` |

免鉴权内网模型无需云端密钥。服务账户不要继承公网 API Key。若内网网关要求鉴权，用 `TUYI_OPENAI_KEY` 设置内部密钥。

用 `TUYI_GLOSSARY_DIR` 或 `--glossary-dir` 指定共享目录。Compose 将 `./company-glossaries` 只读挂载到 `/data/glossaries`。例如新建 UTF-8 的 `plant.json`，内容为 `{"试验工位":"Test station"}`。中译英选 `all` 会按文件名合并 JSON / YAML，最后合并 switch。也可直接选择 `plant.json`。详见[词库规则](LANGUAGE_ASSETS.md)。

## MCP 接口

将受信任的 AI 客户端指向 `http://127.0.0.1:8765/mcp`。使用 [Streamable HTTP](https://modelcontextprotocol.io/specification/2025-03-26/basic/transports) 的 JSON 响应模式。向 `POST /mcp` 发送 JSON-RPC，通知返回空的 202，GET 不提供事件流。支持 2025-03-26 和 2024-11-05。服务拒绝带 Origin 的浏览器请求。远程访问必须配置令牌，使用 `Authorization: Bearer …` 或 `X-API-Key`。离线限制、共享词库和 PDF、ODA 串行处理与 REST 共用。

MCP 直接读写服务账户可访问的路径。仅授权可信客户端，使用独立低权限账户或容器，限制挂载目录。上传文件仍用 REST。通过 `tuyi://skill` 读取操作说明，通过 `tuyi://glossaries` 查看词库。

## PLM / ERP / OA 接口

以下为 Bash 示例。服务和客户端均已设置同一令牌。上传使用 multipart，可重复 `file` 或提交 ZIP。返回错误时检查 HTTP 状态与 JSON 中的 `error`。

```sh
api=http://127.0.0.1:8765/api/v1
auth="Authorization: Bearer $TUYI_API_TOKEN"
curl -fsS -H "$auth" "$api/glossaries"
curl -fsS -H "$auth" -F file=@plan.dxf -F bundle=1 -F glossary=all "$api/extract" -o terms.json
# 编辑 terms.json 的 target 后回填
curl -fsS -H "$auth" -F file=@plan.dxf -F map=@terms.json -F font=auto "$api/apply" -o reviewed.dxf
curl -fsS -H "$auth" -F file=@plan.dxf -F mode=zh_to_en -F provider=off -F with_pdf=1 -F appearance=黑白 "$api/translate" -o result.zip
curl -fsS -H "$auth" -F file=@reviewed.dxf -F source_lang=zh-Hans "$api/verify"
curl -fsS -H "$auth" -F file=@reviewed.dxf -F paper=a3l -F style=纯译文 "$api/pdf" -o proof.pdf
```

提取可加 `format=xlsx` 或 `format=csv`，回填接受三种格式。单图翻译默认返回原格式，多图或附带 PDF 时返回 ZIP 和 `verify.json`。交付前检查残留原文、排版碰撞与实际 PDF。

## English quick start

Use `tuyi serve --offline` for local DXF testing. Set `TUYI_API_TOKEN` before binding to a LAN interface. Restrict egress, use TLS and install ODA separately for DWG. The portal needs no CDN. For disconnected hosts, transfer the saved Docker image and Compose file or build a wheelhouse on a matching system with `python scripts/pack_offline.py -o dist/kit`. Activate a virtual environment and run the included installer. The examples above cover all API routes and private model settings.
