"""Explicit internal source transfers for one joint comprehensive course."""
import math

SOURCES={
 'math.algorithm.core':dict(source='math',view='natural',capability='math',weight=.020,donor='math.new'),
 'cot.algorithm.core':dict(source='math',view='proof',capability='cot',weight=.015,donor='cot.location.supplement'),
 'reasoning.location.core':dict(source='context',family='location',capability='reasoning',weight=.020,donor='reasoning.location.supplement'),
 'reasoning.tracking.core':dict(source='context',family='tracking',capability='reasoning',weight=.005,donor='reasoning.tracking.supplement'),
 'cot.location.core':dict(source='context',family='location',capability='cot',weight=.010,donor='cot.location.supplement'),
 'cot.tracking.core':dict(source='context',family='tracking',capability='cot',weight=.005,donor='cot.tracking.supplement'),
 'user_state.state.core':dict(source='context',family='state',capability='user_state',weight=.005,donor='user_state.new'),
 'user_state.copy.core':dict(source='context',family='copy',capability='user_state',weight=.005,donor='user_state.new'),
}

def integrate_weights(pools,weights):
 if set(pools)!=set(weights) or not math.isclose(math.fsum(weights.values()),1.,abs_tol=1e-12):raise ValueError('invalid base source set or mass')
 result=dict(weights)
 for key,desc in SOURCES.items():
  donor=desc['donor']
  if key in pools or donor not in pools or pools[donor]['replay_class']!='new':raise ValueError('source must transfer from an explicit new programmatic donor')
  result[donor]-=desc['weight'];result[key]=desc['weight']
 if any(not math.isfinite(w) or w<=0 for w in result.values()) or not math.isclose(math.fsum(result.values()),1.,abs_tol=1e-12):raise ValueError('invalid source transfer mass')
 caps={k:v['capability'] for k,v in pools.items()};caps.update({k:v['capability'] for k,v in SOURCES.items()})
 six={k:0. for k in ('dialogue','essay','math','reasoning','tools','cot')}
 for key,w in result.items():
  cap=caps[key];six['dialogue' if cap in ('dialogue','poetry','knowledge','reading','user_state') else cap]+=w
 expected=dict(dialogue=.25,essay=.20,math=.15,reasoning=.15,tools=.15,cot=.10)
 if any(not math.isclose(six[k],expected[k],abs_tol=1e-12) for k in expected):raise ValueError('six capability loss mass changed')
 if not math.isclose(math.fsum(result[k] for k,v in pools.items() if v['replay_class']=='old'),.4,abs_tol=1e-12):raise ValueError('old replay mass changed')
 return result
