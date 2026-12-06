"""Offline executor schema bridge. Student-visible JSON schema is unchanged."""
import copy
import eval_planning_tools as evaluator
original=evaluator.bind_schema
def bind(schema):
    value=copy.deepcopy(schema)
    if 'inputSchema' in value:
        shape=value.pop('inputSchema')
        if shape.get('type')!='object' or shape.get('additionalProperties') is not False:raise ValueError('closed object schema required')
        properties=shape.get('properties',{})
        if set(shape.get('required',[]))!=set(properties):raise ValueError('executor requires explicit required fields')
        if any(set(v)!={'type'} for v in properties.values()):raise ValueError('unsupported schema constraints')
        value['parameters']={k:v['type'] for k,v in properties.items()}
    return original(value)
if __name__=='__main__':
    evaluator.bind_schema=bind
    evaluator.main()
