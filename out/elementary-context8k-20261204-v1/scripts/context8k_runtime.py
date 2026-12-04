"""Finite cumulative exposure, target-only history and bounded microbatches."""
import array,random
def targeted_encoding(base,row,encoder,prefix):
    ids,mask,aux,stop=base(row,encoder,prefix)
    selected=row.get('supervised_message_indices')
    if selected is None:return ids,mask,aux,stop
    messages=row['messages']
    if not selected or any(type(i)!=int or i%2!=1 or i<0 or i>=len(messages) for i in selected) or len(set(selected))!=len(selected) or len(messages)-1 not in selected:raise ValueError('target indices require unique assistant positions including final reply')
    cursor=1+len(prefix)
    for i,message in enumerate(messages):
        cursor+=2;length=len(message['content'])+1
        if i%2 and i not in selected:mask[cursor:cursor+length]=bytes(length)
        cursor+=length
    if any(not mask[i] for i in aux):raise ValueError('answer span outside supervised reply')
    return ids,mask,aux,[i for i in stop if mask[i]]
def adaptive_chunks(samples,corpora,maximum,budget=None):
    chunk=[];width=0
    for sample in samples:
        size=corpora[sample[0]].length(sample[1])
        if budget is not None and size*size>budget:raise ValueError('single row exceeds attention budget; never truncate')
        candidate=max(width,size)
        if chunk and (len(chunk)>=maximum or budget is not None and (len(chunk)+1)*candidate*candidate>budget):yield chunk;chunk=[];width=0
        chunk.append(sample);width=max(width,size)
    if chunk:yield chunk
class ExposureQueue:
    def __init__(self,n,visits,seed,prior=None):
        prior=bytes(n) if prior is None else bytes(prior)
        if len(prior)!=n or any(x>1 for x in prior):raise ValueError('full new pass requires prior exposures in {0,1}')
        eligible=[i for i,x in enumerate(prior) if x==0]
        if not n<=visits<=n+len(eligible):raise ValueError('requested visits exceed cumulative two-pass ceiling')
        rng=random.Random(seed);first=list(range(n));rng.shuffle(first);rng.shuffle(eligible)
        self.order=array.array('I',first+eligible[:visits-n]);self.exposure=bytearray(n);self.prior_exposure=prior
