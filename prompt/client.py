import os
import random
import re
import time

import httpx

import requests
import json

from prompt.cache import DiskCache, cache_key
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


class LLMError(Exception):
    """No usable reply: a transport or HTTP failure after the retries, or a reply that
    is not a JSON object. It is never cached, so the next run asks again."""


class JsonApiTgpt:
    max_tokens: int = 4096
    timeout: int = 600
    retries: int = 5  # timeouts, 429 and 5xx are retried with exponential backoff

    def __init__(self, model="tgpt/text.reasoning.sota", cache: DiskCache | None = DiskCache.from_env()):
        self.api_key = os.getenv('TGPT_API_KEY')
        self.api_url = os.getenv('TGPT_API_URL')
        self.model = model
        self.cache = cache  # replies by (model, prompt): a rerun costs nothing, None disables
        self.http = httpx.Client(  # one pooled client shared by all threads
            base_url=self.api_url or '',
            timeout=self.timeout,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
        )

    def get(self, prompt: str) -> dict:
        """The parsed JSON reply. Raises LLMError if there is none."""
        try:
            if not self.api_url:
                raise LLMError('TGPT_API_URL is not set')

            key = cache_key(self.model, prompt)
            if self.cache and (res := self.cache.get(key)):
                return res

            for attempt in range(self.retries + 1):
                if attempt:
                    time.sleep(2 ** attempt * random.uniform(0.5, 1))
                try:
                    response = self.http.post(
                        "/chat/completions",
                        json={
                            "model": self.model,
                            "messages": [{"role": "user", "content": prompt}],
                            "max_tokens": self.max_tokens,
                            "response_format": {"type": "json_object"},
                        },
                    )
                except httpx.TransportError as e:
                    error = f'{type(e).__name__}: {e}'
                    continue

                if response.status_code == 200:
                    break
                error = f'HTTP {response.status_code}: {response.text[:200]}'
                if response.status_code not in (408, 425, 429, 500, 502, 503, 504, 529):
                    raise LLMError(error)
            else:
                raise LLMError(f'gave up after {self.retries + 1} attempts: {error}')

            try:
                choice = response.json()['choices'][0]
                text = choice['message']['content']
            except (ValueError, KeyError, IndexError, TypeError):
                raise LLMError(f'unexpected response: {response.text[:200]}')

            res = parse_json(text) if isinstance(text, str) else None
            if not (isinstance(res, dict) and res):
                raise LLMError(f"reply is not a JSON object (finish_reason={choice.get('finish_reason')}): {text!r:.120}")

            if self.cache:
                self.cache.put(key, res)
            return res
        except LLMError as e:
            print(f'llm error: {e}')
            raise


JsonApi = JsonApiTgpt

if __name__ == '__main__':
    client = JsonApi()
    print(client.get('Привет'))
