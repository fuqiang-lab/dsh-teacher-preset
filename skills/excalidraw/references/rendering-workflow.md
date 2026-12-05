# 渲染工作流

## 目的

`.excalidraw` 只是中间产物。真正的质量判断要看渲染后的 PNG。

渲染走**本地 bundle**（`excalidraw_umd.js` + React UMD），不联网，效果与 excalidraw.com 一致。

## 首次安装

```bash
uv sync --project {baseDir}/scripts
uv run --project {baseDir}/scripts playwright install chromium
```

依赖说明：

- `uv`：管理 Python 运行环境
- `playwright`：驱动无头 Chromium 打开本地模板并把 SVG 截成 PNG
- 浏览器资源首次安装较慢，属于正常现象

## 渲染命令

```bash
uv run --project {baseDir}/scripts python {baseDir}/scripts/render.py /absolute/path/diagram.excalidraw
```

输出默认写到同名的 `.png`，也可以显式指定：

```bash
uv run --project {baseDir}/scripts python {baseDir}/scripts/render.py diagram.excalidraw -o preview.png -s 3 -p 64
```

| 参数 | 默认 | 说明 |
|---|---|---|
| `-o, --output` | 同名 `.png` | 输出路径 |
| `-s, --scale` | `2` | 缩放倍数 |
| `-p, --padding` | `40` | 四周留白（px） |
| `-w, --width` | `6000` | 视口最大宽度 |
| `--json-out` | — | 导出展开简写后的 JSON |
| `--no-expand` | 关 | 跳过简写展开 |
| `-q, --quiet` | 关 | 静默模式 |

单次渲染大约 10-15 秒（冷启动含 Chromium 拉起）。同一批图连续渲染会快一些。

## 处理流程

1. 校验 JSON：`type` 必须是 `excalidraw`，`elements` 非空，`id` 唯一
2. 展开箭头简写（`from` / `to` / `absolutePoints`）为原生几何与绑定
3. 用本地 Excalidraw bundle 生成 SVG
4. 按 `--scale` 栅格化成 PNG，四周留 `--padding` 的空白

## 推荐迭代循环

1. 生成 `.excalidraw`
2. 渲染 PNG
3. 打开 PNG 检查布局
4. 修正 JSON
5. 再渲染一次
6. 直到没有明显问题再交付

## 检查什么

- 文本是否裁切
- 箭头是否落对位置（用 `from` / `to` 就不会偏）
- 区块之间是否拥挤
- 是否有大面积空洞
- 技术证据块是否可读
- 标题、主流程、说明文字是否有清晰层级

## 常见修正

- 扩大文字容器
- 调整节点 `x` / `y`
- 给箭头增加转折点（`points` + `absolutePoints`）
- 重分配区块间距
- 缩小次级元素，放大核心节点
- 边缘被裁 → 加大 `-p`

## 排错

| 现象 | 处理 |
|---|---|
| `playwright is not installed` | `uv sync --project {baseDir}/scripts` |
| `Executable doesn't exist ... chromium` | `uv run --project {baseDir}/scripts playwright install chromium` |
| `offline Excalidraw bundle missing` | 确认 `scripts/` 下三个 UMD 文件齐全 |
| 箭头位置偏移 | 改用 `from` / `to`；或 `--json-out` 查看展开结果 |
