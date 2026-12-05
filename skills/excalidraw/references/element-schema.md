# Excalidraw 文件结构与元素参考

## 文件最小结构

```json
{
  "type": "excalidraw",
  "version": 2,
  "source": "https://excalidraw.com",
  "elements": [],
  "appState": {
    "viewBackgroundColor": "#FFFFFF",
    "gridSize": 20
  },
  "files": {}
}
```

| 顶层字段 | 类型 | 说明 |
|---|---|---|
| `type` | string | 固定为 `excalidraw` |
| `version` | number | 常用 `2` |
| `source` | string | 通常 `https://excalidraw.com` |
| `elements` | array | 所有图形元素，必填非空 |
| `appState` | object | 画布状态；`viewBackgroundColor` 控制底色 |
| `files` | object | 嵌入图片资源，没有就用 `{}` |

## 通用元素属性

| 属性 | 类型 | 必填 | 默认 | 说明 |
|---|---|---|---|---|
| `id` | string | 是 | — | 唯一标识，建议可读（`agent_box`） |
| `type` | string | 是 | — | 元素类型，见下 |
| `x` / `y` | number | 是 | — | 左上角坐标 |
| `width` / `height` | number | 形状是；arrow/line 可省略 | — | 尺寸 |
| `angle` | number | 否 | `0` | 旋转，弧度 |
| `strokeColor` | string | 否 | `#1e1e1e` | 描边色 |
| `backgroundColor` | string | 否 | `transparent` | 填充色 |
| `fillStyle` | string | 否 | `hachure` | `hachure` / `cross-hatch` / `solid` |
| `strokeWidth` | number | 否 | `2` | 线宽 |
| `strokeStyle` | string | 否 | `solid` | `solid` / `dashed` / `dotted` |
| `roughness` | number | 否 | `1` | `0` 平滑 / `1` 手绘 / `2` 更草 |
| `opacity` | number | 否 | `100` | 0-100 |
| `roundness` | object | 否 | `null` | `{"type":3}` 圆角；不写或 `null` 为直角 |
| `seed` | number | 否 | 随机 | 固定手绘纹理，便于结果稳定 |
| `groupIds` | array | 否 | `[]` | 分组 |
| `isDeleted` | bool | 否 | `false` | 为 true 时渲染忽略 |
| `locked` | bool | 否 | `false` | 锁定 |

多数元素还会带 `version` / `versionNonce` / `updated` / `boundElements` / `frameId` / `link`，渲染不关心，可省略。

## 元素类型

### `rectangle`

标准方框，用 `width` / `height`。要圆角加 `"roundness": {"type": 3}`。

### `ellipse`

椭圆/圆形，`width` / `height` 是外接矩形。

### `diamond`

菱形，用于判断节点。`width` / `height` 是外接矩形。

### `text`

| 属性 | 默认 | 说明 |
|---|---|---|
| `text` | — | 文本内容，支持 `\n` |
| `fontSize` | `20` | 字号 px |
| `fontFamily` | `1` | `1`=Virgil 手写 / `2`=Helvetica / `3`=Cascadia 等宽 |
| `textAlign` | `left` | `left` / `center` / `right` |
| `verticalAlign` | `top` | `top` / `middle` |
| `containerId` | `null` | 放进某个形状时填该形状 id |
| `originalText` | — | 通常与 `text` 相同 |

放进形状时，`x` / `y` 要落在形状内部；居中文本把 `textAlign` 设 `center` 并把坐标放到形状中心附近。

### `arrow` / `line`

| 属性 | 说明 |
|---|---|
| `points` | `[[dx,dy],...]`，相对箭头 `x,y` 的偏移。两点即为直线 |
| `from` / `to` | **简写**，填元素 id，自动吸附到边缘（见下） |
| `absolutePoints` | **简写**，`true` 时 `points` 按绝对坐标解释 |
| `startBinding` / `endBinding` | 原生绑定 `{"elementId":"...","focus":0,"gap":8}` |
| `startArrowhead` | `"arrow"` 或 `null` |
| `endArrowhead` | `arrow` 默认 `"arrow"` |
| `elbowed` | 是否折线样式 |

原生写法示例（箭头从 (100,100) 向右 200、向下 50）：

```json
{"id":"a1","type":"arrow","x":100,"y":100,"points":[[0,0],[200,50]]}
```

**推荐改用简写**，避免 `points` 与 binding 几何对不上：

```json
{"id":"a1","type":"arrow","from":"box_a","to":"box_b"}
```

展开规则见 `SKILL.md` 的"箭头简写"一节。

### `freedraw`

自由笔迹，`points` 为相对偏移数组。

## Excalidraw 原生配色速查

走"经典手绘风"时用这套；走"干净语义风"时用 `color-palette.md`。

### 描边

| 色值 | 颜色 |
|---|---|
| `#1e1e1e` | 黑（默认） |
| `#e03131` | 红 |
| `#2f9e44` | 绿 |
| `#1971c2` | 蓝 |
| `#f08c00` | 橙 |
| `#6741d9` | 紫 |

### 填充

| 色值 | 颜色 |
|---|---|
| `#a5d8ff` | 浅蓝 |
| `#b2f2bb` | 浅绿 |
| `#ffec99` | 浅黄 |
| `#ffc9c9` | 浅红/粉 |
| `#d0bfff` | 浅紫 |
| `#ffd8a8` | 浅橙 |
| `#e9ecef` | 浅灰 |
| `transparent` | 无填充 |

## 布局数值

- 标准节点：160-200 × 60-80
- 节点间距：80-120px
- 菱形判断节点：180-200 × 100-120（更高的空间）
- 文本放进形状：相对形状原点偏移 `x+20~40`、`y+15~25`
- 同类节点用一致尺寸，跨层级节点用明显尺寸差

## 校验清单

生成后至少确认：

1. `type` 是否为 `excalidraw`
2. `elements` 是否非空
3. 所有 `id` 是否唯一（渲染器会直接报错）
4. 箭头引用的 `from` / `to` 目标是否存在（不存在会打 `WARNING` 并跳过）
5. `text` 字段里只有可读文本，不要塞无关结构
6. 同一张图不要混用两套视觉风格
