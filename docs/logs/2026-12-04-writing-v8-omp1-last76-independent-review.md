# 2026-12-04：v8 OMP1 后76篇原稿全文审阅与独立待审编辑

日期：2026-12-04，Asia/Shanghai。

问题：真实教师批次152篇全部EOS、机械校验通过，只说明输出完整可读，不能证明正文质量。分工中本代理仅审序号77–152的76篇；本阶段未读另一代理负责的前76篇，也未运行GPU或学生模型。

根因：已定位的局部问题包括标题/引号、人物人称、物件前后状态、时间与日程，以及少数未经支持的知识描写。10篇的核心任务或因果链需重整。不能用统一EOS或比喻的字面解释代替内容审查。

处理：逐篇完整阅读实际system、独有prompt和原始正文。共同尾部逐字确认后共用阅读，不丢弃每篇特有事实约束。每篇保留完整job/raw/body、父ID、原grade/genre、正文SHA、11项rubric、逐字证据及偏移。目标年级与主人公年龄分开；不按字数降低grade，不认证其为高年级长篇；自然段是本次教师合同明确允许的输出，学生单段编码仍为另一门。

输入：

- `data/balanced-writing-v1/body-batch-v8/qwen35-omp1-152-review-input-v1/last76.full-review.input.jsonl`，SHA256 `228bbe33b502837b35fc1e1205a4ce8e525772aa17017065085c759ec70a8c28`。
- source jobs SHA256 `18a6ebd436274e8b100b220244918e18cb4c918f1f043fbaceb4769b0e2c8229`，source raw SHA256 `bb4a554ac8464000f8bfc42958deca4a458b8d06c034ed15d12eb03fd2ab50cb`；实际文件路径与逐行绑定见输出 `input-binding.json`。所有76条实际job、raw、正文与其描述符一致；EOS且未触cap仅单列为停止证据。

## 原稿结果

实际全文审阅76篇、43,010个原始正文字符：16 accept、50 minor、10 rewrite_quarantine。grade5共18、grade6共58；写景18、状物12、写人14、记叙32。

5条minor仅正文格式：序82、102、103、130、140；其余有具体局部内容/语言问题。14份编辑明确记录删除独立标题，不把删后的格式算作原稿通过。

重写/隔离job尾号：0170、0140、0168、0138、0162、0123、0075、0081、0192、0096。逐条证据在全文receipt；例如0162同一协商将周日和周六下午混成一方案，0096先称明信片比父亲晚两天、正文父亲刚回家已从抽屉取卡、结尾又说提前抵达。0140是选择录音与原任务不符，正文偏爱首次录音的情绪本身并非物理错误，可另立自然问法再审，不能静默改题后宣称原任务通过。

文学比喻、普通合理省略没有一刀否决。79地理位置另核[NASA原始文章](https://science.nasa.gov/earth/earth-observatory/introduction-to-the-large-scale-biosphere-atmosphere-experiment-in-amazonia/)，其亚马逊河、周围雨林及近赤道叙述支持南美洲北部/赤道附近的粗范围。150诗篇末句问题有[中国宋庆龄基金会发布页](https://www.sclf.org/mjsd/202101/t20210118_19667.htm)搜索摘录支持；直接页面访问不可用，证据文件诚实区分摘录与全文访问。该篇实际任务还要求原创虚构片段，编辑候选据此显式另写家庭小诗，没有将真实诗名伪装成原创。

## 编辑身份和独立批准分开

本代理随后为50条minor制作独立目录的候选，保留完整原文、新文、逐字符diff、逐项实际替换、原body SHA与父ID。候选均 `independent_approval=null`、`training_ready=false`、`deployment=false`，不能由本编辑自批。没有给10条隔离稿补写后冒充小修，也没有增加父作品数量。

`editor-candidates-v1`保留；编辑者通读候选时发现121打结过程措辞的先后、144新增对话的嵌套引号/主语问题，另存v2，不覆盖v1。其他审阅者须检查v2完整原/新正文、实际job与diff。本目录始终50条，新增父数0。

## 证据与验证

输出目录：`data/balanced-writing-v1/body-batch-v8/qwen35-omp1-last76-independent-v1/`。

- `reviews.actual76.jsonl` SHA256 `ba202de196e38893240b259dcdd031216e52c44f6ee2eec535599149dbd28903`。
- `summary.actual76.json` SHA256 `7cf621a41bf60255013e93c52ec5244f10e2561cf18bf2765c32626a388d8602`。
- `editor-candidates-v2/bodies.actual50.candidate.jsonl` SHA256 `ac66386048e0b660fc6b9906fe1250ba1cb9bf539ccea2e169f6fcd61c82c21f`。
- `artifact-sha256.json` SHA256 `91fcd1e72bcb2d2fda6c0c1495c180e706c6d28bbdd9eb10b46f5aeeaa1e554e`。

CPU实质校验：输入/source bytes SHA不变；全部76完整输入逐对象一致；序号77–152无漏无重复；全部11rubric键/布尔及逐字证据offset检查通过；50条编辑逐项操作可重放，逐字符diff能重建最终新文；全部候选无自批、无新增父。工具脚本是 `scripts/review_writing_v8_last76.py` 和 `scripts/edit_writing_v8_last76_candidates.py`。未改训练/推理路径，本阶段未重复Go/GPU数值测试。

状态：原76篇有限范围全文审阅完成；50新编辑候选等待另一审阅者全文复核，10隔离稿不进入本批正式清单。不是专家认证，不是学生模型能力分数；学生自然query、最终编码/词表/停止、综合预算与正式课程门另行验收。本阶段没有训练或部署。
