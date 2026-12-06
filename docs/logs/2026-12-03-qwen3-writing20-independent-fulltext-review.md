# Qwen3同题20篇正文独立全文复核

日期：2026-12-03。

问题：更换8B教师不等于质量提高。对新Qwen3 resident实际生成的原greedy20题，需先隔离旧裁决逐篇看实际system/prompt与完整正文，按scope-v2同一公平标准判断，不把自然分段、比喻或未写每一步判成科学错误；不当作学生能力评分。

处理：全部20题实际提示及正文逐篇全文审，先冻结独立初稿再打开旧7B裁决。独占out/balanced-course-training-20261203/qwen3-writing20-independent-review-v1。reviews.initial20.before-7b-contrast.jsonl保实际system/prompt、完整raw正文和原始换行、SHA、年级/体裁/scope、11项rubric与原文逐字引句偏移。初稿23:42:25+08:00冻结后才读历史裁决，不改初稿去贴旧结论。20篇都是有完整起止的短习作，不称全为长作文；按原grade不重分年级，长度仅记录不作质量代理。

独立结果：11接受、6轻修、3重写隔离。轻修0001明确种子袋对应记录的实际匹配、0004已装袋又拿衣的过渡、0008先听卡住位置再提示、0010菜谱逐项画记与购物清单合并总量区别、0017抽出底板去向、0019提带不能据此防压。重写0003反复把修订页给小美确认违背只确认一次、0006从开车持票后解说日期替换了出票前问使用日期的主过程、0016洗后盖上入箱与后段只检查盖子打开而非晾干相冲突，核心使用说明要重写。其余接受，包括5篇景物全过。0005两次练读有练习目的且已确认各人内容，0009确实删除具体重复信息，不再硬加必须全文展示最终稿；守卫/捉迷藏/魔法盒等比喻不按真实超能力判错，绳索另一端随船晃未声称脱离，不另造物理反例。虚构景点未名，不把其虚构票政策说成真实景点政策造假。

格式/停止：20份都自然换行且教师提示明确允许，单列newline_count和paragraphs，不算正文失败。20份finish_reason=eos、job与input双SHA逐题核过；这不证明Go学生按eos-or-newline已正确生成。学生单段编码适配需另作明确派生/质量门，raw不清洗。教师meta为23:35:18至23:35:55+08:00、PID555795/load1、native nonthinking，仅记录其真实身份而非能力保证。

证据：jobs SHA8b86909b7fccfd4a87d80d23080c7ed91ce8126d1d6983f2e196d3b6b57a9677；新raw561b5e535f22a227246be9eae623b369503b1fbe4ebe10d37a736f696a40a393；初稿reviews916c199f04bb4f7b2c99ff8aeae23b5342717a9c0239837a3ffd19cc0f23d967；scope-v2 SHA9fbeccce33262ae92f87df5ef3b236273182e68afa85d0b220d457e56ffb32fd。summary.initial20.json和notes.authored.before-7b-contrast.json保存计数与笔记；每条引句已assert是原文子串。

阶段2配对：初稿完成后读历史writing-plain20-v3-independent-review-v1，旧7B此前也是11接受6轻修3拒绝。新paired.with-prior7b-verdict20.jsonl将同job两raw与历史裁决对齐，旧20 input/job双SHA与当前提示完全匹配；旧接受与新接受有具体换位，不能只拿总数推哪个好。旧/新审稿作者不同，未谎称本任务对旧20再次做了同评审盲审。paired.summary.json保存转移表/SHA。这20题没有显示可直接使用作品数量增加，也不足以证明模型等效或更差；不是统计控制因果试验/学生六能力矩阵，不能机械套5pp学生退化门。

顺便复核参数式：实际tools/torch_gpt.py每层q/k/v/out四个D²、fc与proj各4D²，共12D²；两次LayerNorm各gamma/beta共4D；末层2D；token/head各VD；learned position CD。故12LD²+4LD+2D+2VD+CD在本架构正确，不推广教师。root下载的student-semantic-numeric-v1/tests.meta.json显示CPU24测试23:41:52至23:41:57+08:00退出0，source-sha256.json与本地trainer/helper/packer一致，tests.log实跑Torch参数count、独立loss/梯度、full/microbatch、完整提交停止。嵌套模拟无Torch的1skip是拒formal用例，不是实际数值项缺跑。本任务只读核证，未重复执行远端测试或修改模型。

状态：20新正文独审及配对归档完成，全部training_ready=false/deployment=false；未改变raw或旧裁决，没有正式训练、学生推理或生产部署，教师是否值得继续由主任务结合更多独立证据决定。
