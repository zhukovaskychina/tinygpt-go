"""Local background collection of this run only, using existing SSH public key."""
from datetime import datetime
import hashlib,json,tarfile,time,traceback
from pathlib import Path
import paramiko
ROOT=Path(__file__).resolve().parent
REMOTE='/root/autodl-tmp/gpu2-five-skills-distill-20261204-v1'
def now():return datetime.now().astimezone().isoformat(timespec='seconds')
def save(data):
    p=ROOT/'collection-status.json';temp=p.with_suffix('.tmp');temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');temp.replace(p)
def main():
    started=now();deadline=time.monotonic()+4*3600;errors=0;completion_seen=None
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
            try:sftp.stat(REMOTE+'/finalized/manifest.json');ready=True
            except FileNotFoundError:ready=False
            if state['status']=='complete' and not ready:
                completion_seen=completion_seen or time.monotonic()
                if time.monotonic()-completion_seen>180:raise RuntimeError('finalization manifest missing after generation completion')
            if ready:
                command='set -eu; cd '+REMOTE+'; test ! -e result.tar.xz; tar -cJf result.tar.xz finalized outputs source input-manifest.json progress.json result-manifest.json driver.log finalizer.log; sha256sum result.tar.xz'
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
                final=json.loads((target/'finalized/manifest.json').read_text(encoding='utf-8'))
                with (target/'finalized/candidates.jsonl').open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
                if digest!=final['candidate_sha256']:raise ValueError('collected candidate SHA mismatch')
                report={'status':'complete','started_at':started,'finished_at':now(),'archive_sha256':actual,'candidate_rows':final['candidate_rows'],'counts':final['counts'],'local_candidates':str((target/'finalized/candidates.jsonl').resolve()),'student_training_started':False}
                save(report);print(json.dumps(report,ensure_ascii=False),flush=True);return
        except (OSError,paramiko.SSHException) as e:
            errors+=1;print(now()+' transient_connection_error='+str(e),flush=True)
            if errors>=5:raise
        finally:client.close()
        time.sleep(30)
    raise TimeoutError('collection wait exceeded four hours; remote job left intact')
if __name__=='__main__':
    try:main()
    except BaseException as e:
        save({'status':'failed','finished_at':now(),'error':str(e)});print(traceback.format_exc(),flush=True);raise
