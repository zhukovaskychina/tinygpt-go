"""Plot measured train/dev and paired scores, never extrapolate missing points."""
import argparse
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt, font_manager


parser=argparse.ArgumentParser()
parser.add_argument('--root',default='out/reasoning-expansion/babi-v5-symbolic-step1')
args=parser.parse_args();root=Path(args.root)
font=Path('C:/Windows/Fonts/msyh.ttc')
if font.exists():
    font_manager.fontManager.addfont(str(font))
    plt.rcParams['font.family']=font_manager.FontProperties(fname=str(font)).get_name()
plt.rcParams['axes.unicode_minus']=False
fig,axes=plt.subplots(2,2,figsize=(11,7),sharey=True)
measured=[];running=False
for index,(task,title,baseline) in enumerate((('size','大小已知比较（二类）',50),('information','信息判断（三类）',100/3))):
    trial=root/(task+'-direct-s42')
    summary=json.loads((trial/'summary.json').read_text(encoding='utf-8-sig'))
    running=running or summary['status']=='running'
    for split,color in (('train','#B96A20'),('dev','#1675A9')):
        xs=[];ys=[];paired_x=[];paired_y=[]
        for snapshot in summary['snapshots']:
            score=snapshot[split];step=snapshot['step']
            xs.append(step);ys.append(100*score['correct']/score['total'])
            path=trial/f'step{step:06d}.{split}.paired.json'
            if path.exists():
                paired=json.loads(path.read_text(encoding='utf-8-sig'))
                numerator,denominator=paired['same_query_different_facts_all_correct']
                paired_x.append(step);paired_y.append(100*numerator/denominator)
                measured.append(dict(task=task,split=split,step=step,accuracy=[score['correct'],score['total']],same_query_all_facts=[numerator,denominator]))
        label='训练' if split=='train' else '开发'
        axes[index,0].plot(xs,ys,'-o',color=color,label=label)
        axes[index,1].plot(paired_x,paired_y,'-o',color=color,label=label)
    axes[index,0].axhline(baseline,ls=':',color='#888',label='单标签基准')
    for col in (0,1):
        axis=axes[index,col];axis.set_ylim(-2,102);axis.grid(axis='y',alpha=.2)
        axis.set_title(title+'：'+('单题正确率' if col==0 else '同问换事实组全对率'))
        axis.set_xlabel('Adam更新数');axis.set_ylabel('%');axis.legend(fontsize=9)
fig.suptitle('配对事实课程：实测学习曲线'+('（进行中）' if running else ''),fontsize=15)
fig.text(.5,.008,'右列要求大小两种事实、信息三种事实下同一问题全部答对；两任务配对组大小不同，不合并计分。',ha='center',fontsize=9)
fig.tight_layout(rect=(0,.035,1,.95))
fig.savefig(root/'learning-curves.png',dpi=150);fig.savefig(root/'learning-curves.svg')
(root/'learning-curves.json').write_text(json.dumps(measured,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(f'Plotted {len(measured)} measured split/checkpoint rows')
