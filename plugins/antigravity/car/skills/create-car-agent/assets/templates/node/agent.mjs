// Agent-specific declarations only; CAR owns the loop, verification, and execution.
import { main } from 'car-runtime/agent-loop';

// Optional discovery example; no daemon connection until explicitly invoked.
export async function daemonCallExample() {
// BEGIN CALL_DAEMON_FIVE_LINES
  const { CarRuntime } = (await import('car-runtime')).default;
  const car = new CarRuntime();
  car.registerDaemonHandler('tools.execute', async () => JSON.stringify({ ok: true }));
  const methods = JSON.parse(await car.daemonCall('capabilities.list', '{}'));
  return { car, methods, agents: JSON.parse(await car.agentsList('{}')) };
// END CALL_DAEMON_FIVE_LINES
}

const IDENTITY = `<< You are a <ROLE>. You <WHAT IT DOES>. Be accurate and concise.
Prefer calling a tool over guessing. If blocked, call finish and say why. >>`;

const TOOL_SCHEMAS = [
  {
    name: 'get_example',
    description: 'Describe exactly what this returns and when to call it.',
    parameters: {
      type: 'object',
      properties: { query: { type: 'string' } },
      required: ['query'],
    },
  },
];

const TOOLS = {
  get_example: async ({ query }) => ({ result: `<< real result for: ${query} >>` }),
};

const config = {
  agentId: '<< agent-id >>',
  agentName: '<< Agent Name >>',
  identity: IDENTITY,
  toolSchemas: TOOL_SCHEMAS,
  tools: TOOLS,
  policies: [], // e.g. ['no-shell', 'deny_tool', 'run_shell']
  defaultModel: null,
  maxTokens: 4096,
  maxTurns: 8,
};

main(config);
export default config;
