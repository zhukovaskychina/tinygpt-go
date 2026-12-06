"""Freeze declared official /rows HTTP pages. No filter endpoint or model use.

This is a NEW page-snapshot identity, never a claim that the historical 990 MB
file SHA was downloaded. Page attempts are immutable and bounded across reruns.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime
import hashlib
import json
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

ROOT=Path(__file__).resolve().parents[1]
REVISION='dc32eb8955e10ae1cd4189a50a566ef8f8254a65'
ENDPOINT='https://datasets-server.huggingface.co/rows'


def now():return datetime.now().astimezone().isoformat(timespec='seconds')
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def create_json(path,x):
    with Path(path).open('x',encoding='utf-8') as f:f.write(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def rowsha(x):return hashlib.sha256(canonical(x).encode()).hexdigest()


def page_url(plan,offset):
    return ENDPOINT+'?'+urllib.parse.urlencode(dict(dataset=plan['dataset'],config=plan['config'],split=plan['split'],offset=offset,length=plan['length']))


def validate_page(plan,offset,status,headers,body):
    header={k.lower():v for k,v in headers}
    if status!=200 or header.get('x-revision')!=plan['source_revision_required']:raise ValueError('HTTP status/source revision mismatch')
    value=json.loads(body)
    if value.get('partial') is not False or type(value.get('num_rows_total')) is not int or value['num_rows_total']!=plan['expected_total_rows']:
        raise ValueError('partial response or total row count mismatch')
    rows=value.get('rows')
    if not isinstance(rows,list) or len(rows)!=plan['length']:raise ValueError('page row count mismatch')
    for i,row in enumerate(rows):
        if type(row.get('row_idx')) is not int or row['row_idx']!=offset+i:raise ValueError('unordered/mismatched row_idx')
        if row.get('truncated_cells')!=[]:raise ValueError('missing/truncated cell witness')
        record=row.get('row')
        if not isinstance(record,dict) or set(record)!={'instruction','input','output'} or any(not isinstance(v,str) for v in record.values()):
            raise ValueError('unexpected original BELLE row schema')
    return rows


def http_fetch(url,timeout):
    req=urllib.request.Request(url,headers={'User-Agent':'tinygpt-research-source-freezer/1','Accept-Encoding':'identity'})
    try:response=urllib.request.urlopen(req,timeout=timeout)
    except urllib.error.HTTPError as error:response=error
    with response:
        return response.code,list(response.headers.items()),response.read(),response.geturl(),response.headers.as_bytes()


def verify_old_page_exclusion(plan,directory=None):
    pages=set();files={}
    for name,desc in plan.get('old_source_files',{}).items():
        path=(Path(directory) if directory else ROOT/'data/belle-dialogue/v2/candidates')/name
        if sha(path)!=desc['sha256']:raise ValueError('old metadata source SHA mismatch: '+name)
        count=0
        with path.open(encoding='utf-8') as stream:
            for line in stream:
                row=json.loads(line);index=row['source_row_zero_based']
                if type(index) is not int:raise ValueError('invalid old source row metadata')
                pages.add(index//plan['length']*plan['length']);count+=1
        if count!=desc['rows']:raise ValueError('old metadata row count mismatch')
        files[name]=dict(path=str(path.resolve()),sha256=desc['sha256'],rows=count,metadata_only=True)
    if set(plan['offsets'])&pages:raise ValueError('planned page overlaps historical train/dev/holdout metadata')
    if 'excluded_old_pages' in plan and len(pages)!=plan['excluded_old_pages']:raise ValueError('historical excluded page count differs')
    return dict(files=files,excluded_pages=len(pages),planned_page_overlap=0,held_contents_not_printed_or_semantically_reviewed=True)


def acquire(plan,offset,root,fetch):
    directory=root/'pages'/f'{offset:09d}';directory.mkdir(parents=True,exist_ok=True)
    marker=directory/'page.json'
    if marker.exists():
        record=json.loads(marker.read_text(encoding='utf-8'))
        if sha(directory/record['body'])!=record['body_sha256'] or sha(directory/record['headers'])!=record['headers_sha256']:
            raise ValueError('existing immutable page SHA mismatch')
        headers=json.loads((directory/record['headers']).read_text(encoding='utf-8'))
        validate_page(plan,offset,record['http_status'],headers,(directory/record['body']).read_bytes())
        return dict(offset=offset,status='verified_existing',page=record)
    for attempt in (1,2):
        prefix=directory/f'attempt-{attempt}'
        meta_path=Path(str(prefix)+'.meta.json')
        if meta_path.exists():
            old=json.loads(meta_path.read_text(encoding='utf-8'))
            if old.get('retryable') and attempt==1:continue
            return dict(offset=offset,status='failed_existing_attempt',error=old.get('error','incomplete prior attempt'))
        if any(directory.glob('attempt-'+str(attempt)+'.*')):
            return dict(offset=offset,status='failed_orphan_evidence',error='preserve orphan attempt; no redownload')
        started=now();clock=time.monotonic();meta=dict(offset=offset,attempt=attempt,url=page_url(plan,offset),started_at=started,timeout_seconds=15)
        try:
            result=fetch(meta['url'],15);status,headers,body,url=result[:4]
            parsed=urllib.parse.urlparse(url)
            if parsed.scheme!='https' or parsed.netloc!='datasets-server.huggingface.co' or parsed.path!='/rows':raise ValueError('unexpected HTTP destination')
            body_path=Path(str(prefix)+'.body');body_path.write_bytes(body)
            headers_path=Path(str(prefix)+'.headers.json');create_json(headers_path,headers)
            header_bytes=result[4] if len(result)>4 else ''.join(k+': '+v+'\r\n' for k,v in headers).encode()
            Path(str(prefix)+'.headers.txt').write_bytes(header_bytes)
            meta.update(http_status=status,final_url=url,body=body_path.name,body_sha256=sha(body_path),body_bytes=len(body),
                        headers=headers_path.name,headers_sha256=sha(headers_path),headers_text_sha256=sha(Path(str(prefix)+'.headers.txt')))
            if status in (429,500,502,503,504):raise urllib.error.URLError('retryable HTTP '+str(status))
            validate_page(plan,offset,status,headers,body)
            meta.update(status='complete',finished_at=now(),elapsed_seconds=time.monotonic()-clock,retryable=False)
            create_json(meta_path,meta);create_json(marker,meta)
            return dict(offset=offset,status='downloaded',page=meta)
        except Exception as error:
            retryable=isinstance(error,(TimeoutError,OSError,urllib.error.URLError)) and not isinstance(error,ValueError)
            meta.update(status='failed',error_type=type(error).__name__,error=str(error),finished_at=now(),elapsed_seconds=time.monotonic()-clock,retryable=retryable)
            create_json(meta_path,meta)
            if not retryable or attempt==2:return dict(offset=offset,status='failed',error=str(error))
    return dict(offset=offset,status='failed',error='attempt budget exhausted')


def _run(plan_path,out,max_pages=None,fetch=http_fetch,workers=4,old_source_dir=None):
    plan_path=Path(plan_path);plan=json.loads(plan_path.read_text(encoding='utf-8'));out=Path(out)
    if (plan['dataset']!='BelleGroup/multiturn_chat_0.8M' or plan['source_revision_required']!=REVISION or
        plan['config']!='default' or plan['split']!='train' or plan['length']!=100 or
        len(set(plan['offsets']))!=len(plan['offsets']) or plan['expected_rows']!=len(plan['offsets'])*100):
        raise ValueError('unsupported or inconsistent frozen plan')
    if any(type(i) is not int or i<0 or i%100 or i+100>plan['expected_total_rows'] for i in plan['offsets']):raise ValueError('invalid plan offsets')
    if workers!=4 or (max_pages is not None and (type(max_pages) is not int or max_pages<1)):raise ValueError('four workers and positive pilot limit required')
    old=verify_old_page_exclusion(plan,old_source_dir);out.mkdir(parents=True,exist_ok=True)
    reference=dict(plan_sha256=sha(plan_path),freezer_code_sha256=sha(__file__),old_source_directory=str(Path(old_source_dir).resolve()) if old_source_dir else None)
    if (out/'reference.json').exists():
        if json.loads((out/'reference.json').read_text())!=reference:raise ValueError('frozen plan/code changed; preserve snapshot')
    else:create_json(out/'reference.json',reference)
    run_dir=out/'runs'/uuid.uuid4().hex;run_dir.mkdir(parents=True)
    started=now();clock=time.monotonic();results=[];offsets=plan['offsets'][:max_pages]
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures={pool.submit(acquire,plan,i,out,fetch):i for i in offsets}
        for future in as_completed(futures):
            try:result=future.result()
            except Exception as error:result=dict(offset=futures[future],status='failed_verification',error=str(error))
            results.append(result)
            if len(results)%10==0:print(f'pages_processed={len(results)}/{len(offsets)} outcomes={dict(Counter(x["status"] for x in results))} elapsed={time.monotonic()-clock:.1f}s',flush=True)
    complete=[]
    for offset in plan['offsets']:
        marker=out/'pages'/f'{offset:09d}'/'page.json'
        if marker.exists():complete.append(offset)
    all_complete=len(complete)==len(plan['offsets']) and not any(x['status'].startswith('failed') for x in results)
    report=dict(started_at=started,finished_at=now(),elapsed_seconds=time.monotonic()-clock,**reference,
        requested_this_run=len(offsets),planned_pages=len(plan['offsets']),complete_page_markers=len(complete),
        verified_existing_pages=sum(x['status']=='verified_existing' for x in results),all_planned_pages_complete=all_complete,
        expected_rows=plan['expected_rows'],completed_rows=len(complete)*100,outcomes=dict(Counter(x['status'] for x in results)),
        old_exclusion=old,results=results,identity='NEW official HTTP rows snapshot; original990MB SHA NOT verified',
        endpoint='/rows only',content_quality_pass=False,training_ready=False,deployment=False)
    create_json(run_dir/'report.json',report)
    if all_complete and not (out/'manifest.json').exists():
        counts=Counter();characters=0;pages=[];rows_seen=set();hashes=set()
        with (out/'records.source.jsonl').open('x',encoding='utf-8') as records,(out/'row-inventory.jsonl').open('x',encoding='utf-8') as inventory:
            for offset in plan['offsets']:
                directory=out/'pages'/f'{offset:09d}';meta=json.loads((directory/'page.json').read_text(encoding='utf-8'))
                body_path=directory/meta['body'];headers=json.loads((directory/meta['headers']).read_text(encoding='utf-8'))
                if sha(body_path)!=meta['body_sha256']:raise ValueError('page changed during materialization')
                rows=validate_page(plan,offset,meta['http_status'],headers,body_path.read_bytes());pages.append(meta)
                for entry in rows:
                    index=entry['row_idx'];row=entry['row'];digest=rowsha(row)
                    if index in rows_seen:raise ValueError('duplicate global row_idx')
                    rows_seen.add(index);hashes.add(digest)
                    records.write(canonical(dict(source_row_zero_based=index,page_offset=offset,source_row_sha256=digest,row=row))+'\n')
                    lens={k:len(v) for k,v in row.items()};characters+=sum(lens.values());counts['nonempty_input']+=bool(row['input'].strip())
                    inventory.write(canonical(dict(source_row_zero_based=index,page_offset=offset,source_row_sha256=digest,field_characters=lens))+'\n')
        if sha(plan_path)!=reference['plan_sha256']:raise ValueError('plan changed during acquisition')
        create_json(out/'manifest.json',dict(report,pages=pages,total_unique_row_indices=len(rows_seen),unique_source_row_hashes=len(hashes),source_field_characters=characters,
            row_diagnostics=dict(counts),records_sha256=sha(out/'records.source.jsonl'),inventory_sha256=sha(out/'row-inventory.jsonl')))
    elif all_complete:
        prior=json.loads((out/'manifest.json').read_text(encoding='utf-8'))
        if sha(out/'records.source.jsonl')!=prior['records_sha256'] or sha(out/'row-inventory.jsonl')!=prior['inventory_sha256']:
            raise ValueError('frozen materialized records/inventory changed')
    print(f'snapshot_finished_at={report["finished_at"]} complete_pages={len(complete)}/{len(plan["offsets"])} all_complete={all_complete}',flush=True)
    return report


def run(plan_path,out,max_pages=None,fetch=http_fetch,workers=4,old_source_dir=None):
    out=Path(out);out.mkdir(parents=True,exist_ok=True);lock=out/'acquisition.lock'
    create_json(lock,dict(started_at=now(),plan_sha256=sha(plan_path),freezer_code_sha256=sha(__file__)))
    try:return _run(plan_path,out,max_pages,fetch,workers,old_source_dir)
    finally:lock.unlink()


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);ap.add_argument('--max-pages',type=int);ap.add_argument('--old-source-dir',type=Path)
    args=ap.parse_args();result=run(args.plan,args.out,args.max_pages,old_source_dir=args.old_source_dir)
    if any(k.startswith('failed') for k in result['outcomes']):raise SystemExit(1)
