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

MCP Server 的 Node.js 依赖由
`backend/mcp-runtime/npm/package.json` 和 `package-lock.json` 唯一管理。
`builtin.yaml` 只引用安装后的稳定入口，不声明包版本。

本地安装与容器构建使用同一条 `npm ci` 配置：

```bash
fnm exec --using=v24.22.0 npm \
  --prefix backend/mcp-runtime/npm ci \
  --omit=dev \
  --ignore-scripts
```

仓库根目录执行上述命令，再从 `backend` 启动后端。Dockerfile 在构建阶段执行
相同的 `npm ci`，只把锁定后的 `node_modules` 和 Node.js 运行时复制进最终镜像；
容器启动时不会访问 npm registry。

高德包 `0.0.8` 仍声明旧版 `@modelcontextprotocol/sdk@1.0.1`，npm 审计会报告
已知 SDK/Zod 风险。`package.json` 的 `overrides` 将其锁定到 SDK `1.32.0`
和 Zod `4.6.6`；当前锁文件下 `npm audit --omit=dev --audit-level=high`
为 0 vulnerabilities。真实 `tools/list` 已验证 11 个工具可用；升级高德包时
应重新评估这些覆盖并在不再需要时删除。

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
Command: node
Arguments: backend/mcp-runtime/npm/node_modules/@amap/amap-maps-mcp-server/build/index.js
Environment:
  AMAP_MAPS_API_KEY=your-amap-web-service-key
```

Inspector 从仓库根目录启动，因此这里的入口与后端使用同一份已安装依赖。连接后先执行 `tools/list`，再选择工具做单次调用。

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
