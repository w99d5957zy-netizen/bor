# 好任务

多幅科研流程图中，同一装置在不同阶段反复出现。若每次让模型另画一遍，即使色彩近似，也可能多出一个零件、误接一条箭头，或者把原本纵向的过程改为横向。目标是让一个已核准的对象在图、阶段和后续版本之间有可追踪的身份。输入为已有图、说明、素材、风格参照和增补范围，输出为实际系列图、可复用母版与映射、样式配置和案例要求的元数据。不推断未知机理，不补造数据，也不把题外装饰当作改进。

# 好作品

入口 SKILL.md 指导运行时 Agent 按案例读材料、调用平台模型、确认母版、组版、复查并交付。brief.py 为每种待生成素材合并相同请求，避免按图数反复抽样；series.py 编译和验证适用的单链版式，复杂结构按入口的原位编辑流程处理。上述两脚本为自编 Python 3.10+ 文本，不持有账户信息。渲染优先使用环境已有工具，空环境示例依赖可从 PyPI 安装 python -m pip install resvg-py==0.5.0。字体须实际可用。按合同交付，不依赖作者电脑。

下面只示意配置语法，需要换成实际输入。plan.json 同目录放置获准的对象文件。每个 role 是稳定语义，每个 asset 是稳定母版，每个节点是一个阶段，可含多次放置。不同状态不用同一 ID。字段 source 与 evidence 填实际来源位置；画布和长度均为 SVG 用户单位，默认等于输出像素。方向 LR、RL、TB、BT 分别表示向右、左、下、上，nodes 按科学顺序填写，不能按屏幕左到右强排。

```json
{
 "case_id":"interface-only",
 "profile":{
  "style":{"font":"Arial","weight":600,"size":20,"ink":"#112F45","paper":"#FFFFFF","arrow":"#155663","line":3,"gap":10,"icon":[100,100],"notes":"front view, fill #D1EBEB, outline #155663 width 4 per 100, no shadow"},
  "roles":{
   "tray":{"asset":"tray","file":"tray.svg","meaning":"input tray","source":"inventory item 1"},
   "lens":{"asset":"lens","file":"lens.png","meaning":"inspection lens","source":"inventory item 2","generate":true,"refs":[{"path":"original.png","use":"identity","scope":"lens outline"},{"path":"reference.png","use":"style","scope":"stroke and fill"}],"preserve":"one circular lens and one handle","allowed":"stroke and fill only"}
  }
 },
 "figures":[{"id":"PanelA","canvas":[500,200],"direction":"LR","count":2,"nodes":[
 {"id":"a","role":"tray","asset":"tray","label":"Input","evidence":"source stage 1"},
 {"id":"b","role":"lens","asset":"lens","label":"Inspect","evidence":"source stage 2"}],"edges":[["a","b"]]}]
}
```

1. 在 /app/work 执行 python -B /skills/weekly-skill/brief.py plan.json jobs。读取 jobs/lens.json，将提示与对应参考附件交给环境真实生图工具。请求文件不会自动发出。按入口检查返回图，获准后保存 lens.png，更新配置和来源，不要把原图误标为模型生成。
2. 执行 python -B /skills/weekly-skill/series.py plan.json build，再运行 python -B /skills/weekly-skill/series.py build。示意产物为 PanelA.svg、PanelA.png、masters/、plan.json、registry.json。映射中 center 为节点框中心，母版在框内等比居中于标签上方。style.notes 约束生图及人工检查，不自动改写原件。
3. 增补按 SKILL.md 第三节操作。输入资产支持 PNG 及含 viewBox、绝对坐标和简单几何的 SVG。带滤镜、字体、CSS 或引用的复杂图标需保留原结构另行处理，不静默删元素。单链工具不处理非均匀间距、非并排复合对象、多行数学标注或专用箭头。渲染器和字体版本可能影响像素，须固定环境再比较。


4. 第二版增加 proof.py，使用 Pillow 10+（实测 13.0.0）和与组版相同的渲染器。两种接口和逐字段配置见 SKILL.md 的“按图核验与恢复”。独立清单防止图稿和错误计划一起通过，局部替换以原图保护区像素为依据。单链增补还验证旧包、案例身份、旧图预览和替换范围。没有 Pillow 时按入口逐图人工复核并披露缺口。

# 好效果

本地自制托盘和放大镜测试覆盖两图起稿、替换一处标签、增补两张反向图，四种方向共八次放置通过独立清单与逐层可见性复核。未改图 SVG 和 PNG 字节相同。另以一张分支底稿替换一个对象并在两个空位放入同一放大镜，授权框外像素零变化，两次运行的 SVG、PNG 和 proof.json 一致。查看了横向图和分支图预览。

错误节点数、错素材、字体漂移、反向边、未授权改图、漏图、长标签及改写 SVG、PNG、母版均被检出。另测独立清单标签不符、次数错误、越界、角色不符和框重叠，均被拦截。合成输入仅用于本地检查。没有在本地执行官方模型或正式案例。检查无法判断模型画出的科学细节是否正确，也无法发现配置和清单共同抄错的内容；复杂素材和框内遮挡仍需对照原件。

## 局部替换接口
**固定布局或分支**。对可信的简单 SVG，在工作副本把每个授权对象独立成无变换、仅有 id 的根级 g，新增处可留空组。连线和标签在组外。保留原件和工作副本，预处理前后先做渲染差分。要求 viewBox 从 0 0 开始且同像素尺寸，无外链、CSS、滤镜、复杂标记。运行 python -B "$K/proof.py" slots slots.json fresh。配置文件与所有源文件放同一专用目录，文件路径相对配置。结构如下，尖括号值按原件填写，数量按实际变动。

    {
      "case_id":"<原ID>","style":{"version":"<版本>","tokens":"<完整样式或随包配置定位及散列>"},
      "roles":{"<角色>":"<素材>"},
      "masters":{"<素材>":{"file":"masters/item.svg","source":"<批准来源>","sha256":"<散列>"}},
      "pages":{"<图ID>":{"file":"base.svg","sha256":"<底稿散列>","counts":{"<素材>":1},
        "slots":{"<组ID>":{"asset":"<素材>","role":"<角色>","box":[10,20,80,90],"evidence":"<图号和阶段定位>"}}}}
    }

box 是整数左上 x,y,宽,高。counts 只统计替换和新增实例，另列未改对象核对总量。每次去掉旧素材和放入新素材分别检查差分边界，最终按所有许可框遮盖后逐像素核对保护区。框内若有交叉线、比例尺等保护内容，应缩小框或用精确掩膜分层编辑，框外通过不能证明框内安全。检查 proof.json、逐图 SVG 和 PNG，复用时带齐配置引用的底稿与母版或按合同给出可解析定位。复杂输入转第 3 节原位流程，禁止把不支持的元素删掉以求通过。


## 复合阶段复核

同一阶段可在主对象后增加 "extras":[{"role":"lens","asset":"lens","evidence":"原图第一阶段右侧"}]。在该两阶段合成示例，第一阶段主 tray 并排 lens，第二阶段只有 lens。设 icon 为 [152,100]，item_width 为 65，gap 为 10，counts 为 {"tray":1,"lens":2}。独立真值表 extras 为 {"a":[["lens","lens"]]}，a 为首节点 ID。已实际渲染并验证三次放置、阶段错配和数量错误；素材为本地测试几何，未运行官方生图。
