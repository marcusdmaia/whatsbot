"""Tool: send_image_attachment - sends an image from the server library by label."""

SEND_IMAGE_ATTACHMENT_TOOL = {
    "type": "function",
    "function": {
        "name": "send_image_attachment",
        "description": (
            "Envia uma imagem da biblioteca do servidor para o cliente usando o label da imagem. "
            "Use quando for adequado responder com imagem (ex.: antes/depois, cardapio, oferta, "
            "comprovante visual). O campo image_label deve corresponder exatamente a um label existente."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "image_label": {
                    "type": "string",
                    "description": "Label da imagem cadastrada na biblioteca.",
                },
                "message": {
                    "type": "string",
                    "description": "Legenda opcional para acompanhar a imagem.",
                },
            },
            "required": ["image_label"],
        },
    },
}
