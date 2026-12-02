import os
import signal
import subprocess
import sys
import time
import requests

PORT = 8000
HOST = "0.0.0.0"

MAX_MODEL_LEN = 8192
TENSOR_PARALLEL_SIZE= 2
MAX_NUM_SEQS = 512
MAX_NUM_BATCHED_TOKENS = 32768

MODEL_PATH = "/model"
MODEL = 'tgpt/qwen36-35b-a3b-fp8'

os.environ["VLLM_USE_FLASHINFER_SAMPLER"] = "0"


def kill_process_on_port(port):
    pid_to_kill = None

    try:
        with open(f"/proc/net/tcp", "r") as f:
            lines = f.readlines()[1:]

        for line in lines:
            parts = line.split()
            local_addr = parts[1]
            port_hex = local_addr.split(':')[1]
            port_dec = int(port_hex, 16)

            if port_dec == port:
                inode = parts[9]

                for pid_dir in os.listdir('/proc'):
                    if pid_dir.isdigit():
                        fd_path = f"/proc/{pid_dir}/fd"
                        try:
                            for fd in os.listdir(fd_path):
                                link = os.readlink(f"{fd_path}/{fd}")
                                if f"socket:[{inode}]" in link:
                                    pid_to_kill = int(pid_dir)
                                    break
                        except (PermissionError, FileNotFoundError):
                            continue
                    if pid_to_kill:
                        break

            if pid_to_kill:
                break

        if pid_to_kill:
            print(f"kill process {pid_to_kill} on port {port}")
            os.kill(pid_to_kill, signal.SIGKILL)
            return True
        else:
            print(f"port {port} is free")
            return False

    except Exception as e:
        print(e)
        return False


def start_vllm_server():
    kill_process_on_port(PORT)

    subprocess.run(["ldconfig"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    command = [
        sys.executable, "-m", "vllm.entrypoints.openai.api_server",
        "--model", MODEL_PATH,
        "--host", HOST,
        "--port", str(PORT),
        "--gpu-memory-utilization", "0.9",
        "--dtype", "auto",
        "--max-model-len", str(MAX_MODEL_LEN),
        "--tensor-parallel-size", str(TENSOR_PARALLEL_SIZE),
        "--enable-prefix-caching",
        "--enable-chunked-prefill",
        "--max-num-seqs", str(MAX_NUM_SEQS),
        "--max-num-batched-tokens", str(MAX_NUM_BATCHED_TOKENS)
    ]

    process = subprocess.Popen(command)
    wait_for_server()

    try:
        process.wait()
    except KeyboardInterrupt:
        print("stop server")
        process.terminate()
        process.wait()

    return process


def wait_for_server(timeout=120):
    start_time = time.time()
    while time.time() - start_time < timeout:
        try:
            resp = requests.get(f"http://{HOST}:{PORT}/v1/health", timeout=5)
            if resp.status_code == 200:
                print("server is ready")
                return True
        except requests.exceptions.RequestException:
            pass
        time.sleep(5)
    return False


if __name__ == "__main__":
    start_vllm_server()
