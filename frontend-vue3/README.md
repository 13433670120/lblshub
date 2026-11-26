# frontend-vue3 · 前端

个人工作日志与文档管理平台的 **Vue3 前端**，负责页面展示、用户交互、AI 流式对话、代码高亮、富文本日志编辑、文件上传、数据展示。

## 技术栈

Vue3 · TypeScript · Vite · Element Plus · Pinia · Vue Router · Axios · marked + highlight.js + DOMPurify

## 环境要求

- Node.js 18+（建议 18 LTS 或更高）

## 快速启动

```bash
cd frontend-vue3

# 1. 安装依赖
npm install

# 2. 启动开发服务器（默认 http://localhost:5173）
npm run dev
```

先启动后端（`backend-java`，端口 8080），再访问 http://localhost:5173 ，注册账号后登录。

## 常用命令

| 命令 | 说明 |
|------|------|
| `npm install` | 安装依赖 |
| `npm run dev` | 启动开发服务器（http://localhost:5173） |
| `npm run build` | 类型检查（`vue-tsc`）+ 生产构建到 `dist/` |
| `npm run preview` | 本地预览生产构建产物 |

## 目录结构

```
frontend-vue3/
├── src/
│   ├── api/          # Axios 接口封装
│   ├── router/       # 路由（含登录鉴权守卫）
│   ├── stores/       # Pinia 状态管理
│   ├── views/        # 页面（log / tag / knowledge / ai）
│   ├── components/   # 通用组件
│   ├── layouts/      # 布局
│   ├── types/        # TS 类型定义
│   └── utils/        # 工具函数
├── vite.config.ts    # Vite 配置（含 /api 代理到后端 8080）
└── package.json
```

## 说明

- 开发环境通过 Vite proxy 把 `/api` 转发到后端 `http://localhost:8080`，无跨域问题；SSE 流式请求同样走该代理。
- 登录态 token 存 `localStorage`，刷新不丢；未登录访问受保护路由自动跳登录，后端 401 自动登出跳转。
- AI 流式对话用 `fetch` 流式读取 + 手动解析 SSE 行（`EventSource` 仅支持 GET，POST 接口不可用）；AI 回复经 `marked` 渲染 + `DOMPurify` 消毒 + `highlight.js` 高亮。
