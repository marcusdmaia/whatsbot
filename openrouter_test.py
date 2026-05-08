#!/usr/bin/env python3
"""
Exemplo de uso da API OpenRouter no VS Code
Para usar no WhatsBot ou em outros projetos Python
"""

import os
import requests
from typing import Optional, Dict, Any


class OpenRouterClient:
    """Cliente para a API do OpenRouter"""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.environ.get('OPENROUTER_API_KEY')
        if not self.api_key:
            raise ValueError("OPENROUTER_API_KEY não configurada")

        self.base_url = "https://openrouter.ai/api/v1"
        self.headers = {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json'
        }

    def chat_completion(self,
                       messages: list,
                       model: str = "openai/gpt-4o-mini",
                       temperature: float = 0.7,
                       max_tokens: int = 1000) -> Dict[str, Any]:
        """
        Faz uma requisição de chat completion

        Args:
            messages: Lista de mensagens no formato OpenAI
            model: Modelo a usar (ex: "openai/gpt-4o-mini", "anthropic/claude-3-haiku")
            temperature: Criatividade (0.0-1.0)
            max_tokens: Máximo de tokens na resposta

        Returns:
            Resposta da API
        """
        data = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens
        }

        try:
            response = requests.post(
                f"{self.base_url}/chat/completions",
                headers=self.headers,
                json=data,
                timeout=30
            )
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            raise Exception(f"Erro na API OpenRouter: {e}")

    def list_models(self) -> Dict[str, Any]:
        """Lista modelos disponíveis"""
        try:
            response = requests.get(
                f"{self.base_url}/models",
                headers=self.headers,
                timeout=10
            )
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            raise Exception(f"Erro ao listar modelos: {e}")


def exemplo_basico():
    """Exemplo básico de uso"""
    try:
        client = OpenRouterClient()

        # Mensagem simples
        messages = [
            {"role": "user", "content": "Olá! Me explique o que é Python em uma frase."}
        ]

        resposta = client.chat_completion(messages)
        print("🤖 Resposta:", resposta['choices'][0]['message']['content'])

    except Exception as e:
        print(f"❌ Erro: {e}")


def exemplo_modelos():
    """Exemplo para listar modelos disponíveis"""
    try:
        client = OpenRouterClient()
        modelos = client.list_models()

        print("📋 Modelos disponíveis:")
        for model in modelos['data'][:5]:  # Mostra primeiros 5
            print(f"- {model['id']}: {model.get('description', 'Sem descrição')[:50]}...")

    except Exception as e:
        print(f"❌ Erro: {e}")


if __name__ == "__main__":
    print("🚀 Teste do OpenRouter no VS Code")
    print("=" * 50)

    # Verifica se a chave está configurada
    api_key = os.environ.get('OPENROUTER_API_KEY')
    if not api_key:
        print("❌ OPENROUTER_API_KEY não configurada!")
        print("\nPara configurar:")
        print("1. Vá em https://openrouter.ai/keys")
        print("2. Copie sua chave API")
        print("3. Configure a variável de ambiente:")
        print("   Windows: $env:OPENROUTER_API_KEY = 'sua-chave-aqui'")
        print("   Linux/Mac: export OPENROUTER_API_KEY='sua-chave-aqui'")
        print("\nOu edite este arquivo e substitua 'YOUR_API_KEY' pela sua chave")
        exit(1)

    print("✅ Chave API configurada")

    # Testa conexão básica
    exemplo_basico()

    print("\n" + "=" * 50)
    print("📋 Alguns modelos disponíveis:")
    exemplo_modelos()