# Travel Copilot 前端设计系统

> 当前范围：设计基线，不包含移动导航和 Agent Activity 组件。
> Token 唯一实现来源：`frontend/src/index.css`。

## 1. 设计方向

Travel Copilot 是任务型 Agent 产品。视觉系统应保持安静、可信、易扫描，让用户把注意力放在旅行规划内容、Agent 进度和可恢复操作上。

当前采用低饱和石墨灰主题：

- 页面与导航使用中性灰阶。
- 主操作使用深石墨色，不使用绿色作为品牌色。
- 错误、警告和成功保留独立语义色，但状态不能只依赖颜色表达。
- 组件只消费语义 Token，不在组件 CSS 中直接写品牌色值。

## 2. 颜色 Token

| Token | 值 | 用途 |
|---|---|---|
| `--color-text-primary` | `#1F2328` | 正文、标题 |
| `--color-text-secondary` | `#525B64` | 次级文字 |
| `--color-text-tertiary` | `#626970` | 提示、占位、元信息 |
| `--color-text-inverse` | `#FFFFFF` | 深色表面上的文字 |
| `--color-canvas` | `#F5F6F7` | 应用画布 |
| `--color-surface` | `#FFFFFF` | 主要内容表面 |
| `--color-surface-muted` | `#EEF0F2` | Sidebar、次级表面 |
| `--color-surface-selected` | `#E2E6EA` | 选中状态 |
| `--color-border` | `#D9DEE3` | 常规边框 |
| `--color-border-strong` | `#B6BEC6` | 强边框、hover |
| `--color-brand` | `#3B4552` | 主操作 |
| `--color-brand-hover` | `#252F3A` | 主操作 hover |
| `--color-brand-soft` | `#E6E9EC` | 选中或低强调背景 |
| `--color-structure` | `#29323C` | 用户消息、品牌结构块 |
| `--color-focus` | `#3B4552` | 键盘焦点 |
| `--color-danger` | `#A13A32` | 错误文字 |
| `--color-warning` | `#8A5A12` | 警告 |
| `--color-success` | `#496274` | 成功/完成状态 |

规则：

1. 组件不得直接写主题色。
2. 调整全站主题时只修改 `index.css` 的语义 Token。
3. 红色只表示错误或破坏性操作，不用于装饰。
4. 焦点、选中和错误状态必须同时具备颜色之外的视觉线索。

## 3. 排版

- 字体：Inter Variable。
- 字号层级：12 / 14 / 16 / 20 / 24 / 32。
- `ui` 与 `label` 统一为 14px，避免 14/15/16 三个近似层级并存。
- 正文保持 16px，长文本目标行宽约 65–75 个字符。
- 标题使用 600，正文使用 400，操作按钮使用 500–600。

## 4. 间距与形状

间距使用 4px 基准：

`2 / 4 / 8 / 12 / 16 / 20 / 24 / 28 / 32 / 40 / 48 / 64`

圆角只保留四档：

- `--radius-control: 8px`
- `--radius-surface: 12px`
- `--radius-overlay: 16px`
- `--radius-pill: 999px`

层级优先使用边框表达。阴影只用于消息表面、浮层和模态框，并统一来自 `--shadow-*` Token。

## 5. 可访问性基线

- 正文和交互文字对比度至少 4.5:1。
- 键盘焦点使用 `--color-focus`，不得移除可见焦点。
- 交互控件触控目标至少 44×44px。
- 动效尊重 `prefers-reduced-motion`。
- 状态不能只依赖颜色，必须配合文字、图标或结构变化。

当前关键对比度：

| 组合 | 对比度 |
|---|---:|
| 主文字 / Canvas | 14.60:1 |
| 次级文字 / Canvas | 6.39:1 |
| 提示文字 / Muted Surface | 4.87:1 |
| 白色 / 主操作 | 9.73:1 |
| 错误文字 / 表面 | 6.63:1 |

## 6. 组件边界

现有组件继续保持 CSS Modules 和当前目录结构。设计系统阶段只替换 Token，不改变：

- ChatRun 与 Conversation 状态机。
- 请求、缓存和认证逻辑。
- 消息协议与 SSE 事件。
- 路由和资源所有权。

后续组件设计应复用本文件定义的语义 Token；新增 Token 前先证明现有语义无法表达该状态。
