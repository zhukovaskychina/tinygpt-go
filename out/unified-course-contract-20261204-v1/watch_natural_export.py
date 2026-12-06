"""After natural collection, repeat common export and actual training-reader check."""
from datetime import datetime
import json,subprocess,sys,time,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parent;REPO=ROOT.parents[1];sys.path.insert(0,str(REPO/'scripts'))
from course_row_contract import sha
def now():return datetime.now().astimezone().isoformat(timespec='seconds')
def save(value):
    p=ROOT/'natural-unification-status.json';temp=p.with_suffix('.tmp');temp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');temp.replace(p)
def run(command,name):
    with (ROOT/(name+'.stdout.log')).open('x',encoding='utf-8') as out,(ROOT/(name+'.stderr.log')).open('x',encoding='utf-8') as err:
        result=subprocess.run(command,stdout=out,stderr=err)
    if result.returncode:raise RuntimeError(name+' failed, exit='+str(result.returncode))
def main():
    started=now();save({'status':'waiting_for_natural_collection','started_at':started});deadline=time.monotonic()+12*3600
    status_path=REPO/'out/gpu2-natural-dialogue-6000-20261204-v1/collection-status.json'
    while time.monotonic()<deadline:
        state=json.loads(status_path.read_text(encoding='utf-8'))
        if state['status']=='failed':raise RuntimeError('natural collection failed: '+state.get('error','unknown'))
        if state['status']=='complete':break
        print(now()+' waiting_for_natural_collection',flush=True);time.sleep(30)
    else:raise TimeoutError('natural conversion wait exceeded twelve hours')
    path=Path(state['local_candidates']);config=json.loads((ROOT/'sources.completed.v2.json').read_text(encoding='utf-8'))
    config['sources'].append({'path':str(path.resolve()),'sha256':sha(path),'pool':'dialogue','format':'dialogue','replay_class':'new'})
    cfg=ROOT/'sources.with-natural.json'
    with cfg.open('x',encoding='utf-8') as f:f.write(json.dumps(config,ensure_ascii=False,indent=2)+'\n')
    save({'status':'exporting','started_at':started,'updated_at':now()})
    exported=ROOT/'export-with-natural'
    run([sys.executable,'-B',str(REPO/'scripts/export_course_contract.py'),'--sources',str(cfg),'--out',str(exported)],'natural-unified-export')
    save({'status':'checking_real_training_reader','started_at':started,'updated_at':now()})
    checked=ROOT/'training-reader-with-natural'
    run([sys.executable,'-B',str(ROOT/'verify_training_reader.py'),'--export',str(exported),'--out',str(checked)],'natural-training-reader')
    manifest=json.loads((exported/'manifest.json').read_text(encoding='utf-8'));verified=json.loads((checked/'verification.json').read_text(encoding='utf-8'))
    if manifest['rejections']:raise RuntimeError('uniform export contains rejected rows; inspect the preserved report')
    report={'status':'complete','started_at':started,'finished_at':now(),'exported_rows':manifest['exported_rows'],'counts':manifest['counts'],'manifest':str((exported/'manifest.json').resolve()),'actual_training_encoder_checked':verified['actual_training_encoder_checked'],'actual_trainer_plan_only_exit_code':verified['actual_trainer_plan_only_exit_code'],'max_actual_inputs':verified['max_actual_inputs'],'formal_training_gate_opened':False,'student_training_started':False}
    save(report);print(json.dumps(report,ensure_ascii=False),flush=True)
    log=REPO/'docs/logs/2026-12-04-unified-natural-data-completion.md'
    with log.open('x',encoding='utf-8') as f:f.write('# 自然对话统一合同及训练读取完成\n\n日期：2026-12-04。\n\n问题：后续蒸馏必须同一无标签数据合同并可由训练器读取。处理：自然对话完成下载后按共享导出器重导全源，再用真实encoder及trainer --plan-only全量验证。原始文件未覆盖，未执行学生训练。\n\n证据：\n\n```json\n'+json.dumps(report,ensure_ascii=False,indent=2)+'\n```\n\n状态：数据格式与读取检查完成；最终内容质量、源父分区、正式联合词表及训练准入不由此通过。\n')
if __name__=='__main__':
    try:main()
    except BaseException as e:save({'status':'failed','finished_at':now(),'error':str(e)});print(traceback.format_exc(),flush=True);raise
