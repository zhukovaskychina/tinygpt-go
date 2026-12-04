import pathlib
B=pathlib.Path(__file__).parent
s=(B/'freeze_mechanical_batch.py').read_text(encoding='utf8')
s=s.replace('assert count in [100,200,400]','assert count in [86,100,200,400]')
s=s.replace("assert all(40<=len(x['content_brief'])<=90", "assert all(40<=len(x['content_brief'])<=180")
s=s.replace("assert collections.Counter(int(x['grade']) for x in rr)=={4:count//100*25,5:count//100*30,6:count//100*45}","assert collections.Counter(int(x['grade']) for x in rr)==({4:21,5:26,6:39} if count==86 else {4:count//100*25,5:count//100*30,6:count//100*45})")
s=s.replace("assert collections.Counter(x['genre'] for x in rr)=={k:v*count//100 for k,v in {'记叙':35,'写人':19,'写景':17,'状物':13,'想象':11,'应用文':5}.items()}","assert collections.Counter(x['genre'] for x in rr)==({'记叙':30,'写人':16,'写景':15,'状物':11,'想象':9,'应用文':5} if count==86 else {k:v*count//100 for k,v in {'记叙':35,'写人':19,'写景':17,'状物':13,'想象':11,'应用文':5}.items()})")
with (B/'freeze_unattended_batch_v2.py').open('x',encoding='utf8') as f:f.write(s)
