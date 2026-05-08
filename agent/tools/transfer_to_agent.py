"""Tool: transfer_to_agent - route conversation to another sector agent."""

TRANSFER_TO_AGENT_TOOL = {
    "type": "function",
    "function": {
        "name": "transfer_to_agent",
        "description": (
            "Chama outro agente/setor interno e transfere esta conversa automaticamente "
            "(ex: vendas, suporte, financeiro). Use quando outro setor for mais adequado "
            "para a necessidade do cliente ou quando quiser passar a conversa para outro agente."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "agent_name": {
                    "type": "string",
                    "description": "Nome do agente destino cadastrado no sistema.",
                },
                "reason": {
                    "type": "string",
                    "description": "Motivo curto da transferência.",
                },
            },
            "required": ["agent_name"],
        },
    },
}
