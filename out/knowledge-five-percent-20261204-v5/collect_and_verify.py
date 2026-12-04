"""Current task only: follow the GPU run through collection and real preflight."""
import json,subprocess,sys,tarfile,time,traceback
from datetime import datetime,timezone,timedelta
from pathlib import Path
import paramiko
ROOT=Path(__file__).resolve().parent;REMOTE='/root/autodl-tmp/knowledge-five-percent-20261204-v5'
def now():return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec='seconds')
def connect():
    c=paramiko.SSHClient();c.load_host_keys(str(Path.home()/'.ssh/known_hosts'));c.set_missing_host_key_policy(paramiko.RejectPolicy());c.connect('connect.cqa1.seetacloud.com',port=32837,username='root',key_filename=str(Path.home()/'.ssh/tinygpt_gpu_ed25519'),timeout=15);return c
def execute(c,command):
    _,stdout,stderr=c.exec_command(command);status=stdout.channel.recv_exit_status();text=stdout.read().decode()+stderr.read().decode()
    if status:raise RuntimeError(str(status)+' '+text)
    return text
def main():
    meta={'started_at':now(),'status':'watching','stage':'generation','student_training_started':False,'deployment':False};client=None;last=None
    def save():
        meta['updated_at']=now();(ROOT/'pipeline.meta.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    save()
    try:
        failures=0
        while True:
            try:
                if client is None:client=connect()
                with client.open_sftp() as s:
                    with s.open(REMOTE+'/progress.json') as f:progress=json.load(f)
                failures=0
            except (OSError,EOFError,paramiko.SSHException):
                failures+=1
                if client:client.close()
                client=None
                if failures>=3:raise
                time.sleep(10);continue
            meta.update(remote_status=progress['status'],accepted_rows=progress['accepted_rows'],accepted_characters=progress['accepted_characters'],remote_updated_at=progress['updated_at']);save()
            snapshot=(progress['status'],progress['accepted_rows'])
            if snapshot!=last:
                print(json.dumps({k:meta[k] for k in ['updated_at','remote_status','accepted_rows','accepted_characters']},ensure_ascii=False),flush=True);last=snapshot
            if progress['status']=='complete':break
            if progress['status'] in ('failed','stopped','insufficient_after_jobs'):raise RuntimeError('teacher ended without reaching configured target: '+progress['status'])
            time.sleep(30)
        meta['stage']='collecting';save();archive=REMOTE+'/results.tar.xz'
        execute(client,'tar -cJf '+archive+' -C '+REMOTE+' progress.json completed.meta.json run.log outputs')
        with client.open_sftp() as s:s.get(archive,str(ROOT/'results.tar.xz'))
        client.close();client=None;collected=ROOT/'collected';collected.mkdir(exist_ok=False)
        with tarfile.open(ROOT/'results.tar.xz','r:xz') as bundle:
            for member in bundle.getmembers():
                if not (collected/member.name).resolve().is_relative_to(collected.resolve()):raise ValueError('archive escape')
            bundle.extractall(collected,filter='data')
        for script,stage in [('finalize.py','merging'),('verify_reader.py','actual_training_preflight'),('finish_checks.py','final_content_budget')]:
            meta['stage']=stage;save();print('pipeline_stage='+stage,flush=True)
            result=subprocess.run([sys.executable,'-B','-u',str(ROOT/script)])
            if result.returncode:raise RuntimeError(script+' exit='+str(result.returncode))
        meta.update(status='complete',stage='complete',finished_at=now());save();print('pipeline_finished_at='+meta['finished_at'],flush=True)
    except BaseException:
        meta.update(status='failed',finished_at=now(),error=traceback.format_exc());save();raise
    finally:
        if client:client.close()
if __name__=='__main__':main()
