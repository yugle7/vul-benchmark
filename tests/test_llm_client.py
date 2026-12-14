import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from prompt import client as client_module
from prompt.cache import DiskCache, cache_key
from prompt.client import JsonApi, LLMError
from tools.parallel import pmap


def completion(content, finish='stop', usage=None):
    body = {'choices': [{'message': {'content': content}, 'finish_reason': finish}]}
    if usage is not None:
        body['usage'] = usage
    return 200, {}, json.dumps(body)


OK = completion('{"answer": 1}')


class FakeLLM:
    """A local chat-completions endpoint answering from a script."""

    def __init__(self):
        self.script = []  # entries: (status, headers, body), ('delay', seconds) or ('delay', seconds, reply)
        self.requests = []
        self.lock = threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                size = int(self.headers.get('Content-Length', 0))
                payload = json.loads(self.rfile.read(size))
                with outer.lock:
                    outer.requests.append(payload)
                    step = outer.script.pop(0) if outer.script else OK
                if step[0] == 'delay':
                    threading.Event().wait(step[1])
                    step = step[2] if len(step) > 2 else OK
                status, headers, body = step
                data = body.encode()
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                for k, v in headers.items():
                    self.send_header(k, v)
                self.end_headers()
                try:
                    self.wfile.write(data)
                except OSError:
                    pass  # the client gave up (timeout test)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.daemon_threads = True
        self.url = f'http://127.0.0.1:{self.server.server_address[1]}'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class ClientTestBase(unittest.TestCase):
    def setUp(self):
        self.fake = FakeLLM()
        self.addCleanup(self.fake.close)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

        env = patch.dict(os.environ, {'NO_PROXY': '*', 'no_proxy': '*'})
        env.start()
        self.addCleanup(env.stop)

        for name, value in [('API_URL', self.fake.url), ('API_KEY', 'test-key')]:  # never the real API of tools.const
            constant = patch.object(client_module, name, value)
            constant.start()
            self.addCleanup(constant.stop)

        sleep = patch.object(client_module.time, 'sleep')
        self.sleeps = []
        sleep.start().side_effect = self.sleeps.append
        self.addCleanup(sleep.stop)

        self.api = self.make()

    def make(self, cache=True):
        api = JsonApi(cache=DiskCache(self.tmp.name) if cache else None)
        api.http.timeout = httpx.Timeout(5)
        return api


class RequestTest(ClientTestBase):
    def test_returns_parsed_json_and_sends_expected_request(self):
        self.assertEqual({'answer': 1}, self.api.get('hello'))

        payload, = self.fake.requests
        self.assertEqual('tgpt/text.reasoning.sota', payload['model'])
        self.assertEqual([{'role': 'user', 'content': 'hello'}], payload['messages'])
        self.assertEqual({'type': 'json_object'}, payload['response_format'])
        self.assertEqual(4096, payload['max_tokens'])

    def test_json_in_a_markdown_fence_is_accepted(self):
        self.fake.script = [completion('Here you go:\n```json\n{"a": 2}\n```')]

        self.assertEqual({'a': 2}, self.api.get('p'))

    def test_missing_url_fails_without_network(self):
        with patch.dict(os.environ):
            del os.environ['TGPT_API_URL']
            api = self.make()

        with patch('builtins.print'), self.assertRaisesRegex(LLMError, 'TGPT_API_URL'):
            api.get('p')
        self.assertEqual([], self.fake.requests)


class CacheTest(ClientTestBase):
    def test_second_identical_call_does_not_reach_the_server(self):
        first = self.api.get('same prompt')
        second = self.api.get('same prompt')

        self.assertEqual(first, second)
        self.assertEqual(1, len(self.fake.requests))

    def test_cache_survives_a_new_client_and_process(self):
        self.api.get('persisted')

        again = self.make()
        self.assertEqual({'answer': 1}, again.get('persisted'))
        self.assertEqual(1, len(self.fake.requests))

    def test_prompt_and_model_are_part_of_the_key(self):
        self.api.get('a')
        self.api.get('b')
        other = self.make()
        other.model = 'another/model'
        other.get('a')

        self.assertEqual(3, len(self.fake.requests))

    def test_cache_can_be_disabled(self):
        api = self.make(cache=False)
        api.get('p')
        api.get('p')

        self.assertEqual(2, len(self.fake.requests))

    def test_failures_are_not_cached(self):
        self.fake.script = [(400, {}, 'bad')]
        with patch('builtins.print'), self.assertRaises(LLMError):
            self.api.get('p')

        self.assertEqual({'answer': 1}, self.api.get('p'))
        self.assertEqual(2, len(self.fake.requests))

    def test_unwritable_cache_never_loses_a_response(self):
        blocker = os.path.join(self.tmp.name, 'file')
        Path(blocker).write_text('x')
        api = self.make()
        api.cache = DiskCache(os.path.join(blocker, 'sub'))  # makedirs fails: parent is a file

        with patch('builtins.print'):
            self.assertEqual({'answer': 1}, api.get('p'))

    def test_corrupt_entry_is_a_miss(self):
        key = cache_key(self.api.model, 'p')
        path = Path(self.api.cache.to_path(key))
        path.parent.mkdir(parents=True)
        path.write_text('{"trunc')

        self.assertEqual({'answer': 1}, self.api.get('p'))
        self.assertEqual({'answer': 1}, self.api.cache.get(key))  # repaired by the fresh call

    def test_keys_do_not_collide_across_part_boundaries(self):
        self.assertNotEqual(cache_key('ab', 'c'), cache_key('a', 'bc'))


class RetryTest(ClientTestBase):
    def test_transient_errors_are_retried_with_exponential_backoff(self):
        self.fake.script = [(429, {}, 'slow down'), (500, {}, 'oops'), OK]

        self.assertEqual({'answer': 1}, self.api.get('p'))

        self.assertEqual(3, len(self.fake.requests))
        self.assertTrue(1 <= self.sleeps[0] <= 2 and 2 <= self.sleeps[1] <= 4, self.sleeps)  # 2**n, jitter 0.5..1

    def test_gives_up_after_the_configured_attempts(self):
        self.fake.script = [(503, {}, 'down')] * 10

        with patch('builtins.print'), self.assertRaisesRegex(LLMError, r'gave up after 6 attempts: HTTP 503'):
            self.api.get('p')

        self.assertEqual(6, len(self.fake.requests))
        self.assertEqual(5, len(self.sleeps))  # none after the last attempt

    def test_client_errors_are_not_retried(self):
        self.fake.script = [(401, {}, 'unauthorized')]

        with patch('builtins.print') as out, self.assertRaisesRegex(LLMError, 'HTTP 401'):
            self.api.get('p')

        self.assertEqual(1, len(self.fake.requests))
        self.assertEqual([], self.sleeps)
        out.assert_called_once_with('llm error: HTTP 401: unauthorized')  # callers swallow LLMError: this is the trace

    def test_timeout_is_retried(self):
        self.api.http.timeout = httpx.Timeout(0.2)
        self.fake.script = [('delay', 1.0), OK]

        self.assertEqual({'answer': 1}, self.api.get('p'))

        self.assertEqual(2, len(self.fake.requests))

    def test_connection_refused_is_retried_then_reported(self):
        self.fake.close()

        with patch('builtins.print'), self.assertRaisesRegex(LLMError, 'gave up after 6 attempts'):
            self.api.get('p')

        self.assertEqual(5, len(self.sleeps))

    def test_replies_that_are_not_a_json_object_are_errors(self):
        for content, pattern in [
            ('this is not json', 'not a JSON object'),
            ('[1, 2]', 'not a JSON object'),
            ('{}', 'not a JSON object'),
            ('   ', 'not a JSON object'),
            (None, 'not a JSON object'),
        ]:
            with self.subTest(content=content):
                self.fake.script = [completion(content, finish='stop')] * 5
                with patch('builtins.print'), self.assertRaisesRegex(LLMError, pattern):
                    self.api.get(f'p-{content}')

    def test_truncated_reply_reports_finish_reason(self):
        self.fake.script = [completion('{"pattern": "abc', finish='length')] * 3

        with patch('builtins.print'), self.assertRaisesRegex(LLMError, 'finish_reason=length'):
            self.api.get('p')

    def test_unexpected_body_is_an_error_without_retry(self):
        self.fake.script = [(200, {}, '{"error": {"message": "quota"}}')]

        with patch('builtins.print'), self.assertRaisesRegex(LLMError, 'unexpected response'):
            self.api.get('p')

        self.assertEqual(1, len(self.fake.requests))


class TruncationTest(ClientTestBase):
    """A reasoning model spends max_tokens on thinking too: its reply is cut off or even empty."""

    def budgets(self):
        return [payload['max_tokens'] for payload in self.fake.requests]

    def ask(self, prompt='p'):
        with patch('builtins.print'):
            return self.api.get(prompt)

    def test_cut_off_reply_is_asked_again_with_twice_the_budget(self):
        self.fake.script = [completion('', finish='length'), completion('{"a": 1}')]

        self.assertEqual({'a': 1}, self.ask())
        self.assertEqual([4096, 8192], self.budgets())

        self.ask()  # the full answer is cached
        self.assertEqual(2, len(self.fake.requests))

    def test_the_budget_stops_at_the_cap(self):
        self.fake.script = [completion(None, finish='length')] * 5

        with self.assertRaisesRegex(LLMError, 'finish_reason=length, max_tokens=16384'):
            self.ask()
        self.assertEqual([4096, 8192, 16384], self.budgets())

    def test_a_cap_equal_to_the_budget_turns_it_off(self):
        self.api.max_tokens_limit = self.api.max_tokens
        self.fake.script = [completion('', finish='length')] * 5

        with self.assertRaises(LLMError):
            self.ask()
        self.assertEqual([4096], self.budgets())

    def test_the_error_shows_where_the_budget_went(self):
        usage = {'completion_tokens': 4096, 'completion_tokens_details': {'reasoning_tokens': 4090}}
        self.api.max_tokens_limit = self.api.max_tokens
        self.fake.script = [completion('', finish='length', usage=usage)]

        with self.assertRaisesRegex(LLMError, r'max_tokens=4096, completion_tokens=4096, reasoning_tokens=4090'):
            self.ask()

    def test_empty_reply_that_was_not_cut_off_is_asked_again_as_it_is(self):
        self.fake.script = [completion('', finish='stop'), completion(None, finish='stop'), OK]

        self.assertEqual({'answer': 1}, self.ask())
        self.assertEqual([4096] * 3, self.budgets())

        self.fake.script = [completion('', finish='stop')] * 5
        with self.assertRaisesRegex(LLMError, 'finish_reason=stop'):
            self.ask('another')
        self.assertEqual(3 + 3, len(self.fake.requests))  # three before, and now the first try and two retries

    def test_text_that_is_not_json_is_not_asked_again(self):
        self.fake.script = [completion('I cannot help with that.', finish='stop')] * 3

        with self.assertRaises(LLMError):
            self.ask()
        self.assertEqual(1, len(self.fake.requests))

    def test_complete_elements_of_a_cut_off_list_are_kept_but_not_cached(self):
        text = '{"examples": [{"s": "a"}, {"s": "b"}, {"s": "tru'
        self.fake.script = [completion(text, finish='length')] * 3

        self.assertEqual({'examples': [{'s': 'a'}, {'s': 'b'}]}, self.ask())
        self.assertEqual([4096, 8192, 16384], self.budgets())
        self.assertIsNone(self.api.cache.get(cache_key(self.api.model, 'p')))

    def test_a_cut_off_verdict_is_not_invented(self):
        self.fake.script = [completion('{"same_function": true, "has_vulnerability": true, "fixes_vul',
                                       finish='length')] * 3

        with self.assertRaises(LLMError):
            self.ask()

    def test_refused_bigger_budget_falls_back_to_what_the_first_reply_had(self):
        self.fake.script = [completion('{"examples": [{"s": "a"}, {"s": "tr', finish='length'),
                            (400, {}, 'maximum context length')]

        self.assertEqual({'examples': [{'s': 'a'}]}, self.ask())
        self.assertEqual([4096, 8192], self.budgets())

    def test_refused_bigger_budget_with_nothing_to_keep_reports_both(self):
        self.fake.script = [completion('', finish='length'), (400, {}, 'maximum context length')]

        with self.assertRaisesRegex(LLMError, r'HTTP 400.*before that: reply is not a JSON object'):
            self.ask()


class SalvageTest(unittest.TestCase):
    def test_keeps_the_elements_before_the_cut(self):
        for text, expected in [
            ('{"a": [{"x": 1}, {"x": 2}, {"x"', {'a': [{'x': 1}, {'x': 2}]}),
            ('{"a": [{"x": 1}, {"x": 2}], "b": "tr', {'a': [{'x': 1}, {'x': 2}]}),  # what follows the array is dropped
            ('{"a": [{"f": ["I"], "p": "a"}, {"f": ["DO', {'a': [{'f': ['I'], 'p': 'a'}]}),
            ('{"a": [[1], [2], [3', {'a': [[1], [2]]}),
            ('Here you go:\n```json\n{"a": [{"x": 1}, {"x"', {'a': [{'x': 1}]}),
            ('{"a": [{"x": 1}]}', {'a': [{'x': 1}]}),
        ]:
            with self.subTest(text=text):
                self.assertEqual(expected, client_module.salvage_truncated(text))

    def test_brackets_quotes_and_escapes_inside_strings_do_not_count(self):
        text = r'{"a": [{"s": "x}]\"{"}, {"s": "back\\"}, {"s": "y'

        self.assertEqual({'a': [{'s': 'x}]"{'}, {'s': 'back\\'}]}, client_module.salvage_truncated(text))

    def test_nothing_to_keep(self):
        for text in ['', 'no json here', '{"a": 1, "b": "tru', '{"a": {"b": 1}, "c": ', '{"a": [1, 2, 3, ',
                     '{"a": [{"x": 1']:
            with self.subTest(text=text):
                self.assertIsNone(client_module.salvage_truncated(text))


class ConcurrencyTest(ClientTestBase):
    def test_many_threads_share_one_pooled_client(self):
        prompts = [f'prompt {i}' for i in range(40)]

        results = pmap(self.api.get, prompts, workers=8)

        self.assertEqual([{'answer': 1}] * 40, results)
        self.assertEqual(40, len(self.fake.requests))

        # and replaying them is free
        pmap(self.api.get, prompts, workers=8)
        self.assertEqual(40, len(self.fake.requests))


if __name__ == '__main__':
    unittest.main()
