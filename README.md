# 岐黄数智 · 数智空间

北京中医药大学学生数智技术组织的官方网站。

## 页面结构

| 文件 | 说明 |
| --- | --- |
| `index.html` | 主页：关于我们 → 门户 → 数智空间 → 活动 |
| `articles.html` | 「岐黄有智」科普文章页（第 2 层页面） |
| `assets/works/` | 「数智舞台」作品缩略图 |

## 数智空间的三个专栏

- **岐黄有智** — 科普文章发布栏（跳转 `articles.html`）
- **数智舞台** — 同学自制软件分享平台
- **求是论坛** — 成员交流、提问与解答

## 技术特性

- **纯静态**：HTML + CSS + 原生 JavaScript，无框架、无构建步骤、无外部依赖
- **滚动驱动的配色过渡**：页面在暖色（北中医宫墙红 `#992A18`）与冷色（北航科技蓝 `#01519A`）之间随滚动连续插值
- **门户交互**：金蓝双环追踪鼠标方向，点击慢速滑入数智空间
- **滚动减速**：经过过渡带时自动放慢，带渐进释放与异常自愈
- **无障碍**：响应式布局 + `prefers-reduced-motion` 降级

## 本地预览

直接用浏览器打开 `index.html` 即可；或起一个本地服务：

```bash
python3 -m http.server 8000
# 然后访问 http://localhost:8000
```

## 目录结构

```
├── index.html              主页（含数智空间四个专栏）
├── articles.html           岐黄有智 · 科普文章页
├── _headers                Cloudflare Pages 缓存与安全响应头
├── _redirects              重定向规则：旧的小国医页面 → 新站
├── build.py                静态页生成器【已停用，见下】
├── data/cases.json         数智小国医的医案数据（保留作数据资产）
└── assets/works/           数智舞台作品缩略图
```

## 数智小国医已独立成站

本站**不再承载**数智小国医的内容,原来的 `xiaoguoyi.html` 已删除。

| 项 | 说明 |
|---|---|
| 新站 | https://bucm-digital-xiaoguoyi.pages.dev |
| 首页入口 | 卡片直接跳新站 |
| 旧地址 | `/xiaoguoyi.html` 与 `/xiaoguoyi` 由 `_redirects` 做 301 跳转 |

**保留但已停用:**

- `build.py` —— 静态页生成器。原本生成 `xiaoguoyi.html`,现已无输出目标。
- `data/cases.json` —— 数智小国医的医案数据。**保留作数据资产**,将来可导入新站。

新站的医案数据现在来自**微信云开发数据库**:小程序提交 → 管理员审核 → 网页展示,
不再是「导出 JSON → 跑脚本」这套流程。

旧流程(供参考):小程序导出 JSON → 覆盖 `data/cases.json` → `python3 build.py`。
隐私闸门(`published` + `consent` 双条件)的逻辑仍保留在 `build.py` 里。

## 部署

纯静态站点，可托管于 Cloudflare Pages / GitHub Pages / 任意静态托管服务，无需服务器。

## 版权

© 2026 岐黄数智 · 北京中医药大学
