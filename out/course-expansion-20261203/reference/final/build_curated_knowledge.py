"""Small authored fact ledger, separate from the large sourced science corpus."""
import hashlib
import json
from pathlib import Path

# Each line is one actual fact/application, not a random name substitution.
# Wording is authored here; ordinary language examples admit other valid answers.
CARDS = '''
language|1|表示一个陈述句说完了，句末常用什么标点？|句号，写作“。”。
language|1|一个句子是在提问，句末通常用什么标点？|问号，写作“？”。
language|2|表示强烈感情的句子，句末常用什么标点？|感叹号，写作“！”。
language|2|句子中间需要一般性的停顿，常用什么标点？|逗号，写作“，”。
language|3|并列的词语之间需要短暂停顿，常用什么标点？|顿号，写作“、”。
language|3|引用人物说的话，常用什么符号把原话括起来？|引号，例如“……”。
language|3|书、文章或诗歌的名称外面，常用什么符号？|书名号，例如《静夜思》。
language|4|表示说话没有说完或列举没有列完，可以用什么标点？|省略号，中文常写作“……”。
language|2|阅读一段话时，怎样找出它主要写了什么？|先看每句话讲什么，再找共同围绕的人、事或意思，用自己的话概括。
language|3|概括一篇文章，能直接照抄整篇吗？|不能。概括要保留主要内容，省去次要细节，做到简明准确。
language|3|修改病句时，应该注意保留什么？|保留原句的基本意思，再改正用词、搭配或语序等问题。
language|4|缩句时，通常要保留什么？|保留句子的主要成分和基本意思，删去不必要的修饰。
language|4|扩句时，可以补充哪些内容？|可以补充时间、地点、样子或动作细节，使意思更具体，同时保持原意。
language|4|什么是比喻？|把一种事物比作另一种有相似特点的事物，帮助读者理解或想象。
language|4|什么是拟人？|把事物当作人来写，赋予它人的动作、感情或语言等特点。
language|5|什么是排比？|把结构相近、意思相关的几个词组或句子连起来表达，增强语势。
language|5|写记叙文时，为什么要交代事情的经过？|经过能让读者明白事情怎样发生、怎样发展，也能表现人物的行动与变化。
language|5|写人物时，除了写外貌，还可以写什么？|可以写动作、语言、神态和心理，用具体事情表现人物特点。
language|6|写完作文后，检查哪些地方有助于减少重复？|检查相邻句子和段落是否反复表达同一个意思，合并或删去没有新信息的部分。
language|6|阅读文章时，怎样区分事实和观点？|事实是可以核实的事情，观点是作者的看法或评价；应结合句子内容判断。
character|1|“人”字有几画？|两画。
character|1|“口”字有几画？|三画。
character|1|“木”字有几画？|四画。
character|1|“日”字有几画？|四画。
character|2|“河”字的部首是什么？|三点水，写作“氵”。
character|2|“林”字由哪两个相同的字组成？|由两个“木”字组成。
character|2|“明”字的左右两部分分别是什么？|左边是“日”，右边是“月”。
character|2|“休”字的右边是什么字？|“木”字。
word|2|“大”的反义词通常是什么？|小。
word|2|“高”的反义词通常是什么？|低。
word|2|“早”的反义词通常是什么？|晚。
word|2|“远”的反义词通常是什么？|近。
word|3|形容态度时，“认真”的反义词可以是什么？|可以是“马虎”或“粗心”。
word|3|形容心情时，“高兴”的近义词可以是什么？|可以是“开心”或“快乐”，具体用法要结合语境。
word|3|形容天气时，“寒冷”的反义词可以是什么？|可以是“炎热”，要结合具体句子使用。
word|3|形容速度时，“迅速”的近义词可以是什么？|可以是“快速”。
pinyin|1|普通话通常所说的四声依次是什么？|第一声阴平、第二声阳平、第三声上声、第四声去声。
pinyin|2|轻声音节通常标声调符号吗？|通常不标声调符号。
pinyin|2|“银行”中的“行”读什么？|读háng。
pinyin|2|“行走”中的“行”读什么？|读xíng。
pinyin|2|“音乐”中的“乐”读什么？|读yuè。
pinyin|2|“快乐”中的“乐”读什么？|读lè。
pinyin|3|“重量”中的“重”读什么？|读zhòng。
pinyin|3|“重新”中的“重”读什么？|读chóng。
geography|2|面对北方站立，右手边是什么方向？|东方。
geography|2|面对北方站立，左手边是什么方向？|西方。
geography|2|面对东方站立，左手边是什么方向？|北方。
geography|2|面对东方站立，右手边是什么方向？|南方。
geography|2|面对南方站立，右手边是什么方向？|西方。
geography|2|面对西方站立，左手边是什么方向？|南方。
geography|3|地图上的图例有什么作用？|说明地图中符号和颜色代表什么，帮助读懂地图。
geography|3|读地图时，怎样确定方向比较可靠？|先查看指向标或地图的方向说明；没有特别说明时才使用通常的方向约定。
geography|3|中国的首都是哪里？|北京。
geography|3|浙江省的省会是哪里？|杭州。
geography|3|江苏省的省会是哪里？|南京。
geography|3|四川省的省会是哪里？|成都。
geography|3|广东省的省会是哪里？|广州。
geography|3|湖北省的省会是哪里？|武汉。
geography|4|地球的形状接近什么？|接近球体，并不是一个完全规则的正球体。
geography|4|地球表面的海洋和陆地，哪一种面积更大？|海洋面积更大。
space|3|地球自转与日夜交替有什么关系？|地球自转使一个地方交替朝向和背向太阳，形成昼夜交替。
space|3|地球绕着哪颗恒星公转？|太阳。
space|3|月球是地球的什么？|天然卫星。
space|3|太阳本身会发光吗？|会，太阳是一颗能自身发光的恒星。
space|4|我们看见的月光主要来自哪里？|来自月球反射的太阳光。
space|5|为什么一年中会有四季变化？|地轴倾斜，加上地球绕太阳公转，使不同季节获得的日照角度和时长发生变化。
space|5|南北半球的季节通常相同吗？|通常相反，例如北半球夏季时，南半球是冬季。
space|5|月相变化主要由地球的影子遮住月球造成吗？|不是。主要是我们看到的月球被太阳照亮的部分随相对位置变化而不同。
water|3|水从液态变成水蒸气的过程叫什么？|蒸发。
water|3|水蒸气遇冷变成小水滴的过程叫什么？|凝结，也叫液化。
water|3|雨、雪等从云中落到地面的过程统称什么？|降水。
water|3|蒸发一定要把水烧开才发生吗？|不一定。水在没有沸腾时也能从表面蒸发。
water|4|水循环中的水会在海洋、陆地和大气之间转移吗？|会，水通过蒸发、凝结、降水、径流等过程转移。
water|4|地面上的水沿地表流向河流或湖泊，属于什么过程？|地表径流。
water|4|水渗入土壤和岩石空隙的过程叫什么？|下渗。
water|5|水循环中的水只有液态这一种形态吗？|不是。水可以以固态、液态和气态参与水循环。
information|3|在电脑上删除重要文件前，应该先做什么？|先确认文件用途，并为需要保留的内容做好备份。
information|3|为什么不能把登录密码随便告诉陌生人？|密码保护账号，随便透露可能使别人擅自使用账号。
information|4|网上一条消息转发很多，就一定真实吗？|不一定。应核对来源、证据和发布时间，必要时查找可靠来源确认。
information|4|搜索资料时，为什么要记录来源？|便于核实内容，也便于正确注明资料来自哪里。
information|4|复制别人文章中的原话时，要注意什么？|分清引用与自己的话，准确引用并注明来源，遵守使用要求。
information|5|为什么保存文件时要使用清楚的文件名？|便于以后查找和区分版本，减少误用或覆盖文件。
information|5|遇到不认识的词，怎样避免凭感觉乱猜？|结合上下文提出初步理解，再查字典或可靠资料核实。
information|6|比较两个说法时，为什么要看它们的条件？|同一句结论在不同条件下可能不适用，比较条件能避免断章取义。
'''.strip()

SOURCES={
 'space':['https://spaceplace.nasa.gov/seasons/en/','https://www.nasa.gov/learning-resources/for-kids-and-students/what-is-earth/'],
 'water':['https://www.noaa.gov/education/resource-collections/freshwater/water-cycle','https://www.usgs.gov/water-science-school/science/evaporation-and-water-cycle'],
 'pinyin':['https://www.moe.gov.cn/ewebeditor/uploadfile/2015/01/13/20150113091717604.pdf'],
}


def build(out=Path('data/curated-knowledge-v1')):
    if out.exists():raise FileExistsError(out)
    rows=[];eval_rows=[]
    for line in CARDS.splitlines():
        topic,grade,question,answer=line.split('|')
        fact_id='authored-'+hashlib.sha256(question.encode()).hexdigest()[:20]
        row={'id':fact_id,'document_id':fact_id,'capability':'knowledge','subject':'knowledge','category':'authored_basic_knowledge',
             'topic':topic,'grade':int(grade),'source_type':'authored_fact_or_language_example',
             'references':SOURCES.get(topic,[]),'quality_status':'authored_and_content_reviewed_in_this_task; not_expert_certified',
             'split':'train','messages':[{'role':'user','content':question},{'role':'assistant','content':answer}]}
        rows.append(row)
        e=dict(row,id=fact_id+'-memory',split='opened-dev',evaluation_kind='seen_fact_new_instruction_memory')
        e['messages']=[{'role':'user','content':'请简要回答这个问题：'+question},{'role':'assistant','content':answer}]
        eval_rows.append(e)
    assert len({r['document_id'] for r in rows})==len(rows)
    out.mkdir(parents=True)
    for filename,values in [('train.jsonl',rows),('eval.memory.jsonl',eval_rows)]:
        (out/filename).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in values),encoding='utf-8',newline='\n')
    manifest={'facts':len(rows),'rows':len(rows),'content_tokens':sum(len(m['content']) for r in rows for m in r['messages']),
              'training_performed':False,'training_ready':False,'scope':'Authored supplemental knowledge across language/geography/science/information literacy. Not a complete textbook or proof of learned knowledge.',
              'evaluation':'All facts are trained; new instruction is memory/format, not unseen knowledge.',
              'files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir()}}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return manifest


if __name__=='__main__':print(json.dumps(build(),ensure_ascii=False,indent=2))
