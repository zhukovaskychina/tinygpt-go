# native24中9份minor的局部编辑候选

日期：2026-12-04，Asia/Shanghai。问题：已独审native24中9份有具体物理、时序、指代或动作缺口，需要新候选及完整diff，不能把修后内容追认为原teacher通过，也不能自编自批。

来源：`body-batch-v8/native24-independent-review-v1/bodies.reviewed-candidate.jsonl` SHA `fc6205c97251586cb2aa2462fc04704b422e90197a0cccbe1d4edfe9961adeaf`，原独审receipt SHA `474099f757b3c2114a59c4c73a1213f2a380e3175b8f050caf43a91fc5599a60`。原24 teacher thought/raw/EOS以及原15accept未改。9份原/新去空白字符3356→3372，16个有据局部操作，父ID/grade/genre/scope原样保留，原作增量0。

处理：0010区分当前窗台水仙和当年路边水仙，糖纸统一为太奶奶赠后珍藏；0076玻璃改已有护页，模糊年记不当确定年份；0164合本后看页改翻开；0053夜缝衣省料/棉线变长改普通缝补动作；0068油进布缝改洗净，水痕改已有夹菜落汤场景，蒸气从碗口升起；0077裂竹竿由爸爸更换，支撑稳定由连接处和支腿处理，不再压纸治支腿晃动；0152只补“我小时候”明确既有两人关系，不声称找回原含混句唯一原意；0006用检索页/音序页码/词条代替书脊字母与词专属号码，不编具体页码和释义；0177分橘红倒影与深蓝水色。比喻保留，未改题材，新增必要动作明确标局部合成修订而非原稿本来正确。

新目录 `data/balanced-writing-v1/body-batch-v8/native9-local-editor-v1/`。候选SHA `1a2165b3b4bb07f30cab51ffcff7f445327593c5115ca6a5b6fa82ab3d4f0842`，完整原/新正文与逐字符diff SHA `a9c73911021703f2c520298b809675c19aad2a1951df1786d3811894359abad1`，manifest SHA `d9a4e37be802c04293697b329341014b66558c71708ead6bd03e5cd79482c1cf`。15原accept不变索引SHA `382163dfd474d48d217809e02b5ffd90a953f47a89ec95c0f0efba89abf18dd4`。明确新的body_raw是编辑稿，不是teacher原始raw；原始thought/raw/receipt保持原SHA。

验证：16处before均在源稿唯一找到并逐步重放；body exact-final/flatten双SHA核验；实际完整字符diff及raw/规范化unified diff从source↔new计算，不信自报。作者又全文回读9份实际新稿，检查变更后后文状态，但这不是独立批准。六marker/640名字0，数据脚本拒覆盖。没有修改主代码/生产推理路径，因此不另跑Go或历史模型。

状态：9份已提交root独立全文复核。root随后消息明确已逐篇读原文、新文和全部16操作，内容可接受，独审SHA receipt当时仍在写；本地候选维持body_review_pass=false/independent_review_pass=false，不以消息或作者自查冒充已归档回执。正式可训门未过，9修文不是9新原作。未GPU、未训练、未部署；只进入后续真实24父query候选编写，不擅扩176。
