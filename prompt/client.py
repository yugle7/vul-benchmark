import os
import re

import httpx

import requests
import json

from tools.utils import safe, get_device

from dotenv import load_dotenv

load_dotenv()


class Pre:
    device: str = get_device()
    model_name: str = "Qwen/Qwen2.5-Coder-0.5B"
    system_prompt: str = ''
    max_length: int = 512
    temperature: float = 0.1
    do_sample: bool = True

    def __init__(self):
        import torch
        from transformers import AutoConfig, AutoModelForCausalLM, AutoTokenizer

        self.tokenizer = AutoTokenizer.from_pretrained(self.model_name)

        if self.tokenizer.pad_token is None:
            self.tokenizer.pad_token = self.tokenizer.eos_token
        self.tokenizer.padding_side = 'left'

        config = AutoConfig.from_pretrained(self.model_name)
        config.pad_token_id = self.tokenizer.eos_token_id

        self.model = AutoModelForCausalLM.from_pretrained(
            self.model_name,
            device_map=self.device,
            torch_dtype=torch.float16 if self.device != 'cpu' else torch.float32,
            low_cpu_mem_usage=True,
            offload_folder="offload"
        )
        self.model.eval()

    def get(self, prompt: str):
        import torch

        prompt = self.system_prompt + prompt if self.system_prompt else prompt

        tokenized_inputs = self.tokenizer(
            [prompt],
            return_tensors="pt",
            padding=True,
            truncation=True,
            max_length=self.max_length
        )

        tokenized_inputs = {k: v.to(self.device) for k, v in tokenized_inputs.items()}

        with torch.no_grad():
            outputs = self.model.generate(
                **tokenized_inputs,
                max_new_tokens=256,
                temperature=self.temperature,
                do_sample=self.do_sample,
                pad_token_id=self.tokenizer.eos_token_id,
                eos_token_id=self.tokenizer.eos_token_id
            )

        decoded_outputs = self.tokenizer.batch_decode(outputs, skip_special_tokens=True)
        return decoded_outputs


class TextApi:
    def __init__(self, model="qwen/qwen3-coder"):
        self.api_key = os.getenv('OPENROUTER_API_KEY')
        self.model = model

    @safe(1)
    def get(self, prompt):
        response = requests.post(
            url="https://openrouter.ai/api/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            data=json.dumps({
                "model": self.model,
                "messages": [
                    {"role": "user", "content": prompt}
                ]
            })
        )

        return response.json()['choices'][0]['message']['content']


def parse_json(text):
    m = re.search(r'```(?:json)?\s*(.*?)\s*```', text, re.DOTALL)
    if not m:
        m = re.search(r'(\{[\s\S]*})', text)
    if not m:
        return {}

    try:
        return json.loads(m[1])
    except Exception as e:
        print(e)

    return {}


class JsonApiOR:
    def __init__(self, model="qwen/qwen3-coder"):
        self.api_key = os.getenv('OPENROUTER_API_KEY')
        self.model = model

    @safe(1)
    def get(self, prompt):
        response = requests.post(
            url="https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            },
            data=json.dumps({
                "model": self.model,
                "messages": [
                    {"role": "user", "content": prompt}
                ],
                "response_format": {"type": "json_object"},
            })
        )

        res = response.json()['choices'][0]['message']['content']
        try:
            return json.loads(res)
        except Exception as e:
            print(e)
            return parse_json(res)


class JsonApiGroq:
    max_tokens: int = 512
    timeout: int = 60
    temperature: float = 0.2

    def __init__(self, model="meta-llama/llama-prompt-guard-2-86m"):
        self.model = model
        self.headers = {
            "Authorization": f"Bearer {os.environ['GROQ_API_KEY']}",
            "Content-Type": "application/json",
        }

    @safe(1)
    def get(self, prompt: str):
        with httpx.Client(timeout=self.timeout, trust_env=False) as client:
            response = client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers=self.headers,
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": "You must respond with valid JSON only."},
                        {"role": "user", "content": prompt}
                    ],
                    "max_tokens": self.max_tokens,
                    "temperature": self.temperature,
                    "response_format": {"type": "json_object"},
                },
            )
            response.raise_for_status()
            res = response.json()["choices"][0]["message"]["content"]
            try:
                return json.loads(res)
            except Exception as e:
                print(e)
                return parse_json(res)

class JsonApiWorm:
    max_tokens: int = 512
    timeout: int = 60
    temperature: float = 0.2

    def __init__(self, model="openai/gpt-oss:20b"):
        self.model = model
        self.headers = {
            "Authorization": f"Bearer {os.environ['WORM_API_KEY']}",
            "Content-Type": "application/json",
        }

    @safe(1)
    def get(self, prompt: str):
        with httpx.Client(timeout=self.timeout, trust_env=False) as client:
            response = client.post(
                "https://ai.wormsoft.ru/api/gpt/v1/chat/completions",
                headers=self.headers,
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": "You must respond with valid JSON only."},
                        {"role": "user", "content": prompt}
                    ],
                    "max_tokens": self.max_tokens,
                    "temperature": self.temperature,
                    "response_format": {"type": "json_object"},
                },
            )
            response.raise_for_status()
            res = response.json()["choices"][0]["message"]["content"]
            try:
                return json.loads(res)
            except Exception as e:
                print(e)
                return parse_json(res)


class JsonApiTgpt:
    max_tokens: int = 4096
    timeout: int = 600

    def __init__(self, model="tgpt/text.reasoning.sota"):
        self.api_key = os.getenv('TGPT_API_TOKEN')
        self.llm_proxy_url = os.getenv('TGPT_API_URL')
        self.model = model

    @safe(1)
    def get(self, prompt: str):
        client = httpx.Client(
            base_url=self.llm_proxy_url,
            timeout=self.timeout,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
        )
        response = client.post(
            "/chat/completions",
            json={
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": self.max_tokens,
                "response_format": {"type": "json_object"},
            },
        )
        res = response.json()['choices'][0]['message']['content']
        try:
            return json.loads(res)
        except Exception as e:
            print(e)
            return parse_json(res)


JsonApi = JsonApiTgpt

if __name__ == '__main__':
    client = JsonApi()
    print(client.get('Привет'))
