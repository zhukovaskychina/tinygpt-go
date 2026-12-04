# 2026-12-04：v9第三100前50篇原稿独立审阅

日期：2026-12-04，Asia/Shanghai。

问题：真实教师原稿sequence201–250需要逐篇实际卡/job/全文审，不因停止、机械格式或教师身份直接批准；251–300由root审，本阶段未人工阅读。

输入：`data/balanced-writing-v1/body-batch-v9/201-300-full-review-input-v1/first50.full-review.input.jsonl`，SHA256 `c90bec9f8e2bcf6dd4f74f0687fb50633fbd2f32b93b7a63279c7f07f9d0c77f`。实际jobs SHA256 `73555b4dc59b8b15f883e761df33421d372d095595d0513911dfccedc89c9f29`、实际raw SHA256 `f020c640ba4683e22e979b75f12073f34d5ded08aa35b78d08130db04efda1a5`，路径逐条保全在input-binding和receipt。全部50实际job/raw/body与source完全绑定，原始EOS且未cap仅作为停止证据，不当正文通过。

根因与结果：50实际卡/job/raw全文读完，原稿30 accept、19 minor、1 rewrite_quarantine。实际本半区有5应用文（201–205），不是6；201生日卡、202征稿启事可接受，203预案老师先确认/地点/改期措辞，204指定署名与不代承诺，205未给老师姓氏和班号、整理目的，均需小修。文书允许必要标题、称呼和题设日期，不把虚构范例擅当真实个人信息。

唯一重写隔离为232/body-v9-plain-0228：原卡明示不凭红薯长短厚薄判断谁吃多，正文却以长实/厚空/凹坑和手感推断谁该让谁，弟弟自称拿多与我更实在的说法也含混。核心教学与因果需重整，不增虚构称重数字凑结论，未为此写小修后冒充原稿合格。

19小修中，引号、禁止额外姓名与物件指代分别列项。223石子倒出后又指鞋里、239照片只熊却出现兔子、241无镜片纸框称字迹更清、248没取鞋却空出钩，均以具体原句留证。228原卡明确不虚构钟摆结构，原稿编铁条钟摆及扯另一花瓶影子的因果，局部换成听声看瓶影；不是断言任何旧钟都没有钟摆。

处理：保持开放创作判断，源卡顺序或情境差异单列，不把其余全部合理虚构都算错。219重新排水果、221带菜下楼、226纸蝴蝶直接被感谢、227魔法留歪圆等可以形成完整作品，不按封闭算题世界拒绝。小花等花开、食物睡觉、光影呼吸与其他明显比喻不当自然科学命题。244悬停主语为手，不无据断言毛巾真反重力；245调整球、收道具等一般省略不机械判物体瞬移。246绣花松紧透底的专业针法解释仅待核，不因本代理不知道就判硬错或加新门。未据木碗、蛋托等未知具体材料和载重构造食品/医疗/监管新验收门。原grade是读写目标，不强等主人公年龄，也不单按字数降级。

## 编辑候选与独立身份

本代理随后为19minor显式制作本地候选，所有新文 `independent_approval=null`、`body_review_pass=false`、`training_ready=false`、`deployment=false`。每行完整原job、原raw、新raw、单段衍生、完整字符与unified diff、逐操作及源SHA；无新增父。原50裁决和正文冻结不变，改后文本必须交其他审阅者全文批准。

v1保留；编辑者通读新文后另存v2，只有203“描画室内的物件”避免再连读成画室，239两玩偶各一框，241明确我放回眼镜再盖盒的三处连贯澄清。不是独立复审通过。203/204/205/228/239/241/248标明语义修改或状态桥接，不伪称标点修；248确实把确认干取一双、空钩与剩两双继续晾接起来。

候选 `201-250-comprehensive-independent-v1/local-editor19-v2/bodies.actual19.candidate.jsonl` SHA256 `195edc6f767b846c50b8f4388906704c152dabf46c2233b9250ca55663f5211c`。root收到后负责独立全文审，不自批。

## 证据与验证

输出目录 `data/balanced-writing-v1/body-batch-v9/201-250-comprehensive-independent-v1/`：`reviews.actual50.jsonl`含11rubric、实际全文、scope/grade/parent、逐字证据offset；`summary.actual50.json`列裁决、应用文实际量、格式-only子集与专业术语待核；`artifact-sha256.json`冻结输入和输出。

CPU验证：50无重无漏、实际源bytes与canonical row/job/body SHA全对、证据offset全对；19编辑操作全链重放、完整char diff重建、unified hunks与独立重算一致，单段只是保全raw后的显式衍生；原50及19新文实际六标签均0。19全无自批、grade与父ID不变。第一次打印总计在已保存第50篇后因临时脚本漏导入rows报NameError；随后正确导入重算50行与30/19/1，不重写receipt或绕过验证。

归档脚本：`scripts/review_writing_v9_201250.py`、`scripts/edit_writing_v9_201250_candidates.py`。没有修改训练/推理路径，未重复Go/GPU数值测试，没有GPU、模型加载或训练。

状态：原50有限全文审完成；19新编辑仍待他人独审，232隔离，正式ready全部false。不是专家认证或学生能力分数，不代表最终Go encoder、全局去重、独立作品数、预算或开训门通过。
