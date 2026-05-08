"""Tool: set_contact_tags - updates a contact's labels and pipeline stage."""

SET_CONTACT_TAGS_TOOL = {
    "type": "function",
    "function": {
        "name": "set_contact_tags",
        "description": (
            "Atualiza as tags do contato. Use para mover o lead no Kanban, adicionar etiquetas "
            "de interesse ou remover etiquetas antigas. Se informar pipeline_tag, o sistema mantém "
            "apenas uma etapa de pipeline por vez e ajusta o produto automaticamente."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "add_tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Lista de tags para adicionar ao contato.",
                },
                "remove_tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Lista de tags para remover do contato.",
                },
                "pipeline_tag": {
                    "type": "string",
                    "description": (
                        "Etapa do pipeline a aplicar. Pode ser algo como 'clube_interessado', "
                        "'reset_negociacao' ou apenas 'interessado'/'negociacao' para usar o produto atual."
                    ),
                },
            },
            "additionalProperties": False,
        },
    },
}
