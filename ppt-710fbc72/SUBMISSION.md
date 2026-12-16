# 学术汇报整册模板迁移

## 好任务
同一研究从组会转向答辩时，原稿对象和讲稿要迁进指定母版。改背景容易漏掉末页、错套同名版式或丢掉图号。验收单位是每个原对象、每个目标槽和每张导出页。

## 好作品
按 SKILL.md 操作。Python 3.10+，python-pptx 1.0.2、lxml、Pillow、PyMuPDF（import pymupdf），渲染用 LibreOffice 或目标软件真实导出的 PDF。探测依赖后使用环境已有工具，不能安装时按入口扩展路径处理。无联网需求。下例在空工作目录执行，K 指向包目录。合成接口示例仅演示一个槽，实际以指定模板与材料为准。

```sh
K=/skills/weekly-skill
python - <<'PY'
from pathlib import Path
from pptx import Presentation
import json
Presentation().save('template.pptx')
Path('paper.txt').write_text('Protocol. Clocks shared a trigger.',encoding='utf8')
s=dict(layout=[0,1],seconds=20,claim='Clocks shared a trigger',
 sources=[dict(doc='d',page=1,locator='Protocol',quote='Clocks shared a trigger.',kind='method')],
 fields=[dict(slot='ph:0',text='Clocks shared a trigger',refs=[0])],
 explain='Point out the common timing origin.',boundary='Accuracy was not reported here.',
 transition='What comparison does this allow?')
plan=dict(case_id='interface',mode='create',base='template.pptx',docs={'d':'paper.txt'},
 audience='Lab',seconds=30,limit=1,exact=1,min_pt=16,slides=[s])
Path('plan.json').write_text(json.dumps(plan),encoding='utf8')
PY
python -B "$K/deck.py" inspect template.pptx slots.json
python -B "$K/deck.py" index paper.txt pages.json
python -B "$K/adapt.py" apply plan.json v1
python -B "$K/adapt.py" check plan.json v1
python -B "$K/preview.py" plan.json v1 proof
```

示例输出为 v1/talk.pptx、evidence.json、inheritance.json 和 proof/talk.pdf、slide-1.png、render.json。已有真实导出时将 PDF 路径追加到最后一条命令，此时 PDF 保留原位置。每次使用新目录。工具抛错的目录为中间件，修复 plan 或环境后重跑。

- 跨模板时先执行 python -B "$K/adapt.py" scan old.pptx old.json。plan 增加 start 为 old.pptx、start_hash 为扫描的 sha256，routes 覆盖 objects 所有键。例如 {"1/2":{"to":[[1,"ph:0"]],"why":"保留方法主张"},"1/notes":{"to":[[1,"notes"]],"why":"重排过渡"}}。删项需空 to、why、omit_allowed_by 写明授权位置。组合对象另列内部映射。路径相对 plan。仅生成时可省略 start 相关字段。
- create 需要零页真实模板；edit 需要与计划等页的原稿，各字段填 before，每页填 before_notes。仅支持简单单段占位符，禁止改受保护字段。省略 pt 继承字号，指定时遵守 min_pt。母版、版式、refs 和 ref 从零起，ph 取实际 idx，页码从一起。docs 支持 PDF、UTF-8 txt/md（换页符分隔）。数字填 locks 如 ["8 ms"]，结果字段加 result 为 true。kind 枚举见 deck.py 的 preflight。
- 可选页字段 picture 示例 {"slot":"ph:1","ref":0,"rect":[20,80,420,260],"caption":"Fig. A 设备示意"}，裁框为无旋转 PDF 左上起算 pt，caption 必须是另一字段全文并含原定位。版式须有图片槽。辅助程序按 200 dpi 提取，需矢量、复杂表格或多图时走扩展路径。
- 每页判据写入复核表，列为预期、来源、容许范围、不确定性、实际、处置。主线与讲解允许等义缩写，要求限定条件和方向不变；页结构允许合并支撑但不可丢主张；图号、量纲与对应数据零容差；模板按真实关系与槽框核对；导出页宽高偏差超 1 pt、文本超框检索余量 3 pt、字号低于目标超过 0.5 pt 均提示复核。字体替代与图像是否正确须看图，渲染检查无法证明科学解释正确。

## 好效果
本地合成四页迁移重读通过。分别移除末页备注路由、改变末页标题字号、替换结果数字、指定不存在的目标槽，检查均报错。另测 PDF 图示裁取和错误导出件拦截。以上是功能测试，未获得平台白板、正式分数或效率对照。可按相同输入统计首次通过页数、返工页数、缺失来源数和总耗时，按平台实际运行对照。
