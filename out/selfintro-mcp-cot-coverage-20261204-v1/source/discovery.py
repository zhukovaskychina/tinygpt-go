"""Registered tool introspection and simulated host discovery transport fixtures."""
import copy,json
from mcp_course import make,validate,adapt_wire,schema_kind
from prepare import ROOT,dumps,sha,writer,now
FAMILIES=('describe_registered','choose_from_descriptions','renamed_registry','paginated_registry','optional_omitted','optional_provided')
def main():
    out=ROOT/'discovery';out.mkdir(exist_ok=False);rows=[]
    for family in FAMILIES:
        for i in range(200):
            index=100000+len(rows);r=make(index,'read_file');wire=r['wire_messages'];context=json.loads(wire[0]['content']);tools=context['tools']
            read=next(s for s in tools if schema_kind(s)=='read');name=read['name']
            if family.startswith('optional'):
                read['inputSchema']['properties']['encoding']={'type':'string','enum':['utf8'],'default':'utf8'}
                if family=='optional_provided':
                    call=json.loads(wire[2]['content']);call['arguments']['encoding']='utf8';wire[2]['content']=dumps(call)
            if family=='describe_registered':q='你现在有哪些可以调用的工具？';a='当前提供了'+ '、'.join(s['name'] for s in tools)+'，具体按各自说明和参数使用。'
            elif family=='choose_from_descriptions':q='我想读取一份文本，应该使用当前工具里的哪一个？';a=f'{name}的说明是读取给定路径的模拟文本，可以用于这件事。'
            elif family=='renamed_registry':q='以前的old_read工具现在不在列表里了，还能直接用旧名字吗？';a=f'应该按当前注册列表使用{name}，不能凭旧名字假装调用成功。'
            elif family=='paginated_registry':q='工具列表已经由接入端读完并合并，现在有能读文本的工具吗？';a=f'有，当前列表里的{name}可以读取给定路径的文本。'
            else:q='读取文本时，编码参数有默认值，该怎么填写？';a='必填的路径要提供；编码允许使用utf8，没填写时使用声明的默认值。'
            wire[0]['content']=dumps(context);wire=[wire[0],{'role':'user','content':q},{'role':'assistant','content':a},*wire[1:]]
            r['wire_messages']=wire;r['messages'],r['metadata']['adapter_map']=adapt_wire(wire)
            r.update(id=f'mcp-discovery-{family}-{i:04d}',category='mcp-'+family)
            if family=='paginated_registry':
                pages=[tools[:1],tools[1:]]
                transport=[{'request':{'jsonrpc':'2.0','id':1,'method':'tools/list','params':{}},'response':{'jsonrpc':'2.0','id':1,'result':{'tools':pages[0],'nextCursor':'page2'}}},{'request':{'jsonrpc':'2.0','id':2,'method':'tools/list','params':{'cursor':'page2'}},'response':{'jsonrpc':'2.0','id':2,'result':{'tools':pages[1]}}}]
            else:transport=[{'request':{'jsonrpc':'2.0','id':1,'method':'tools/list','params':{}},'response':{'jsonrpc':'2.0','id':1,'result':{'tools':tools}}}]
            merged=[s for t in transport for s in t['response']['result']['tools']]
            if merged!=tools:raise AssertionError('registry reconstruction')
            r['metadata'].update(mcp_discovery_transport_fixture=transport,host_lists_tools_not_model_generated_jsonrpc=True,discovery_is_simulated_not_live_server=True)
            validate(r);rows.append(r)
    report=writer(out/'registered-tool-dialogues.jsonl',rows)
    report.update(finished_at=now(),training_ready=False,deployment=False,real_mcp_sdk_or_server_tested=False,discovery_transport='simulated tools/list including cursor; registered schema is model input',refresh_scope='old tool absent/current tool schema provided, not live listChanged notification handling')
    (out/'manifest.json').write_text(dumps(report)+'\n',encoding='utf-8');print(dumps(report))
if __name__=='__main__':main()
