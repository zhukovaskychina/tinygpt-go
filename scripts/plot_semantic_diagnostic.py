"""Plot already-audited step500 data; never runs or scores a model."""
import hashlib
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
import numpy as np

ROOT=Path('out/reasoning-expansion/semantic-contrast-v1')
source=ROOT/'information500-coarse-diagnostic.json'
raw=source.read_bytes()
if hashlib.sha256(raw).hexdigest()!='27254924d167be19ed4fdefd549b1f50d530e79f71ab9965ad5e05169f1eab57':raise ValueError('frozen diagnostic changed')
d=json.loads(raw)
refs=[d[k] for k in ('model','scorer','kernel','manifest')]
refs += [fold[k] for fold in d['folds'].values() for k in ('cases','native','paired')]
for ref in refs:
    if hashlib.sha256(Path(ref['path']).read_bytes()).hexdigest()!=ref['sha256']:raise ValueError('provenance changed')
keys=['in-inside','in-outside','or-inside','or-outside','not-inside','not-outside']
names=['明确地点\n查询相同','明确地点\n查询不同','两候选\n查询在内','两候选\n查询在外','排除地点\n查询相同','排除地点\n查询其他']
train=d['folds']['train']['slices'];dev=d['folds']['dev']['slices']
sampling=[train[k]['total']/train['all']['total']*100 for k in keys]
actual=[dev[k]['model_correct']/dev[k]['total']*100 for k in keys]
baseline=[dev[k]['baseline_correct']/dev[k]['total']*100 for k in keys]
plt.rcParams.update({'font.family':'Microsoft YaHei','axes.unicode_minus':False,'font.size':11,'svg.fonttype':'none'})
fig,axes=plt.subplots(1,2,figsize=(14,5.2),layout='constrained')
fig.suptitle('信息判断：总体分数会掩盖没有学会的比较（实际500步）',fontsize=17,fontweight='bold')
x=np.arange(6);w=.36
axes[0].bar(x-w/2,sampling,w,label='本轮按行采样',color='#577390')
axes[0].bar(x+w/2,[100/6]*6,w,label='条件后续：六组均匀（尚未训练）',color='#d4a056')
axes[0].set(title='关键相等/排除情形各仅占3.57%',ylabel='期望采样比例（%）',ylim=(0,40))
for i,v in enumerate(sampling):axes[0].text(i-w/2,v+.7,f'{v:.1f}',ha='center',fontsize=9)
axes[1].bar(x-w/2,actual,w,label='模型实际自由生成',color='#227b72')
axes[1].bar(x+w/2,baseline,w,label='离线粗规则（忽略地点匹配）',color='#b4b9c0')
axes[1].set(title='开发总体模型83.6%，粗规则85.0%',ylabel='各语义组正确率（%）',ylim=(0,115))
for i,v in enumerate(actual):axes[1].text(i-w/2,v+1.5,f'{v:.1f}',ha='center',fontsize=9)
for ax in axes:
    ax.set_xticks(x,names);ax.legend(loc='upper center',bbox_to_anchor=(.5,-.17),fontsize=10)
    ax.spines[['top','right']].set_visible(False);ax.set_axisbelow(True);ax.yaxis.grid(True,alpha=.18)
fig.text(.5,-.04,'公开开发诊断；不是盲测。输出与粗规则一致，不证明模型内部使用该规则。',ha='center',fontsize=11,color='#555555')
for ext in ('png','svg'):fig.savefig(ROOT/('cohort-diagnosis.'+ext),dpi=160,bbox_inches='tight',facecolor='white')
(ROOT/'cohort-diagnosis.json').write_text(json.dumps(dict(source_sha256=hashlib.sha256(raw).hexdigest(),model_sha256=d['model']['sha256'],groups=keys,current_sampling_percent=sampling,planned_sampling_percent=[100/6]*6,actual_step500_dev_percent=actual,offline_rule_percent=baseline),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(ROOT/'cohort-diagnosis.png')
