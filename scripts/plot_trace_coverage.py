"""Plot completed, paired measurements only; no model calls or score changes."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties

ROOT=Path('out/reasoning-expansion/trace-coverage-v1')
font=Path('C:/Windows/Fonts/msyh.ttc')
if font.exists():
    plt.rcParams['font.family']=FontProperties(fname=str(font)).get_name()
plt.rcParams['axes.unicode_minus']=False
fig,axes=plt.subplots(1,2,figsize=(12,4.7),layout='constrained')
colors={'small':'#218565','wide':'#2469ae'}
labels={'small':'96题训练','wide':'768题训练'}
records=[]
baseline=json.loads((ROOT/'baseline/dev.verified.paired.json').read_text(encoding='utf-8-sig'))
rate=lambda pair:100*pair[0]/pair[1]
for arm in ('small','wide'):
    points=[]
    for dev_path in sorted((ROOT/arm/'information-proof-s42').glob('step*.dev.paired.json')):
        step=int(dev_path.name[4:10]);train_path=dev_path.with_name(dev_path.name.replace('.dev.', '.train.'))
        train=json.loads(train_path.read_text(encoding='utf-8-sig'));dev=json.loads(dev_path.read_text(encoding='utf-8-sig'))
        if train['arm']!=arm or dev['arm']!=arm or train['accuracy'][1]!=(96 if arm=='small' else 768) or dev['accuracy'][1]!=384:
            raise ValueError('paired source/denominator mismatch')
        points.append({'step':step,'train':train,'dev':dev})
        records.append({'arm':arm,'step':step,'train':str(train_path),'dev':str(dev_path),'train_accuracy':train['accuracy'],'dev_accuracy':dev['accuracy'],'dev_fact':dev['trace']['fact'],'dev_joint':dev['trace']['all_fields_and_answer'],'dev_triples':dev['same_query_different_facts_all_correct'],'dev_parents':dev['complete_parent_cohorts']})
    if not points:continue
    x=[p['step'] for p in points]
    axes[0].plot(x,[rate(p['train']['accuracy']) for p in points],'o--',color=colors[arm],alpha=.65,label=labels[arm]+'：训练')
    axes[0].plot([0]+x,[rate(baseline['accuracy'])]+[rate(p['dev']['accuracy']) for p in points],'o-',color=colors[arm],label=labels[arm]+'：共同开发')
    for key,style,desc in (('fact','o-','事实准确'),('all_fields_and_answer','s:','全部字段且答案准确')):
        axes[1].plot([0]+x,[rate(baseline['trace'][key])]+[rate(p['dev']['trace'][key]) for p in points],style,color=colors[arm],label=labels[arm]+'：'+desc)
for ax in axes:
    ax.set(ylim=(-2,102),xlabel='本阶段更新步数',ylabel='严格自由生成正确率（%）')
    ax.grid(alpha=.2);ax.set_xticks([0,500,1000,1500]);ax.legend(fontsize=8,loc='upper left')
axes[0].set_title('训练拟合与新场景作答')
axes[1].set_title('共同开发：事实读取与完整步骤')
fig.suptitle('一步信息任务：场景覆盖对照（只绘已完成测量）',fontsize=13)
fig.supxlabel('开发384题相同；训练分母96/768不同。曲线连线仅帮助阅读；新留出未测，不能据汇总分数宣布推理达标。',fontsize=9)
for extension in ('png','svg'):fig.savefig(ROOT/f'learning-curves.{extension}',dpi=150)
(ROOT/'learning-curves.json').write_text(json.dumps({'baseline':str(ROOT/'baseline/dev.verified.paired.json'),'measurements':records},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('paired measurements:',len(records))
