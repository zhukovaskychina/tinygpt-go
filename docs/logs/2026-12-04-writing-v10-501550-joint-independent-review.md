# v10 501–550 原稿与学生问题联合独审

日期：2026-12-04（Asia/Shanghai）。

## 问题与范围

对501–550的实际卡、教师system/job、原始正文与事先写好的学生自然问题一遍全文审查。教师为Qwen，问题作者为essay_scale；本审稿者未写两者，可独立判断原稿。只审此50，不外推整个教师、作文库或学生模型能力。551–600由root审，不重复计数。

输入：`data/balanced-writing-v1/body-batch-v10/501-600-paired-review-input-v1/first50.paired-review.input.jsonl`，SHA256 `f8fe6ab3e22051273ba863f1d6e5bb67d9f1758ccede35d98a63acc87a7d7e61`。

## 实际判断与根因

原稿32接受、18局部修改、0重写隔离。18为502、504、505、508、512、517、519、520、521、528、530、531、532、536、538、544、547、549。正文11项与题文配对6项分开记录，原始配对44接受、6需随正文修复；不需要改写这50个学生问题。文书502额外星期、504额外班级/年份/星期、505把读者G5当小组身份；517把学弟弟写成学妈妈；536把砣移在秤钩而非秤杆；544未听到孩子偏好便替他说。引号错误另记格式，不一概叫语义/科学错误。

两篇阅读感受为527、528：527有现实读者与两人物听雨/护书证据，接受；528把不着急的原因说成观察，需明确储藏食物对开头安静的照应。没有强制先误解再重读或温暖结尾。允许原创材料一致扩展，不假托真实书名或原句。

518孩子对手机说话不等于已握住手机，爸爸递手机可顺读；545家人接点心可理解普通转交省略；550跳下可为亭阶。不据未写日常每一步硬造物体/人物矛盾。target年级不等于主人公年龄，v10普通虚构允许姓名。未将松节油、竹屉、怀表等未知专门细节扩成食品/医疗/安全新门。531先指太爷爷而非源卡先指自己、507未逐写卡末动作、546当次词典旁造句等源卡未逐槽覆盖单列，不把原稿A冒称所有卡槽严格复现。

536实际重新打开主来源：[永康市局现场木杆秤工匠报道](https://zhejiang.chinatax.gov.cn/art/2021/6/16/art_17846_507181.html)，阅读第9–13行，核对拨秤砣、提秤杆操作。原文千斤重担接做人句可为格言，不单判作承重物理断言；修改是明确位置、实际回答孩子所问。

## 处理与证据

输出目录：`data/balanced-writing-v1/body-batch-v10/501-550-comprehensive-joint-independent-v1/`。

- `reviews.actual50.joint.jsonl` SHA256 `38b8e7b7a75c595a9c5a6001106263ec6835ac25ac96d58cceaf4e81cf7622ed`。保留全部原消息、卡、job、raw、query、父ID、原/衍生正文SHA、11+6项、逐字证据与偏移。
- `local-editor18-v1/bodies.actual18.candidate.jsonl` SHA256 `a8b3d125a6bb86b4c5692820051f8978ddad894997caca53bffbe9d402579371`。本审稿者随后作为编辑，18篇原/新/连续操作SHA/完整字符与unified diff均保留；自然问题逐字不变。明确是合成局部修改版本，不假称Qwen原输出。不自批其内容或新配对。
- `summary.actual50.json` SHA256 `fdc48a5435ef898201a6dcbd394b8ab2d62dbc1df7fae99bcbee8cbc394f8e29`。
- `artifact-index.json` SHA256 `1d1231eebbca58eea1b343223257acaf6c07cd59283b057187956f24b4da51ca`。

实际执行CPU命令：`python scripts/review_writing_v10_501550.py`、`python scripts/review_writing_v10_501550_notes.py`、`python scripts/edit_writing_v10_501550_candidates.py`、`python scripts/finalize_writing_v10_501550.py`。逐个source文件SHA、原job/raw逐行匹配、规范jobSHA、实际EOS且未触cap、源query文件及逐行父绑定、原/衍生正文与实际proposed messages全部核对。50份引句实际偏移核验；18套操作从原始全文重放、完整字符diff反向拼回、unified diff、问题不变SHA均验证；原50+改18的实际query/body六标签与640封存名字均零。只对名字表作程序检查，没有读取封存题正文。

## 状态

原50有限全文联合独审已完成；18修改版本待非编辑者独立全文与题文复核。零新增父、未改冻结源、`training_ready=false`、`deployment=false`。Go最终encoder、单段编码边界、全局去重、split/曝光/预算和正式学生多能力验收均未据此通过。教师EOS不是学生停止或语义认证，AI代理审稿不是专家认证。本任务无GPU、无模型加载、无训练、无部署或提交；未改训练/推理路径，因此未重复Go全量检查。
