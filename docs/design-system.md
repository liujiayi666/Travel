# Travel Copilot 前端设计系统

> 当前范围：Token、Button/ButtonLink、Icon、Flyout、响应式 Sidebar。
> Token 唯一实现来源：`frontend/src/index.css`。

## 1. 设计方向

Travel Copilot 是任务型 Agent 产品。视觉系统应保持安静、可信、易扫描，让用户把注意力放在旅行规划内容、Agent 进度和可恢复操作上。

当前采用低饱和石墨灰主题：

- 页面与导航使用中性灰阶。
- 主操作使用深石墨色，不使用绿色作为品牌色。
- 错误、警告和成功保留独立语义色，但状态不能只依赖颜色表达。
- 组件只消费语义 Token，不在组件 CSS 中直接写品牌色值。

## 2. 组件复用规则

新增 UI 时按以下顺序处理：

1. 优先使用现有公共组件，例如 `Button`、`ButtonLink`、`Icon`、`Flyout` 和 `Modal`。
2. 现有组件缺少能力时，优先扩展该组件的 variant、size 或组合子组件。
3. 只有现有组件在语义或生命周期上无法合理承载时，才新增独立组件。
4. 不允许为单个页面复制一份按钮、图标、浮层或交互状态 CSS。
5. 导航必须保持语义：页面跳转使用 `ButtonLink`，动作使用 `Button`，不能嵌套 `<Link><Button>`。

## 3. 颜色与交互 Token

### 基础语义色

| Token | 值 | 用途 |
|---|---|---|
| `--color-text-primary` | `#1F2328` | 正文、标题 |
| `--color-text-secondary` | `#525B64` | 次级文字 |
| `--color-text-tertiary` | `#626970` | 提示、占位、元信息 |
| `--color-text-inverse` | `#FFFFFF` | 深色表面上的文字 |
| `--color-canvas` | `#F5F6F7` | 应用画布 |
| `--color-surface` | `#FFFFFF` | 主要内容表面 |
| `--color-surface-muted` | `#EEF0F2` | Sidebar、次级表面 |
| `--color-border` | `#D9DEE3` | 常规边框 |
| `--color-border-strong` | `#B6BEC6` | 强边框、hover |
| `--color-brand` | `#3B4552` | 主操作 |
| `--color-brand-hover` | `#252F3A` | 主操作 hover |
| `--color-brand-active` | `#1D2530` | 主操作 pressed |
| `--color-structure` | `#29323C` | 用户消息、品牌结构块 |
| `--color-focus` | `#3B4552` | 键盘焦点 |
| `--color-danger` | `#A13A32` | 错误文字 |
| `--color-danger-hover` | `#892F29` | 危险操作 hover |
| `--color-warning` | `#8A5A12` | 警告 |
| `--color-success` | `#496274` | 成功/完成状态 |

### 控件交互

控件默认背景必须使用 idle Token，不能在各组件里分别写 `transparent`：

| Token | 用途 |
|---|---|
| `--color-control-idle` | 未选中、未 hover |
| `--color-control-hover` | hover，正文色 6% |
| `--color-control-active` | pressed，正文色 10% |
| `--color-control-selected` | 持久选中 |
| `--color-control-selected-hover` | 选中后继续 hover |
| `--color-icon-default` | 默认图标 |
| `--color-icon-muted` | 次级图标 |
| `--color-icon-hover` | hover 图标 |
| `--color-icon-selected` | 选中图标 |

规则：

1. 组件不得直接写主题色。
2. 调整全站主题时只修改 `index.css` 的语义 Token。
3. 红色只表示错误或破坏性操作，不用于装饰。
4. 焦点、选中和错误状态必须同时具备颜色之外的视觉线索。

## 4. 排版

- 字体：Inter Variable。
- 字号层级：12 / 14 / 16 / 20 / 24 / 32。
- `ui` 与 `label` 统一为 14px，避免 14/15/16 三个近似层级并存。
- 正文保持 16px，长文本目标行宽约 65–75 个字符。
- 标题使用 600，正文使用 400，操作按钮使用 500–600。

## 5. 间距、尺寸与形状

间距使用 4px 基准：

`2 / 4 / 8 / 12 / 16 / 20 / 24 / 28 / 32 / 40 / 48 / 64`

图标尺寸：

| Token | 值 |
|---|---:|
| `--icon-size-sm` | 16px |
| `--icon-size-md` | 20px |
| `--icon-size-lg` | 24px |

图标控件尺寸：

| 控件 | 尺寸 | padding | Icon |
|---|---:|---:|---:|
| `icon-sm` | 32px | 8px | 16px |
| `icon-md` | 40px | 10px | 20px |
| `icon-lg` | 44px | 10px | 24px |

文字按钮尺寸：

| 控件 | 高度 | 字号 | Icon |
|---|---:|---:|---:|
| `sm` | 32px | 12px | 16px |
| `md` | 40px | 14px | 20px |
| `lg` | 44px | 14px | 20px |

圆角只保留四档：

- `--radius-control: 8px`
- `--radius-surface: 12px`
- `--radius-overlay: 16px`
- `--radius-composer: 28px`
- `--radius-pill: 999px`

层级优先使用边框表达。阴影只用于消息表面、浮层和模态框。

## 6. 响应式 Sidebar

Sidebar 使用三档布局：

### `>= 1200px` Desktop

- 默认显示 `240px` 完整 Sidebar。
- 点击折叠按钮后显示 `64px` 图标栏。
- 收起后品牌区域替换为 Sidebar 展开/收起图标。
- 图标栏保留导航入口、Recent Chats 入口和账号入口。
- 折叠偏好保存在 Zustand，不使用 Context。

### `768px–1199px` Compact

- 固定显示 `64px` 图标栏。
- 默认直接复用桌面主动折叠后的图标栏。
- 点击顶部 Sidebar 图标后，在原布局内展开完整 Sidebar。
- 再次点击后收起为 Rail。
- 导航、Recent Chats 和账号入口保持可用。

### `< 768px` Mobile

- 不显示持久 Sidebar 或图标栏。
- 顶部栏显示 Sidebar toggle。
- 打开后使用覆盖主内容的浮动 Dialog，左侧、顶部和底部贴齐手机视口。
- 点击遮罩、Escape 或导航链接关闭。
- 移动端 Sidebar 内不显示桌面折叠按钮。

Zustand 使用明确的 `layoutMode: mobile | compact | desktop`，不使用多个互相组合的布尔值推导布局。

## 7. 公共组件

### Button

位置：`frontend/src/components/common/Button`。

`Button` 渲染原生 `<button>`，用于动作。

- `variant`: `primary / secondary / ghost / danger`
- `size`: `sm / md / lg / icon-sm / icon-md / icon-lg`
- `iconSrc`: 图标 URL
- `iconPosition`: `start / end`
- 支持原生 `type`、`disabled`、`aria-*` 等属性

### ButtonLink

`ButtonLink` 与 `Button` 共享视觉规则，但底层渲染 React Router `<Link>`，用于导航。

```tsx
<ButtonLink
  to="/chat"
  variant="ghost"
  size="lg"
  iconSrc={composeIconUrl}
  state={isActive ? "selected" : "default"}
/>
```

禁止写：

```tsx
<Link><Button>New Chat</Button></Link>
```

### Icon

位置：`frontend/src/components/common/Icon`。

- 图标源文件统一放在 `frontend/assets/icons/`。
- Icon 是纯渲染组件，只接收 `src` URL，不维护业务图标名称映射。
- 业务组件负责导入自己的 asset URL。
- 组件通过 SVG + CSS mask 渲染。
- 图标继承当前文字颜色，不在 SVG 中绑定主题色。
- 通过 `sm / md / lg` 选择图标尺寸，不直接传任意像素值。

### Flyout

位置：`frontend/src/components/common/Flyout`。

Flyout 使用 `@floating-ui/react`：

- `useFloating`
- `offset`
- `flip`
- `shift`
- `size`
- `autoUpdate`
- `useClick`
- `useDismiss`
- `useRole`
- `useInteractions`
- `FloatingPortal`
- `FloatingOverlay`
- `FloatingFocusManager`

配置项：

- `placement`: `top / right / bottom / left`
- `size`: `sm / md / lg`
- `padding`: `none / sm / md / lg`
- `maxHeight`: 默认 560px，同时受可用视口高度约束
- `gap`
- `viewportPadding`

配套组件：

- `FlyoutHeader`
- `FlyoutList`
- `FlyoutItem`
- `FlyoutEmpty`

Flyout 滚动条使用透明 track、圆角 thumb，不能出现浏览器默认白色滚动槽。

滚动容器统一使用
`frontend/src/shared/styles/scrollbar.module.css`。Sidebar、Flyout、Modal、Composer textarea、Markdown 代码块/表格和 Chat Conversation 只负责自己的 overflow 与尺寸，不重复定义 scrollbar 外观。圆角容器必须由外层裁切、内层滚动，不能让原生滚动条破坏圆角。

## 8. 可访问性基线

- 正文和交互文字对比度至少 4.5:1。
- 键盘焦点使用 `--color-focus`，不得移除可见焦点。
- 图标按钮必须提供 `aria-label`。
- 导航链接使用 `aria-current="page"`。
- 交互控件触控目标至少 44×44px。
- 动效尊重 `prefers-reduced-motion`。
- 状态不能只依赖颜色。

当前关键对比度：

| 组合 | 对比度 |
|---|---:|
| 主文字 / Canvas | 14.60:1 |
| 次级文字 / Canvas | 6.39:1 |
| 提示文字 / Muted Surface | 4.87:1 |
| 白色 / 主操作 | 9.73:1 |
| 错误文字 / 表面 | 6.63:1 |

## 9. 组件边界

设计系统组件只负责呈现、交互语义和可访问性，不改变：

- ChatRun 与 Conversation 状态机。
- 请求、缓存和认证逻辑。
- 消息协议与 SSE 事件。
- 路由和资源所有权。

新增设计 Token 或组件能力前，应先检查现有语义能否通过扩展解决。
