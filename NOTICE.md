# 第三方内容声明（NOTICE）

本包（`dsh-teacher-preset`）自身按 MIT 许可发布，见 [LICENSE](./LICENSE)。

`skills/` 下的部分技能来自第三方项目，随包分发时保留其原有许可与署名，**未改动其许可条款**。
各技能正文中若另有许可声明，以该处声明为准。

| 随包技能 | 来源 / 署名 | 许可 |
|---|---|---|
| `ppt-master` | Hugo He — https://github.com/hugohe3/ppt-master | MIT，全文见 `skills/ppt-master/LICENSE` |
| `ppt-master/scripts/pptx_shapes/data` | 派生的 Office 形状定义数据 | Apache-2.0（`LICENSE-APACHE-2.0.txt`）与 Open XML SDK MIT（`LICENSE-OPEN-XML-SDK-MIT.txt`），见 `skills/ppt-master/scripts/pptx_shapes/data/NOTICE.md` |
| `excalidraw/scripts/*_umd.js` | Excalidraw / React / ReactDOM 的浏览器 UMD 构建 | 各自上游许可（Excalidraw: MIT；React / ReactDOM: MIT） |
| `drawio` | 经 skillhub 分发的社区技能，元数据见 `skills/drawio/_skillhub_meta.json` | 未随包附带许可文件 |
| `excalidraw` | 经 skillhub 分发的社区技能，元数据见 `skills/excalidraw/_skillhub_meta.json` | 未随包附带许可文件 |
| `chaoxing-suite` | 本包作者编写（超星学习通脚本套件） | 同本包，MIT |
| `lesson-plan-generator` | 本包作者编写 | 同本包，MIT |

## 使用前请注意

- `skills/ppt-master/.env.example` 只包含变量名与说明，**不含任何密钥**；真实密钥需使用者自行提供。
- `skills/chaoxing-suite` 的脚本会读写超星学习通平台上的教学数据，需要使用者自己的 cookie；
  本包不包含任何账号凭据，也不对平台条款之外的使用负责。
- `skills/excalidraw/scripts/excalidraw_umd.js` 等 UMD 文件由上游构建产物原样包含，未做修改。
