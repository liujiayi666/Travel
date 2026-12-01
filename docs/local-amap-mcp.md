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

## MCP Inspector Web UI

Inspector 需要 Node 24 和真实的高德 Key：

```bash
cd /Users/liujiayi/Documents/code/Learn--/Travel
fnm exec --using=v24.22.0 npx -y @modelcontextprotocol/inspector@v1-latest
```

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
