python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip3 install -r requirements.txt
export PYTHONPATH=/qwarium/home/ext.gyuzhakov/dataset

/qwarium-binaries/qwarium-agent proc spawn -- python3 main.py > main.log 2>&1