# Qwen3原生thinking作文24篇显式final独立审稿

日期：2026-12-04，Asia/Shanghai。问题：原v8 200卡仅实际生成分层24篇，需按真实内容独立全文复核，不能把teacher EOS、复杂词句或任务卡逐字遵循当作文质量认证。

输入实物：`out/balanced-course-training-20261203/teacher-service-v3-native-control/next-control-inputs/0005_writing_v8_stratified24_thinking.jobs.jsonl` SHA `f17cb50cb5c9bbf6e408ff0b5e7ff7b6f30697b7b96c9ba537aca55b9f3a55a4`；原始raw SHA `f0b6a1a9dfc0f851700f1c60eec3f08567c67e83e5156d8ff6e0c685a77d1f77`；显式final衍生SHA `197e8d788abb65c28b4db1d143eb26e1a47821410992d6785a0f975d1e05674c`。后两文件在该v3服务目录 `completed-controls-4to6/` 下同名raw及raw.explicit-finals。原v8 200任务SHA `886426f2edcbe0f41508c465d35089eaeaeca9c57199f9422cab313e02a0b00c`，scope-v2仍 `9fbeccce33262ae92f87df5ef3b236273182e68afa85d0b220d457e56ffb32fd`。

essay_scale AI逐篇完整读24个实际prompt和显式final（9090原字符），不读root先8篇主观判断。独立于Qwen3正文生成者，曾编制原卡，不称人类、专家或盲审。仅审核明确think-close后的最终正文，未把它命名为原始raw；原thought、生成token IDs、EOS原样保留。24个jobSHA/inputSHA/父raw receipt SHA、原200对应任务system/prompt/metadata、显式think-close到EOS无内容修补的提取均实核。24 EOS实际token151645；自然段被教师合同允许，学生Go单段编码与停止另待验收。

最终正文15accept、9minor、0reject。各体裁accept/minor：写人3/3、写景4/2、状物3/3、记叙5/1；G4/5/6分别6/2、3/5、6/2。15篇均完整叙事/描写scope，非片段；通过正文5591去空白字符，其中2篇<300字符，不宣称全是长作文。自然query尚未独审，split/全库情节独立性/编码/综合课程仍pending，正式ready0；15正文不直接增加既有6000独立train通过数。

9minor逐字证据与11rubric单独入回执，主要是0010水仙同株过去/现在与糖纸来历含混；0076护页与突然玻璃载体、197X笔记表达含混；0164合本后仍对页；0053夜缝衣省布与挑线多半寸无依据机制；0068把油渍蹭进布缝；0077压画纸无法说明支腿稳定；0152爸爸小时候偷吃他办公桌零食指代；0006指书脊字母说查词身份证号的方法含混；0177橘红灯光与深蓝倒影对象未分清。不靠元数据、未知物种或缺少每一步操作来机械拒文学描写。部分成品偏离原卡细节，final_query须按实际正文重定，不假称原任务每项均遵循。

方法修正：0198初步进度曾列reject，理由把创作适用六年级当作叙述者当前六年级。coordinator指出后再读实际完整prompt/final，正文只说去年三岁，没有当前六年级/12岁，因此该年龄矛盾推断不成立。复合柄、断后胶带留存文具盒与此前清洗习惯可为真实可发生的物件/回顾，不为了维持旧reject数另找问题；最终accept。正式回执冻结前已修正，原14/9/1仅为未冻结进度，authored-decisions保留前后及理由，不假称盲审或删去更正历史。来源读写年级不等于人物年龄，此规则写入每行grade_basis。

花期疑点补查[RHS紫藤资料](https://www.rhs.org.uk/plants/wisteria)：紫藤除春花还可偶发夏花，单凭紫藤与其他花木同现便说绝对不可能不稳。此只约束审稿推断，不证明该虚构花园实地存在或提供通用物候金标；相应稿按合成写景保留。其他拟人、声音比喻和合理动作省略不当物理事实错误。

新冻结输出：`data/balanced-writing-v1/body-batch-v8/native24-independent-review-v1/reviews.jsonl` SHA `474099f757b3c2114a59c4c73a1213f2a380e3175b8f050caf43a91fc5599a60`；显式final/单段衍生候选SHA `fc6205c97251586cb2aa2462fc04704b422e90197a0cccbe1d4edfe9961adeaf`（明确不是raw）；完整性审计SHA `564da63cef2bb530ac8c449a54592dfad42bf7f5160b5110ddb4978c7564c389`；summary SHA `a6e394d7b73fd9e76b361cb970eefa7b2e638449f16322b6e7951669f4e54d70`。0198全prompt/final/新回执单列JSON SHA `6b83caf620c9cdfb2f2532a531ef02da9e026abbb36b05ec5121915a854fc29d`。每条实际缺陷引文验证存在，body SHA同时报exact explicit-final与flattened值；全prompt/final六任务标签和640留出名字全位置0。

复现核验脚本 `freeze_actual_review.py` 拒覆盖输出，所有程序门只核证据不自动生成语义通过。源/产物复读通过；没有修改任何正文，没有调用GPU或扩跑剩176，没有训练/部署/修改生产路径。T0旧题与本组T0.6/thinking及不同题均有多变量变化，结果不能作单因素因果或模型优越结论。状态：24独立全文复核完成；9处局部修订建议待另行具体编辑及独审，后续自然query和课程门未完成。
