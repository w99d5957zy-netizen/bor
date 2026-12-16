# 好任务

一次学术改稿可能只要求把第三页改成适合评审的简短表述，却误删实验条件、改坏后页或沿用旧备注。这里选择有论文依据的局部改稿与回退。输入为已有演示、研究材料、修改指令、受众、页数与时限；输出为可编辑修订稿、页级证据、逐项差异与真实预览。可从模板建立初稿再迭代。不推测缺失数据，不代做文献综述。

# 好作品

SKILL.md 是入口。沿用并随包提供此前自编的 deck.py 模板填充与证据核验，扩展 preview.py 支持起始稿和改稿；本题新增 revise.py，直接限定可修改的 XML 文字节点，检查全包未批准内容，保留回退副本，逐页比较真实渲染像素。脚本均在同一目录，无外部私有资源。Python 3.10+，允许安装时用 python -m pip install python-pptx==1.0.2 "lxml>=4.9" "PyMuPDF>=1.24" "Pillow>=10"。另需实际字体和 LibreOffice 或指定渲染器。不要安装未授权服务。

## 最小调用示例

以下为自造单页接口练习。保存为 try_demo.py 并在空的工作目录执行 python try_demo.py；把脚本目录作为 PYTHONPATH 或把示例与四个脚本放在一起。实际任务必须读真实起始稿和论文。

```python
from pathlib import Path
from pptx import Presentation
from revise import targets, save, apply, verify, restore
from deck import hashfile

base = Path("initial.pptx")
assert not base.exists() and not Path("source.txt").exists()
d = Presentation()
slide = d.slides.add_slide(d.slide_layouts[1])
slide.shapes.title.text = "Bench test"
slide.placeholders[1].text = "The measured delay was 8 ms on the bench."
slide.notes_slide.notes_text_frame.text = "Point to the reference clock."
d.save(base)
Path("source.txt").write_text("Table A. The measured delay was 8 ms on the bench.", encoding="utf8")
idx = targets(base)
field = next(t for t in idx["targets"] if t["runs"][0].startswith("The measured"))
request = Path("request.json")
save(request, {
 "case_id":"demo", "round":"r1", "base_sha256":idx["sha256"],
 "docs":{"paper":"source.txt"}, "audience":"reviewers","limit":1,"seconds":45,
 "pages":[{"page":1,"role":"result","claim":"Bench test","seconds":35,
   "boundary":"Only the bench was tested.",
   "sources":[{"doc":"paper","page":1,"locator":"Table A","kind":"measured",
      "quote":"The measured delay was 8 ms on the bench."}]}],
 "changes":[{"page":1,"area":"slide","shape":field["shape"],"run":0,
   "before":field["runs"][0],"after":"Delay on the bench was 8 ms.",
   "why":"Shorten for reviewers","retain":["on the bench"],"refs":[0],
   "locks":["8 ms"],"result":True}]
})
apply(request,base,Path("r1"))
verify(request,Path("r1"))
restore(Path("r1"),Path("recovered.pptx"))
assert hashfile(base)==hashfile(Path("recovered.pptx"))
```

示例输出 r1/talk.pptx、diff.json、request.json 和 parent.pptx。diff 的 pages 每页包含证据、变更前后、改动原因与对象框；空 changes 表示该页不改，不能省略。parent 是工作区快照，不要把历史稿误交为最终稿。

## 真实调用与复核

```sh
K=/skills/weekly-skill
cd /app/work
python -B "$K/revise.py" scan initial.pptx inventory.json
python -B "$K/revise.py" apply request.json initial.pptx r1
python -B "$K/revise.py" verify request.json r1
python -B "$K/preview.py" original initial.pptx before
python -B "$K/preview.py" request.json r1 after
python -B "$K/revise.py" pixels r1 before after visible.json
python -B "$K/revise.py" restore r1 recovered.pptx
```

每轮单独保存请求与版本目录。相对材料路径以原请求所在目录为基准，复跑保留这个关系。area 为 slide 或 notes，page 及物理源页从 1 开始。shape 为该区域实际形状 ID，run 为该形状内按 XML 顺序的普通文字段零基序号，表格按单元格顺序展开。refs 是本页 sources 的零基序号。claim 必须是页面中可找到的短句。不支持组合内嵌、超链接文字及动态字段直接改写。要改数字另给 correction_reason 和准确来源，锁定整个数值及单位。retain 保留同一段的既有条件。锁定与短引只能做字符串验证，需要人工判断语义。sources.kind 取 measured、method、context、schematic、simulation、prior、limitation、interpretation、theory 或 metadata。PDF 定位和引文须在同页可搜索；文本以换页符分页。

图表及生成分支运行 deck.py inspect template.pptx slots.json、deck.py index paper.pdf pages.json、deck.py build plan.json v0、deck.py verify plan.json v0。用实际 Python 解释器执行。plan 复用示例的 case_id、docs、audience、limit、seconds，另填 mode 为 create、base 为无示例页的真实模板、min_pt 为字号下限、可选 exact 为固定页数。用 slides 代替 pages，各页保留 claim、sources、seconds、boundary，增加 explain、transition、layout 和 fields。layout 是零基母版与版式序号数组。fields 如 [{"slot":"ph:0","text":"Bench test","refs":[0]}]，ph 对应真实占位符 idx，id 对应 shape ID。每个标题或正文槽位单段，量与编号填 locks，实测结果标 result。原生表格填 cell 的一基行列。可选 picture 需含 slot 图片槽、ref 本页来源下标、rect 未旋转 PDF 左上角起算的四边坐标 pt、caption 图注。图注必须另作可编辑字段绑定同一来源，包含原定位。生成后有 evidence.json 和 talk.pptx。带样例稿可用 mode 为 edit，要求同页数，按原文填各字段 before 与每页 before_notes。复杂结构遵循入口的原生编辑路径。

preview.py 末尾可追加实际导出 PDF，跳过 LibreOffice 调用。检查页数、可提取文字、字体及 PNG。若使用其他真实渲染工具，按 slide-1.png 等连续命名再做 pixels，保持同环境同尺度。比较采用实际形状外框外扩约 2 像素以容纳像素取整，表格按全表，备注不划可修改区域。文本转曲、旋转、跨框阴影与动态日期可能触发人工复核。恢复操作生成新文件，不覆盖原件，不能替代外部签名或备份。


## 第二版操作说明

**原生表格**。新建页可在 slides 对应项添加以下 table 配置。前提是材料明确授权摘录，CSV 第一行是唯一表头，首列是唯一行键，UTF-8，逗号分隔，无空单元。slot 是实际空正文或内容占位符，caption 须另有同文可编辑字段引用 ref。下例仅说明接口。

~~~json
{"file":"bench.csv","sha256":"<源表实际SHA256>","slot":"ph:1","header":["Clock","Delay (ms)"],"keys":["A","B"],"caption":"Table A. Trigger alignment on the bench","ref":0,"pt":22}
~~~

逐格回读原生表，保留前导零与小数位。不得自动插补或把合并表扁平化。另核对原表、摘录、演示稿三者的行列含义和限定条件。editable table 不等于已验证数据真实性。若表过密，先保留关键行和分母，附摘录位置，不得静默缩字。已有表格用局部改稿前后复核整行及表头。

**版本衔接**。依次保存 v1.json 和 v1/、v2.json 和 v2/，请求与对应目录同名同级。运行 python -B revise.py history chain.json v1 v2，按传入顺序复查每轮原稿、请求、来源、成品及父子指纹。chain.json 的 delivery 绑定最后一稿。需纠正数字、单位、图号或删除量值时写 correction_reason。恢复到新文件后重建下一轮请求。若只做一轮可直接 verify。每页须重新核对跨 run 文字，脚本的常用量纲识别不覆盖所有单位。

**独立验收**。从原文及指令预先另列 gold.json。运行 python -B review.py gold.json v2/talk.pptx audit actual.pdf；没有实际导出时省略末参并声明限制。输出 review.json、speaker.md 和所给 PDF 的逐页预览。以下为单页结构示例，角色由实际任务指定，页数按 pages 数组，layout 为零基母版和版式，cue 是备注中独有的提示，keep 为须在引文和页内同时出现的原串，forbid 为不得残留的旧串。需提供独立的解释、边界和过渡三行及来源。可选 fonts 填 PDF 允许字体名列表。
~~~json
{"template":"template.pptx","docs":{"paper":"source.txt"},"seconds":45,"required":["result"],"pages":[{"roles":["result"],"layout":[0,1],"seconds":35,"claim":"Bench test","cue":"Point to the reference clock.","forbid":["8 s"],"acceptable":"bench only","uncertainty":"field use untested","evidence":[{"doc":"paper","page":1,"locator":"Table A","quote":"The measured delay was 8 ms on the bench.","keep":["8 ms"]}]}]}
~~~
该结构示例针对含完整备注的成品，最小局部改稿练习只保留一句旧备注，需另获授权补齐后才满足此项。工具沿用自编论文转演示稿核验模块。对转曲文字、重排后的模板 XML、多栏阅读顺序、真实因果和对象遮挡须结合原稿人工判断。不可把配置声明的角色当作主线成立的证明。

# 好效果

自制四页台架材料，实际完成新建、第三页正文和备注局部修改、再次压缩正文、回退及两轮连续核验。恢复文件与前版 SHA256 相同。以本地 Artifact Tool 分别渲染三个版本，两轮各四页像素比较均未发现编辑框外变化。另生成并查看原生表格，逐格保留 0.00 和 8.00。检出错父版本、旧文字、单位、限定条件、重复定位、错引、证据类型、不可见主张、额外数字、母版及页面篡改、逆序版本、只锁数字的错单位和源表更改。未运行正式案例、对照、目标 Office 放映或本机 LibreOffice 正向 PDF 导出。小样验证技术路径，未测得平台增益。
