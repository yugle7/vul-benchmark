import json
import zipfile
import xml.etree.ElementTree as ElementTree

import requests

from tools.const import DATA_DIR, print_module
from tools.utils import mkdir

src = f'{DATA_DIR}/tmp/cwec_latest.xml.zip'
url = 'https://cwe.mitre.org/data/xml/cwec_latest.xml.zip'


@print_module
def main():
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()

        with open(src, 'wb') as f:
            f.write(response.content)

    except requests.exceptions.RequestException as e:
        print(e)
        return

    with zipfile.ZipFile(src, 'r') as f:
        f.extractall(f'{DATA_DIR}/tmp/.')
        dst = f'{DATA_DIR}/tmp/{f.namelist()[0]}'

    try:
        tree = ElementTree.parse(dst)
        root = tree.getroot()

        ns = {'cwe': 'http://cwe.mitre.org/cwe-7'}

        work_dir = f'{DATA_DIR}/src/MIRTE'
        mkdir(work_dir)

        for w in root.findall('.//cwe:Weakness', ns):
            description = w.find('cwe:Description', ns)
            with open(f'{work_dir}/{w.get("ID")}.json', 'w') as f:
                print(w.get('ID'))
                json.dump({
                    'cwe_id': w.get('ID'),
                    'name': w.get('Name'),
                    'description': (description is not None and description.text) or ''
                }, f)

    except ElementTree.ParseError as e:
        print(e)


if __name__ == '__main__':
    main()
