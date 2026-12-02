# 本地高德 MCP

## 后端配置

在 `backend/.env` 设置高德 Web 服务 API Key：

```dotenv
AMAP_MAPS_API_KEY=your-amap-web-service-key
```

启用哪些工具由 `backend/config/mcp/builtin.yaml` 控制。只向高德 MCP 子进程注入 `AMAP_MAPS_API_KEY`，不会把整个后端环境变量传过去。

当前 allowlist：

```text
maps_geo
maps_regeocode
maps_text_search
maps_search_detail
maps_around_search
maps_direction_driving
maps_direction_walking
maps_direction_transit_integrated
maps_bicycling
maps_distance
maps_weather
```

高德工具默认串行，不信任 Server 自报的 read-only annotation。

后端容器镜像会安装 Node.js/npm，并预装固定版本的
`@amap/amap-maps-mcp-server@0.0.8`。镜像同时复制
`config/mcp/builtin.yaml`，因此 Compose 启动时不需要临时安装 MCP 包。

本地运行后端前也固定安装一次，避免每次启动 `npx` 都访问 npm：

```bash
fnm exec --using=v24.22.0 npm install --global \
  @amap/amap-maps-mcp-server@0.0.8
```

高德 MCP 当前不返回 `structuredContent`，而是把 JSON 字符串放在 text content。结果格式按具体 Tool 显式声明：

```yaml
text_json_tools:
  - maps_geo
  - maps_text_search
```

Adapter 只对 `text_json_tools` 中的工具解析 JSON 文本；其他工具仍要求 `structuredContent`。解析结果必须是 JSON object 并受最大字符数限制，没有全局开启宽松文本猜测。

## MCP Inspector Web UI

不要让 `npx` 每次现场安装 Inspector。固定安装一次：

```bash
fnm exec --using=v24.22.0 npm install \
  --prefix /private/tmp/mcp-inspector-runtime \
  @modelcontextprotocol/inspector@1.0.7
```

启动：

```bash
fnm exec --using=v24.22.0 \
  /private/tmp/mcp-inspector-runtime/node_modules/.bin/mcp-inspector
```

首次启动会输出 `MCP Inspector is up and running at ...`，通常等待几秒。监听地址：

```text
Web UI: http://localhost:6274
Proxy:  http://localhost:6277
```

如果自动打开浏览器失败，手动打开终端打印的带 `MCP_PROXY_AUTH_TOKEN` 的地址。

打开输出中的 Inspector 地址（默认 `http://localhost:6274`），配置：

```text
Transport: STDIO
Command: npx
Arguments: -y @amap/amap-maps-mcp-server@0.0.8
Environment:
  AMAP_MAPS_API_KEY=your-amap-web-service-key
```

连接后先执行 `tools/list`，再选择工具做单次调用。

## Inspector CLI

复制示例配置并替换密钥：

```bash
cp backend/config/mcp/inspector.example.json /private/tmp/amap-inspector.json
chmod 600 /private/tmp/amap-inspector.json
```

列出工具：

```bash
fnm exec --using=v24.22.0 npx -y \
  @modelcontextprotocol/inspector@v1-latest \
  --cli \
  --config /private/tmp/amap-inspector.json \
  --server amap \
  --method tools/list
```

不要提交包含真实 Key 的 Inspector JSON。后端应用本身不读取这个 JSON，只读取 `builtin.yaml` 和 `.env`。
