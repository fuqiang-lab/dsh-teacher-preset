# Chaoxing 端点逆向通用方法（probing）

当你面对一个**还不知道接口路径**的超星功能时，不要猜 URL，从平台前端 JS 里挖。
这是唯一的可靠方法（超星全是私有接口）。

## 三步法
1. **取入口页**：用 cookie 打开该功能的入口页面（普通 HTML 或 SPA 外壳）。
2. **下载其引用的 JS**：正则页面里的 `<script src="...">`，尤其内联 `<script>`
   和按需加载的 `.../js/xxx.js`。按功能关键词筛选要下载哪些。
   **⚠ 还要顺着 `import` / `require` 往下走**——见下方「只搜单个 HTML 是不够的」。
3. **从 JS 里提取真实 AJAX 路径**：
   - 正则 `url : "/...` 与引号包裹的 `/...` 路径；
   - 按关键词过滤（`course`, `graph`, `knowledge`, `topic`, `person`, `clazz`,
     `task`, `group`, `renwu`, `project`, `work`…）；
   - 抓 `$.ajax({...data:{...}})` 快看确切参数名。
   - **一次性把所有引号包裹的 `/xxx/yyy` 路径全抓出来**（`re.findall(r"[\"'](/[a-zA-Z][a-zA-Z0-9_/\-]{3,60})[\"']", t)`），
     比按关键词猜准得多——顺着接口清单能直接看出模块划分。

### 只搜单个 HTML 是不够的（真实教训）

任务引擎的章节树接口挖了好几轮才找到，原因就是**只在 `taskList.html` 里搜**。
线索其实在它 import 的另一个文件里：

```
taskList.html:7455   import { ... useAddChapter ... } from '/taskpoints/js/assetsHook.js'
assetsHook.js:3329   useAddChapter()
assetsHook.js:3625   searchChapterTree() → POST /taskChapter/getData
```

→ **拿不到接口时，先 grep 入口 HTML 的 `import` / `require` / `<script src=`，把依赖的 js 都下下来再搜。**

### 最快的办法：在 UI 里真操作一次 + 抓包

比读源码更快、更可靠，因为直接拿到真实 payload。
本套件的「学习资料三段式链路」（`addOrEdit` → `getData` → `saveTaskPoints`）
就是这样拿到的——手动挂一个视频，全程抓包，payload 一字不差。

浏览器侧要点：
- `browser_session start` 带 **`noFocus: true`**，否则会抢走教师焦点。
- 弹层 / teleport 下拉用**限定作用域的 CSS 选择器**（如
  `.xtaskDesign_select_con .xlist:nth-of-type(2) li:nth-child(4)`），裸 ref 常 `DOM Error`。
- 切换标签页前先 `debugAction: stop` 结束当前抓包。

实例（已用此法拿到）：
`/mooc2-ans/visit/courselistdata`、`/mooc2-ans/visit/course-statistic`、
`/mooc2-ans/fileCourse/create`、`/mooc2-ans/course/start-again`、
`/v2/apis/active/pcActivelist`（活动列表）、`/v2/apis/task/*`（分组任务系）。

## 判断 JS 是否已服务化
- `_CP_widget_` 定义在 `serviceDomainScript` 中：若为 `""`，widget API 是**同源**
  直接调 `https://mobilelearn.chaoxing.com/...`；否则要走它拼的前缀。
- 带 `v=` 时间戳的 JS（`?v=1786737600001`）是构建号，路径本身不带版本也能用。

## 验证读端
改了新端点先用**安全读**验证（返回 JSON/HTML 而非跳登录页）：
headers 至少 `Cookie + UA + Referer + X-Requested-With`。

## 坑
- 别拿搜索引擎/web_search 找超星接口——大概率是死路，直接 probe 平台自己的 JS。
- 巨型单行 curl 会被命令解析拦（长度/`&`）→ 用 python 脚本读 cookie 文件。
- SPA 页面 HTML 只是模板壳，真数据全在 follow 的 AJAX；不会时看它的 `<script>` 内联片段里的 url。
- **cookie 不能靠跨子域 `document.cookie` 注入**：`passport2` ⇄ `mooc2-ans` ⇄ `mooc1`
  之间会丢。必须在同一域下登录后取完整 cookie 串，用 `requests` + `Cookie` header 携带。
- **native python 用 `C:/...` 路径**，别用 `/c/...` 或 `/tmp`（MSYS 与原生解释器不一致）；
  中文文件名在 python 内用 `glob` / 直接列目录构造，别用 shell 通配符传中文名。
