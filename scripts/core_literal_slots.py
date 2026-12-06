"""Training-only preservation of independently verified literal slot masks."""
def with_literal_slots(original):
 def annotate(row):
  contract=row.get('critical_span_contract')
  if contract is None:return original(row)
  if contract!='literal-slots-v1':raise ValueError('unrecognized explicit critical span contract')
  messages=row['messages'];selected=row.get('supervised_message_indices')
  if selected is not None and (not selected or len(set(selected))!=len(selected) or any(type(i)!=int or i<0 or i>=len(messages) or messages[i]['role']!='assistant' for i in selected)):
   raise ValueError('invalid supervised assistant selection')
  metadata=row.get('metadata',{});values=metadata.get('critical_values',[])+metadata.get('entities',[])
  if not values or any(not isinstance(v,str) or not v for v in values):raise ValueError('literal source needs explicit nonempty slot vocabulary')
  expected={};actual={}
  for i,message in enumerate(messages):
   if message['role']!='assistant' or selected is not None and i not in selected:continue
   content=message['content'];expected[i]=bytearray(len(content));actual[i]=bytearray(len(content))
   for value in set(values):
    start=content.find(value)
    while start>=0:
     expected[i][start:start+len(value)]=bytes([1])*len(value);start=content.find(value,start+1)
  spans=row.get('critical_spans')
  if not isinstance(spans,list):raise ValueError('explicit critical spans required')
  for span in spans:
   i,start,end=(span[k] for k in ('message_index','start','end'))
   if any(type(v)!=int for v in (i,start,end)) or i not in actual or not 0<=start<end<=len(actual[i]):raise ValueError('critical span outside supervised assistant content')
   actual[i][start:end]=bytes([1])*(end-start)
  if actual!=expected:raise ValueError('critical mask does not cover precisely the full literal slots')
  return row
 return annotate
