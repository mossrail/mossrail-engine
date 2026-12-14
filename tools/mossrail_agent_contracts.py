"""Discover implemented local agent contracts and point to canonical wire schemas."""
import json
from pathlib import Path

from mossrail_mcp import DESCRIPTION, MCP_VERSION

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL_SCHEMA = 'schemas/agent-protocol.v1.schema.json'


def describe(methods, capabilities):
    """Project dispatcher metadata without advertising other modules as RPC methods."""
    definitions = json.loads((ROOT / PROTOCOL_SCHEMA).read_bytes())['$defs']
    outputs = {'scene.inspect': 'sceneInspect', 'scene.validate': 'sceneValidate', 'scene.watch': 'sceneWatch'}
    catalogue = {}
    for name in sorted(methods):
        keys, required, effect = methods[name]
        selector = 'rpc_' + name.replace('.', '_')
        spec = definitions.get(selector)
        if (type(spec) is dict and set(spec.get('properties', {})) == set(keys)
                and set(spec.get('required', ())) == set(required)):
            schema = {'$ref': PROTOCOL_SCHEMA + '#/$defs/' + selector}
        elif not keys:
            schema = {'type': 'object', 'properties': {}, 'additionalProperties': False}
        else:
            schema = None
        row = {
            'effect': effect,
            'requires_write_opt_in': effect == 'write',
            'parameters': list(keys),
            'required': list(required),
            'optional': [key for key in keys if key not in required],
            'inputSchema': schema,
            'responseSchema': {'$ref': PROTOCOL_SCHEMA + '#/$defs/rpcResponse'},
        }
        if name in outputs:
            row['resultSchema'] = {'$ref': PROTOCOL_SCHEMA + '#/$defs/' + outputs[name]}
        if name in DESCRIPTION:
            row['description'] = DESCRIPTION[name]
        if name == 'scene.apply':
            row['read_only_preview'] = {'dry_run': True}
        catalogue[name] = row
    return {
        'schema': 'mossrail.agent-api/v1',
        'protocol': {'name': 'Mossrail local agent API', 'version': capabilities['protocol'],
                     'rpc': '2.0', 'mcp': MCP_VERSION},
        'scope': 'local-workspace',
        'model_required': False,
        'session_write_enabled': bool(capabilities.get('session_write_enabled', False)),
        'limits': {'max_stdio_rpc_bytes': capabilities['max_rpc_bytes'],
                   'max_stdio_rpc_batch': capabilities['max_rpc_batch']},
        'transports': [
            {'id': 'jsonrpc-stdio', 'protocol': 'JSON-RPC 2.0', 'framing': 'ndjson',
             'entrypoint': './mossrail rpc', 'scope': 'local-workspace'},
            {'id': 'jsonrpc-unix', 'protocol': 'JSON-RPC 2.0', 'framing': 'ndjson', 'batch': False,
             'entrypoint': './mossrail api serve', 'alternative_entrypoint': './mossrail api session-fd', 'scope': 'local-workspace'},
            {'id': 'mcp-stdio-' + MCP_VERSION, 'protocol': 'MCP', 'framing': 'ndjson',
             'entrypoint': './mossrail mcp', 'scope': 'local-workspace', 'tools_only': True},
        ],
        'methods': catalogue,
        'resources': capabilities['modules'],
        'links': {'surface': 'docs/AGENT-SURFACE.md', 'contracts': 'docs/CONTRATOS-INTERFACE.md',
                  'interface_catalog': 'schemas/interface-catalog.v1.json',
                  'types': 'schemas/scene-graph.v1.schema.json', 'components_systems': 'docs/ECS.md',
                  'events': 'docs/SDK-AGENTES-LOCAL.md',
                  'wire_schema': PROTOCOL_SCHEMA, 'capabilities': 'CAPABILITIES.json'},
    }
