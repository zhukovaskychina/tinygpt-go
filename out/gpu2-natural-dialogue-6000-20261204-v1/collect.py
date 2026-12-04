"""Local background collection of this run only, using existing SSH public key."""
from datetime import datetime
import hashlib,json,tarfile,time,traceback
from pathlib import Path
import paramiko
ROOT=Path(__file__).resolve().parent
REMOTE='/root/autodl-tmp/gpu2-natural-dialogue-6000-20261204-v1'
def now():return datetime.now().astimezone().isoformat(timespec='seconds')
def save(data):
    p=ROOT/'collection-status.json';temp=p.with_suffix('.tmp');temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');temp.replace(p)
def main():
    started=now();deadline=time.monotonic()+8*3600;errors=0;completion_seen=None
    save({'status':'waiting','started_at':started});print('collector_started_at='+started,flush=True)
    while time.monotonic()<deadline:
        client=paramiko.SSHClient();client.load_host_keys(str(Path.home()/'.ssh/known_hosts'));client.set_missing_host_key_policy(paramiko.RejectPolicy())
        try:
            client.connect('connect.cqa1.seetacloud.com',port=32837,username='root',key_filename=str(Path.home()/'.ssh/tinygpt_gpu_ed25519'),allow_agent=False,look_for_keys=False,timeout=15,auth_timeout=15)
            sftp=client.open_sftp()
            with sftp.open(REMOTE+'/progress.json') as f:state=json.load(f)
            print(now()+' phase='+str(state.get('phase'))+' accepted='+json.dumps(state.get('accepted',{})),flush=True)
            errors=0
            if state['status'] in ('failed','stopped'):raise RuntimeError('remote generation '+state['status']+': '+str(state.get('error')))
            try:sftp.stat(REMOTE+'/result-manifest.json');ready=state['status']=='complete'
            except FileNotFoundError:ready=False
            if state['status']=='complete' and not ready:
                completion_seen=completion_seen or time.monotonic()
                if time.monotonic()-completion_seen>180:raise RuntimeError('finalization manifest missing after generation completion')
            if ready:
                command='set -eu; cd '+REMOTE+'; test ! -e result.tar.xz; tar -cJf result.tar.xz outputs source input-manifest.json progress.json result-manifest.json driver.log; sha256sum result.tar.xz'
                _,out,err=client.exec_command(command,timeout=180)
                result=out.read().decode();error=err.read().decode()
                if out.channel.recv_exit_status()!=0:raise RuntimeError('archive failed: '+error)
                expected=result.split()[0];temp=ROOT/'result.tar.xz.partial';archive=ROOT/'result.tar.xz'
                if archive.exists() or temp.exists():raise FileExistsError('preserve previous collection')
                sftp.get(REMOTE+'/result.tar.xz',str(temp))
                with temp.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
                if actual!=expected:raise ValueError('download SHA mismatch')
                temp.rename(archive);target=ROOT/'collected';target.mkdir(exist_ok=False)
                with tarfile.open(archive,'r:xz') as tar:tar.extractall(target,filter='data')
                final=json.loads((target/'result-manifest.json').read_text(encoding='utf-8'))
                with (target/'outputs/candidates.jsonl').open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
                if digest!=final['output_files']['candidates.jsonl']['sha256']:raise ValueError('collected candidate SHA mismatch')
                # Correct generic prototype metadata in a new derived artifact;
                # original GPU bytes and every model-visible message stay intact.
                normalized=target/'normalized';normalized.mkdir(exist_ok=False)
                original=target/'outputs/candidates.jsonl';derived=normalized/'candidates.jsonl';count=0
                with original.open(encoding='utf-8') as source,derived.open('x',encoding='utf-8') as destination:
                    for line in source:
                        row=json.loads(line)
                        if row['capability']!='dialogue':raise ValueError('unexpected natural-course capability')
                        row['subject']='chat';row['category']='natural-dialogue-'+row['metadata']['topic']
                        destination.write(json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n');count+=1
                with derived.open('rb') as f:derived_sha=hashlib.file_digest(f,'sha256').hexdigest()
                report={'status':'complete','started_at':started,'finished_at':now(),'archive_sha256':actual,'candidate_rows':sum(final['accepted'].values()),'counts':final['accepted'],'local_candidates':str(derived.resolve()),'normalized_candidate_sha256':derived_sha,'original_candidate_sha256':digest,'normalization':'subject/category metadata only; messages unchanged','student_training_started':False}
                if count!=report['candidate_rows']:raise ValueError('normalized candidate count mismatch')
                (normalized/'manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
                log=ROOT.parents[1]/'docs/logs/2026-12-04-natural-dialogue-6000-completion.md'
                with log.open('x',encoding='utf-8') as f:
                    f.write('# 自然对话 6000 目标批次完成\n\n日期：2026-12-04。\n\n问题：扩充更自然的普通多轮聊天。根因：旧记忆问答不能代替普通聊天。处理：教师自对话和自动机械检查，未做独立语义审稿。\n\n证据：\n\n```json\n'+json.dumps(report,ensure_ascii=False,indent=2)+'\n```\n\n状态：生成及下载完成；候选数量不代表达到目标数量或学生能力通过。未启动学生训练，最终词表编码和全局分区待统一执行。\n')
                save(report);print(json.dumps(report,ensure_ascii=False),flush=True);return
        except (OSError,paramiko.SSHException) as e:
            errors+=1;print(now()+' transient_connection_error='+str(e),flush=True)
            if errors>=5:raise
        finally:client.close()
        time.sleep(30)
    raise TimeoutError('collection wait exceeded eight hours; remote job left intact')
if __name__=='__main__':
    try:main()
    except BaseException as e:
        save({'status':'failed','finished_at':now(),'error':str(e)});print(traceback.format_exc(),flush=True);raise
