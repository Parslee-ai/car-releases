"""Agent-specific declarations only; CAR owns the loop and execution."""
import json

from car_runtime import CarRuntime
from car_runtime.agent_loop import main


def daemon_call_example():
    """Discover and call daemon methods through the installed package."""
    car = CarRuntime()
    car.register_daemon_handler(
        "tools.execute", lambda _params: json.dumps({"ok": True})
    )
    methods = json.loads(car.daemon_call("capabilities.list", "{}"))
    agents = json.loads(car.agents_list("{}"))
    return {"car": car, "methods": methods, "agents": agents}


IDENTITY = """<< You are a <ROLE>. You <WHAT IT DOES>. Be accurate and concise.
Prefer calling a tool over guessing. If blocked, call finish and say why. >>"""

TOOL_SCHEMAS = [
    {
        "name": "get_example",
        "description": "Describe exactly what this returns and when to call it.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
]


def get_example(params):
    return {"result": f"<< real result for: {params['query']} >>"}


config = {
    "agent_id": "<< agent-id >>",
    "agent_name": "<< Agent Name >>",
    "identity": IDENTITY,
    "tool_schemas": TOOL_SCHEMAS,
    "tools": {"get_example": get_example},
    "policies": [],
    "default_model": None,
    "max_tokens": 4096,
    "max_turns": 8,
}

if __name__ == "__main__":
    main(config)
