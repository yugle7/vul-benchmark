import builtins
import os
import re
import sys
import textwrap
from collections import defaultdict

from cityhash import CityHash64

import tree_sitter
import tree_sitter_python
from tree_sitter import Language, Node

PYTHON_LANGUAGE = Language(tree_sitter_python.language())
PARSER = tree_sitter.Parser(PYTHON_LANGUAGE)

from tools.place import Place

CLASSES = 1
METHODS = 2
FIELDS = 4
CALLS = 8

MAX_SUPER_DEPTH = 16

BUILTINS = frozenset(dir(builtins))

STDLIB = frozenset(sys.stdlib_module_names)

BLOCKS = ('if ', 'elif ', 'else:', 'for ', 'while ', 'with ', 'try:', 'except',
          'finally:', 'def ', 'class ', 'async ', 'match ', 'case ')

SOURCE_ROOTS = ('src', 'lib', 'python')


def get_module(src: str, path: str) -> str:
    parts = os.path.splitext(path)[0].replace(os.sep, '/').strip('/').split('/')
    dirs, stem = parts[:-1], parts[-1]

    i = len(dirs)
    while i > 0 and os.path.isfile(f"{src}/{'/'.join(dirs[:i])}/__init__.py"):
        i -= 1

    if i == len(dirs) and dirs and dirs[0] in SOURCE_ROOTS:
        i = 1

    if stem == '__init__' and dirs[i:]:
        return '.'.join(dirs[i:])

    return '.'.join(dirs[i:] + [stem])


def get_stem(path: str) -> str:
    return os.path.splitext(os.path.basename(path))[0]


def get_package(path: str) -> str:
    return str(CityHash64(os.path.dirname(path)))


def is_trivial(block: str) -> bool:
    block = re.sub(r'"""[\s\S]*?"""', ' ', block)
    block = re.sub(r"'''[\s\S]*?'''", ' ', block)
    block = re.sub(r"#.*", " ", block).strip()

    return bool(
        re.fullmatch(r"pass", block)
        or re.fullmatch(r"\.\.\.", block)
        or re.fullmatch(r"return( [\w.]+ *\(?\)?)?", block)
        or re.fullmatch(r"self\.[\w.]+ = [\w.]+", block)
        or re.fullmatch(r"raise NotImplementedError(\(\))?", block)
        or not block
    )


def definition(node: Node) -> Node:
    if node.type == "decorated_definition":
        for child in node.named_children:
            if child.type in ("function_definition", "class_definition"):
                return child
    return node


def get_dotted(node: Node) -> list[str] | None:
    if node.type == "identifier":
        return [node.text.decode()]

    if node.type in ("attribute", "dotted_name"):
        parts = []
        for child in node.named_children:
            p = get_dotted(child)
            if p is None:
                return None
            parts += p
        return parts

    return None


def get_annotation(node: Node) -> str | None:
    for child in node.named_children:
        if child.type == "type":
            parts = get_dotted(child.named_children[0]) if child.named_children else None
            return '.'.join(parts) if parts else None
    return None


def is_header(line: str) -> bool:
    line = line.strip()
    if not line.startswith(BLOCKS):
        return False

    return re.sub(r'#.*', '', line).rstrip().endswith(':')


def not_class(scopes: list[str]) -> bool:
    return scopes[-1].endswith(')') or scopes[-1].isdigit()


def class_scopes(scopes: list[str]) -> list[str]:
    s = scopes.copy()
    while s and not_class(s):
        s.pop()
    return s


def has(flag):
    def decorator(f):
        def wrapper(self, *args, **kwargs):
            if self.flag & flag:
                return f(self, *args, **kwargs)
            return None

        return wrapper

    return decorator


class Extractor:
    def __init__(self):
        self.path: str = ""
        self.src: str = ""
        self.module: dict[str, str] = {}

        self.package: dict[str, str] = {}
        self.imports: dict[str, dict[str, str]] = {}

        self.data: dict[str, list[str]] = {}
        self.node: dict[str, Node] = {}

        self._methods: dict[str, Place] = {}
        self._classes: dict[str, Place] = {}
        self._fields: dict[str, Place] = {}

        self.classes: list[Place] = []
        self.methods: list[Place] = []
        self.paths = set()

        self.modules: dict[str, str] = {}
        self.module_psns: set[str] = set()
        self.psn_paths: dict[str, str] = {}
        self.supers: dict[str, tuple[str, list[list[str]]]] = {}
        self._supers: dict[str, list[str]] = {}
        self.bindings: dict[tuple[str, str], list[str]] = defaultdict(list)
        self.pending: list[tuple[str, str]] = []
        self.alias: dict[str, tuple[str, list[str], list[str]]] = {}
        self.import_modules: dict[str, dict[str, str]] = {}
        self.import_nodes: dict[str, list[tuple[Node, set[str]]]] = defaultdict(list)
        self.returns: dict[str, str] = {}
        self.gaps: dict[str, list[tuple[str, str, int]]] = defaultdict(list)

        self._import_psns: set[str] = set()
        self._method: Place = None
        self._class: Place = None
        self._field: Place = None

        self.callers: dict[str, list[Place]] = defaultdict(list)
        self.callees: dict[str, list[Place]] = defaultdict(list)

        self.fields: dict[str, str] = {}
        self.overload: dict[str, list[Place]] = defaultdict(list)
        self.call: Place = None

        self.scopes: list[str] = []
        self.flag: int = 0

        self.method_class: dict[str, str] = {}
        self.class_classes: dict[str, list[str]] = defaultdict(list)
        self.class_methods: dict[str, list[str]] = defaultdict(list)

    def parse(self, src: str, paths: list[str]) -> None:
        self.src = src

        for path in paths:
            with open(f"{src}/{path}", "rb") as f:
                text = f.read()

            try:
                self.data[path] = text.decode().split('\n')
            except Exception as e:
                print(e)
                continue

            tree = PARSER.parse(text)
            self.node[path] = tree.root_node
            self.package[path] = get_package(path)

        self.module = {p: get_module(src, p) for p in self.node}

        self.modules = {}
        for path, module in self.module.items():
            self.modules.setdefault(module, f'{self.package[path]}.{get_stem(path)}')

        suffixes = defaultdict(set)
        for path, module in self.module.items():
            psn = f'{self.package[path]}.{get_stem(path)}'
            parts = os.path.splitext(path)[0].replace(os.sep, '/').strip('/').split('/')
            if parts[-1] == '__init__':
                parts = parts[:-1]
            for i in range(len(parts) - 1):
                suffixes['.'.join(parts[i:])].add(psn)

        for key, psns in suffixes.items():
            if len(psns) == 1 and key.split('.')[0] not in STDLIB:
                self.modules.setdefault(key, next(iter(psns)))

        self.module_psns = set(self.modules.values())
        self.psn_paths = {
            f'{self.package[p]}.{get_stem(p)}': p for p in self.node
        }

    def find_calls(self, src: str, paths: list[str]):
        self.parse(src, paths)

        for self.path, node in self.node.items():
            self.flag = CLASSES
            self.extract(node)

        self.resolve_reexports()

        self.classes.sort(key=lambda q: q.path)
        for c in self.classes:
            if c.psn in self._classes:
                continue
            self._classes[c.psn] = c
            self.supers[c.psn] = (c.path, c.supers)
            self.paths.add(c.path)

        self.node = {p: n for p, n in self.node.items() if p in self.paths}

        for self.path, node in self.node.items():
            self.flag = METHODS | FIELDS
            self.extract(node)

        for m in self.methods:
            self.overload[m.psn].append(m)
            self._methods[m.psni] = m

        for self.path, node in self.node.items():
            self.flag = CALLS
            self.extract(node)

        for src, name in self.pending:
            for dst in self.bindings.get((src, name), []):
                self.callees[src].append(dst)
                self.callers[dst].append(src)

        self.print_gaps()
        self.print_keys()

        for m in self.methods:
            c = self.get_class(m)
            if not c:
                continue
            self.method_class[m.psni] = c
            self.class_methods[c].append(m.psni)

        for psn, c in self._classes.items():
            c = self.get_class(c)
            if c:
                self.class_classes[c].append(psn)

    def find_methods(self, src: str, paths: list[str]):
        self.parse(src, paths)

        for self.path, node in self.node.items():
            self.flag = CLASSES
            self.extract(node)

        self.resolve_reexports()

        for c in self.classes:
            if c.psn in self._classes:
                continue
            self._classes[c.psn] = c
            self.supers[c.psn] = (c.path, c.supers)

        for self.path, node in self.node.items():
            self.flag = METHODS
            self.extract(node)

    def resolve_reexports(self) -> None:
        for _ in range(MAX_SUPER_DEPTH):
            if not self.resolve_reexport():
                return

    def resolve_reexport(self) -> bool:
        paths = {f'{self.package[p]}.{get_stem(p)}': p for p in self.node}
        changed = False

        for path, imports in self.imports.items():
            for alias, psn in list(imports.items()):
                parts = psn.rsplit('.', 1)
                if len(parts) != 2:
                    continue

                owner = paths.get(parts[0])
                if owner is None or owner == path or get_stem(owner) != '__init__':
                    continue

                target = self.imports.get(owner, {}).get(parts[1])
                if target and target != psn:
                    imports[alias] = target
                    changed = True

        return changed

    def get_class(self, place: Place) -> str | None:
        s = class_scopes(place.scopes)
        psn = '.'.join([place.package] + s) if s else None
        return psn if psn in self._classes else None

    @has(FIELDS)
    def add_field(self, scopes: list[str] = None) -> None:
        if not self._field.name:
            return
        self._field.scopes = (scopes if scopes is not None else self.scopes).copy()
        self._field.output = self.get_output(self._field)
        self._fields[self._field.psn] = self._field

        if self._field.alias:
            self.alias[self._field.psn] = (self._field.path, self._field.scopes, self._field.alias)

    @has(METHODS)
    def add_method(self) -> None:
        self._method.scopes = self.scopes.copy()
        self.methods.append(self._method)

        if self._method.output:
            psn = self.find_class(self.path, self._method.scopes, self._method.output.split('.'))
            if psn:
                self.returns[self._method.psni] = psn

    @has(CLASSES)
    def add_class(self) -> None:
        self._class.scopes = self.scopes.copy()
        self.classes.append(self._class)

    def get_parent_method(self) -> str | None:
        package = self.package[self.path]
        s = self.scopes.copy()

        while s:
            psni = '.'.join([package] + s)
            if psni in self._methods:
                return psni
            s.pop()

        return None

    def get_parent_class(self) -> str:
        return '.'.join([self.package[self.path]] + class_scopes(self.scopes))

    def resolve_import(self, name: list[str]) -> str | None:
        imports = self.imports.get(self.path, {})
        n = name.copy()

        while n:
            psn = imports.get('.'.join(n))
            if psn:
                return '.'.join([psn] + name[len(n):])
            n.pop()

        return None

    def resolve_name(self, name: str) -> str | None:
        package = self.package[self.path]
        s = self.scopes.copy()

        while s:
            psn = '.'.join([package] + s + [name])
            if psn in self._classes:
                return psn
            s.pop()

        psn = self.resolve_import([name])
        if psn in self._classes:
            return psn

        return None

    def take_methods(self, name: str) -> list[Place]:
        return self.take_methods_at(self.path, self.scopes, name)

    def take_methods_at(self, path: str, scopes: list[str], name: str) -> list[Place]:
        package = self.package[path]
        s = scopes.copy()

        while s:
            if len(s) == 1 or s[-1].endswith(')'):
                methods = self.overload.get('.'.join([package] + s + [name]))
                if methods:
                    return self.take_defined(methods)
            s.pop()

        imports = self.imports.get(path, {})

        psn = imports.get(name)
        if psn:
            methods = self.overload.get(psn)
            if methods:
                return self.take_defined(methods)

        star = imports.get('*')
        if star:
            methods = self.overload.get(f'{star}.{name}')
            if methods:
                return self.take_defined(methods)

        return []

    def get_alias(self, name: str) -> tuple[str, list[str], list[str]] | None:
        s = [self.package[self.path]] + self.scopes

        while s:
            value = self.alias.get('.'.join(s + [name]))
            if value:
                return value
            s.pop()

        return None

    def take_alias_methods(self, name: str) -> list[Place]:
        value = self.get_alias(name)
        if not value:
            return []

        path, scopes, target = value

        methods = self.take_methods_at(path, scopes, target[-1]) if len(target) == 1 else []
        if methods:
            return methods

        base = self.find_class(path, scopes, target)
        return self.take_scoped_methods(base.split('.'), "__init__") if base else []

    @staticmethod
    def take_defined(methods: list[Place]) -> list[Place]:
        defined = [m for m in methods if not m.stub]
        return defined if defined else methods

    def take_scoped_methods(self, scopes: list[str], name: str) -> list[Place]:
        methods = self.overload.get('.'.join(scopes + [name]))
        if methods:
            return self.take_defined(methods)

        psn = '.'.join(scopes)
        seen = {psn}
        queue = [(psn, 0)]

        while queue:
            psn, depth = queue.pop(0)
            if depth >= MAX_SUPER_DEPTH:
                continue

            for base in self.get_supers(psn):
                if base in seen:
                    continue
                seen.add(base)

                methods = self.overload.get(f'{base}.{name}')
                if methods:
                    return self.take_defined(methods)

                queue.append((base, depth + 1))

        return []

    def find_class(self, path: str, scopes: list[str], name: list[str]) -> str | None:
        package = self.package[path]
        s = scopes.copy()

        while s:
            psn = '.'.join([package] + s + name)
            if psn in self._classes:
                return psn
            s.pop()

        psn = '.'.join([package] + name)
        if psn in self._classes:
            return psn

        imports = self.imports.get(path, {})
        n = name.copy()

        while n:
            psn = imports.get('.'.join(n))
            if psn:
                psn = '.'.join([psn] + name[len(n):])
                if psn in self._classes:
                    return psn
            n.pop()

        return None

    def get_supers(self, psn: str) -> list[str]:
        if psn in self._supers:
            return self._supers[psn]

        self._supers[psn] = []
        if psn not in self.supers:
            return self._supers[psn]

        path, names = self.supers[psn]
        scopes = self._classes[psn].scopes

        dst = []
        for name in names:
            base = self.find_class(path, scopes, name)
            if base and base != psn:
                dst.append(base)

        self._supers[psn] = dst
        return dst

    def get_field(self, name: str, scopes: list[str]) -> Place | None:
        s = scopes.copy()

        while s:
            f = self._fields.get('.'.join(s + [name]))
            if f:
                return f
            s.pop()

        psn = self.resolve_import([name])
        return self._fields.get(psn) if psn else None

    def get_field_scopes(self, name: str, scopes: list[str]) -> list[str] | None:
        f = self.get_field(name, scopes)
        if not f:
            return None

        c = self._classes.get(f.output) or self._classes.get(self.get_returned(f))
        return ([c.package] + c.scopes + [c.name]) if c else None

    def get_returned(self, place: Place) -> str:
        if not place.output:
            return ""

        for m in self.take_methods_at(place.path, place.scopes, place.output.split('.')[-1]):
            psn = self.returns.get(m.psni)
            if psn:
                return psn

        return ""

    def resolve_dotted(self, path: str, name: list[str]) -> str | None:
        mods = self.import_modules.get(path, {})

        n = name.copy()
        while n and '.'.join(n) not in mods:
            n.pop()

        if not n:
            return None

        psn = self.modules.get(mods['.'.join(n)])
        if psn is None:
            return None

        scopes = psn.split('.')
        for part in name[len(n):]:
            psn = '.'.join(scopes + [part])
            if psn in self.module_psns:
                scopes = psn.split('.')
                continue
            if psn in self._classes:
                return psn
            s = self.get_reexport_scopes('.'.join(scopes), part)
            if s is None:
                return None
            scopes = s

        return '.'.join(scopes)

    def get_output(self, place: Place) -> str:
        if not place.output:
            return ""

        name = place.output.split('.')
        package = place.package
        s = place.scopes.copy()

        while s:
            if not not_class(s):
                psn = '.'.join([package] + s + name)
                if psn in self._classes:
                    return psn
            s.pop()

        psn = '.'.join([package] + name)
        if psn in self._classes:
            return psn

        psn = self.resolve_import(name)
        if psn in self._classes:
            return psn

        psn = self.resolve_dotted(place.path, name)
        if psn:
            return psn

        return place.output

    @has(CALLS)
    def add_call(self, methods: list[Place], bound: bool = False) -> None:
        src = self.get_parent_method()
        if not src:
            return

        n = len(self.call.inputs)
        ns = (n, n + 1) if bound else (n,)

        targets = {}
        for m in methods:
            if any(m.arity[0] <= i <= m.arity[1] for i in ns):
                targets.setdefault(m.psni, m)

        for psni, m in targets.items():
            self.callees[src].append(psni)
            self.callers[psni].append(src)
            self.add_bindings(m)

        if not targets:
            self.add_gap('unresolved', self.call.name)

    @has(CALLS)
    def add_gap(self, reason: str, name: str) -> None:
        src = self.get_parent_method()
        if not src:
            return

        if reason == 'unresolved' and name in BUILTINS:
            reason = 'builtin'

        self.gaps[src].append((reason, name, self.call.start + 1))

    def print_keys(self) -> None:
        keys = defaultdict(list)
        for m in self.methods:
            keys[m.k].append(m)

        dup = {k: v for k, v in keys.items() if len(v) > 1}
        if not dup:
            return

        print('key collisions:', len(dup))
        for k, places in list(dup.items())[:5]:
            print('  ', k, ', '.join(f'{q.path}:{q.start + 1}' for q in places))

    def print_gaps(self) -> None:
        counts = defaultdict(int)
        for items in self.gaps.values():
            for reason, _, _ in items:
                counts[reason] += 1

        if counts:
            print('gaps:', ', '.join(f'{k} {v}' for k, v in sorted(counts.items())))

    @has(CALLS)
    def add_bindings(self, m: Place) -> None:
        inputs = m.inputs
        if len(inputs) > len(self.call.inputs) and inputs[:1] in (['self'], ['cls']):
            inputs = inputs[1:]

        for name, value in zip(inputs, self.call.inputs):
            if not value:
                continue

            targets = self.get_targets(value)
            if targets:
                self.bindings[(m.psni, name)].extend(targets)

    def get_targets(self, name: list[str]) -> list[str]:
        if len(name) != 1:
            return []

        methods = self.take_methods(name[0])
        if methods:
            return [m.psni for m in methods]

        scopes = self.get_class_scopes(name[0])
        if scopes:
            return [m.psni for m in self.take_scoped_methods(scopes, "__init__")]

        return []

    @has(CALLS)
    def add_pending(self, name: str) -> bool:
        src = self.get_parent_method()
        if not src:
            return False

        if name not in self._methods[src].inputs:
            return False

        self.pending.append((src, name))
        return True

    @has(CALLS)
    def extract_call(self, node: Node) -> None:
        self.call = Place(self.path, self.package[self.path], node)
        self.call.scopes = self.scopes.copy()

        function = node.child_by_field_name('function')
        arguments = node.child_by_field_name('arguments')
        if function is None or arguments is None:
            return

        self.extract_call_inputs(arguments)

        name = get_dotted(function)
        if not name:
            if not self.extract_chained_call(function):
                self.add_gap('dynamic', function.text.decode().split('\n')[0][:40])
            return

        self.call.name = name[-1]

        if len(name) == 1:
            methods = self.take_methods(self.call.name)
            if methods:
                self.add_call(methods)
                return

            methods = self.take_alias_methods(self.call.name)
            if methods:
                self.add_call(methods)
                return

            scopes = self.get_class_scopes(self.call.name)
            if scopes:
                self.add_call(self.take_scoped_methods(scopes, "__init__"), True)
            elif not self.add_pending(self.call.name):
                self.add_gap('unresolved', self.call.name)
            return

        scopes = self.extract_call_scopes(name[:-1])
        if scopes is None:
            self.add_gap('receiver', '.'.join(name))
            return

        methods = self.take_scoped_methods(scopes, self.call.name)
        if not methods:
            inner = self.take_scoped_methods(scopes + [self.call.name], "__init__")
            if inner:
                self.add_call(inner, True)
                return

            s = self.get_reexport_scopes('.'.join(scopes), self.call.name)
            if s:
                inner = self.take_scoped_methods(s, "__init__")
                if inner:
                    self.add_call(inner, True)
                    return
                methods = self.take_scoped_methods(s, self.call.name)

        self.add_call(methods, True)

    @has(CALLS)
    def extract_chained_call(self, function: Node) -> bool:
        if function.type != "attribute":
            return False

        obj = function.child_by_field_name('object')
        attribute = function.child_by_field_name('attribute')
        if obj is None or attribute is None or obj.type != "call":
            return False

        receiver = obj.child_by_field_name('function')
        name = get_dotted(receiver) if receiver is not None else None
        if not name:
            return False

        if name == ['super']:
            return self.extract_super_call(attribute.text.decode())

        scopes = self.extract_call_scopes(name)
        if scopes is None:
            psn = self.resolve_dotted(self.path, name)
            if psn in self._classes:
                c = self._classes[psn]
                scopes = [c.package] + c.scopes + [c.name]

        if scopes is None:
            for m in self.take_methods_at(self.path, self.scopes, name[-1]):
                psn = self.returns.get(m.psni)
                if psn in self._classes:
                    c = self._classes[psn]
                    scopes = [c.package] + c.scopes + [c.name]
                    break

        if scopes is None:
            return False

        self.call.name = attribute.text.decode()
        self.add_call(self.take_scoped_methods(scopes, self.call.name), True)
        return True

    @has(CALLS)
    def extract_super_call(self, name: str) -> bool:
        psn = '.'.join([self.package[self.path]] + class_scopes(self.scopes))

        for base in self.get_supers(psn):
            methods = self.take_scoped_methods(base.split('.'), name)
            if methods:
                self.call.name = name
                self.add_call(methods, True)
                return True

        return False

    def get_class_scopes(self, name: str) -> list[str] | None:
        psn = self.resolve_name(name)
        if psn is None:
            return None
        c = self._classes[psn]
        return [c.package] + c.scopes + [c.name]

    def get_reexport_scopes(self, psn: str, name: str) -> list[str] | None:
        path = self.psn_paths.get(psn)
        if path is None or get_stem(path) != '__init__':
            return None

        target = self.imports.get(path, {}).get(name)
        if not target:
            return None

        if target in self._classes:
            c = self._classes[target]
            return [c.package] + c.scopes + [c.name]

        if target in self.module_psns:
            return target.split('.')

        return None

    def extract_call_scopes(self, name: list[str]) -> list[str] | None:
        package = self.package[self.path]

        if name[0] in ('self', 'cls'):
            scopes = [package] + class_scopes(self.scopes)
            rest = name[1:]
        else:
            mods = self.import_modules.get(self.path, {})

            n = name.copy()
            while n and '.'.join(n) not in mods:
                n.pop()

            if n:
                module = mods['.'.join(n)]
                rest = name[len(n):]

                while rest and f'{module}.{rest[0]}' in self.modules:
                    module = f'{module}.{rest[0]}'
                    rest = rest[1:]

                psn = self.modules.get(module)
                if psn is None:
                    return None
                scopes = psn.split('.')
            else:
                psn = self.resolve_import(name)
                if psn in self._classes:
                    c = self._classes[psn]
                    return [c.package] + c.scopes + [c.name]

                scopes = self.get_class_scopes(name[0])
                if scopes is None:
                    scopes = self.get_field_scopes(name[0], [package] + self.scopes)
                    if scopes is None:
                        return None
                rest = name[1:]

        for part in rest:
            psn = '.'.join(scopes + [part])
            if psn in self.module_psns:
                scopes = psn.split('.')
                continue

            s = self.get_field_scopes(part, scopes)
            if s is None:
                s = self.get_reexport_scopes('.'.join(scopes), part)
            if s is None:
                return None
            scopes = s

        return scopes

    @has(CALLS)
    def extract_call_inputs(self, node: Node) -> None:
        for child in node.named_children:
            if child.type == "comment":
                continue
            self.call.inputs.append(get_dotted(child))

    def extract_method(self, node: Node) -> None:
        node, place = definition(node), node
        self._method = Place(self.path, self.package[self.path], place)

        name = node.child_by_field_name('name')
        parameters = node.child_by_field_name('parameters')
        body = node.child_by_field_name('body')

        if name is None or body is None:
            return

        self._method.name = name.text.decode()
        self._method.output = get_annotation(node) or ""
        self._method.arity = (0, 0)

        if parameters is not None:
            self.extract_method_inputs(parameters)

        self._method.trivial = is_trivial(body.text.decode())
        self._method.stub = body.text.decode().strip() == '...'
        self.add_method()
        self.extract_block(body, self._method.ni)

    @staticmethod
    def get_parameter(node: Node) -> tuple[str, bool]:
        if node.type in ("list_splat_pattern", "dictionary_splat_pattern"):
            kids = node.named_children
            return (kids[0].text.decode() if kids else node.text.decode()), True

        if node.type == "identifier":
            return node.text.decode(), False

        kids = node.named_children
        if kids:
            return Extractor.get_parameter(kids[0])

        return node.text.decode(), False

    def extract_method_inputs(self, node: Node) -> None:
        self._method.inputs = []
        types = []
        low = high = 0

        for child in node.named_children:
            if child.type in ("comment", "keyword_separator", "positional_separator"):
                continue

            name, splat = self.get_parameter(child)
            self._method.inputs.append(name)

            if splat:
                high = 1 << 30
                continue

            if child.type in ("identifier", "typed_parameter"):
                low += 1

            if high < 1 << 30:
                high += 1

            type = get_annotation(child)
            if type:
                types.append((name, type))

        self._method.arity = (low, high)
        self.add_inputs(node, types)

    @has(FIELDS)
    def add_inputs(self, node: Node, types: list[tuple[str, str]]) -> None:
        scopes = self.scopes + [self._method.ni]

        for name, type in types:
            place = Place(self.path, self.package[self.path], node)
            place.name = name
            place.scopes = scopes
            place.output = type
            place.output = self.get_output(place)
            place.alias = None
            self._fields[place.psn] = place

    def extract_class(self, node: Node) -> None:
        node, place = definition(node), node
        self._class = Place(self.path, self.package[self.path], place)
        self._class.supers = self.extract_supers(node)

        name = node.child_by_field_name('name')
        if name is None:
            return

        self._class.name = name.text.decode()
        self.add_class()

        body = node.child_by_field_name('body')
        if body is not None:
            self.extract_class_body(body)

    @staticmethod
    def extract_supers(node: Node) -> list[list[str]]:
        dst = []

        supers = node.child_by_field_name('superclasses')
        if supers is None:
            return dst

        for child in supers.named_children:
            name = get_dotted(child)
            if name:
                dst.append(name)

        return dst

    def extract_class_body(self, node: Node) -> None:
        self.scopes.append(self._class.name)

        for child in node.named_children:
            self.extract_node(child)

        self.scopes.pop()

    def extract_block(self, node: Node, scope: str = None) -> None:
        if scope:
            self.scopes.append(scope)

        for child in node.named_children:
            self.extract_node(child)

        if scope:
            self.scopes.pop()

    def extract_node(self, node: Node) -> None:
        d = definition(node)

        if d.type == "function_definition":
            self.extract_method(node)
            return
        if d.type == "class_definition":
            self.extract_class(node)
            return

        if node.type == "call":
            self.extract_call(node)
        elif node.type == "expression_statement":
            self.extract_statement(node)
            return
        elif node.type == "as_pattern":
            self.extract_as_pattern(node)
        elif node.type == "block":
            self.extract_block(node)
            return

        for child in node.named_children:
            self.extract_node(child)

    def extract_statement(self, node: Node) -> None:
        for child in node.named_children:
            if child.type in ("assignment", "augmented_assignment"):
                self.extract_field(child)
            else:
                self.extract_node(child)

    @has(FIELDS | CALLS)
    def extract_as_pattern(self, node: Node) -> None:
        kids = node.named_children
        if len(kids) < 2 or kids[1].type != "as_pattern_target":
            return

        target = kids[1].named_children
        name = get_dotted(target[0]) if target else None
        if not name or len(name) != 1:
            return

        self._field = Place(self.path, self.package[self.path], node)
        self._field.name = name[0]
        self._field.alias = None

        value = kids[0]
        if value.type == "call":
            function = value.child_by_field_name('function')
            parts = get_dotted(function) if function is not None else None
            self._field.output = '.'.join(parts) if parts else ""
        else:
            parts = get_dotted(value)
            if not parts:
                return

            if node.parent is not None and node.parent.type == "except_clause":
                self._field.output = '.'.join(parts)
            else:
                self._field.alias = parts

        self.add_field()

    @has(FIELDS | CALLS)
    def extract_field(self, node: Node) -> None:
        self._field = Place(self.path, self.package[self.path], node)

        left = node.child_by_field_name('left')
        right = node.child_by_field_name('right')
        type = node.child_by_field_name('type')

        self._field.alias = get_dotted(right) if right is not None and right.type in ("identifier", "attribute") else None

        if right is not None:
            self.extract_node(right)

        if left is None:
            return

        name = get_dotted(left)
        scopes = None

        if not name:
            return
        if len(name) == 1:
            self._field.name = name[0]
        elif name[0] in ('self', 'cls') and len(name) == 2:
            self._field.name = name[1]
            scopes = class_scopes(self.scopes)
        else:
            return

        if type is not None:
            parts = get_dotted(type.named_children[0]) if type.named_children else None
            self._field.output = '.'.join(parts) if parts else ""
        elif right is not None and right.type == "call":
            function = right.child_by_field_name('function')
            parts = get_dotted(function) if function is not None else None
            self._field.output = '.'.join(parts) if parts else ""

        self.add_field(scopes)

    def extract_imports(self, node: Node, top: bool = True) -> None:
        if node.type in ("import_statement", "import_from_statement"):
            self.extract_import(node)
            if top:
                self.import_nodes[self.path].append((node, self._import_psns))
            return

        if not top:
            return

        for child in node.named_children:
            if child.type in ("function_definition", "decorated_definition"):
                continue
            self.extract_imports(child)

    def extract_import(self, node: Node) -> None:
        imports = self.imports[self.path]
        mods = self.import_modules[self.path]
        self._import_psns = set()

        if node.type == "import_statement":
            for child in node.named_children:
                if child.type == "aliased_import":
                    name = get_dotted(child.child_by_field_name('name'))
                    alias = child.child_by_field_name('alias').text.decode()
                elif child.type == "dotted_name":
                    name = get_dotted(child)
                    alias = '.'.join(name) if name else None
                else:
                    continue

                if not name or not alias:
                    continue

                full = '.'.join(name)
                psn = self.modules.get(full)
                if psn:
                    imports[alias] = psn
                    mods[alias] = full
                    self._import_psns.add(psn)

                if len(name) > 1:
                    psn = self.modules.get(name[0])
                    if psn:
                        imports.setdefault(name[0], psn)
                        mods.setdefault(name[0], name[0])
                        self._import_psns.add(psn)
            return

        module = node.child_by_field_name('module_name')
        if module is None:
            return

        prefix = self.get_relative(module)
        if prefix is None:
            return

        for child in node.named_children:
            if child is module:
                continue

            if child.type == "wildcard_import":
                psn = self.modules.get(prefix) if prefix else None
                if psn:
                    imports['*'] = psn
                    self._import_psns.add(psn)
                continue

            if child.type == "aliased_import":
                name = get_dotted(child.child_by_field_name('name'))
                alias = child.child_by_field_name('alias').text.decode()
            elif child.type == "dotted_name":
                name = get_dotted(child)
                alias = '.'.join(name) if name else None
            else:
                continue

            if not name or not alias:
                continue

            full = f'{prefix}.' + '.'.join(name) if prefix else '.'.join(name)
            psn = self.modules.get(full)
            if psn:
                imports[alias] = psn
                self._import_psns.add(psn)
                if full in self.modules:
                    mods[alias] = full
                continue

            psn = self.modules.get(prefix)
            if psn:
                imports[alias] = f'{psn}.' + '.'.join(name)
                self._import_psns.add(psn)

    def get_relative(self, node: Node) -> str | None:
        if node.type == "dotted_name":
            parts = get_dotted(node)
            return '.'.join(parts) if parts else None

        if node.type != "relative_import":
            return None

        text = node.text.decode()
        up = len(text) - len(text.lstrip('.'))
        tail = text[up:]

        module = self.module[self.path].split('.')
        base = module if get_stem(self.path) == '__init__' else module[:-1]
        if up - 1 > len(base):
            return None
        base = base[:len(base) - (up - 1)] if up > 1 else base

        return '.'.join(base + ([tail] if tail else []))

    def extract(self, node: Node) -> None:
        if self.flag & CLASSES:
            self.imports[self.path] = {}
            self.import_modules[self.path] = {}

            self._class = Place(self.path, self.package[self.path], node)
            self._class.name = get_stem(self.path)
            self._class.supers = []
            self.add_class()

            for child in node.named_children:
                self.extract_imports(child)

        self.scopes.append(get_stem(self.path))

        for child in node.named_children:
            self.extract_node(child)

        self.scopes.pop()

    def get_snippet(self, place: Place):
        data = self.data[place.path]
        dst = "\n".join(data[i] for i in range(place.start, place.end + 1))

        scopes = []
        for s in place.scopes[1:]:
            if s.isdigit():
                continue
            scopes.append(f"def {s[:-1]}):" if s.endswith(')') else f"class {s}:")

        if not scopes:
            return textwrap.dedent(dst)

        i = 0
        while i < len(dst) and dst[i] == ' ':
            i += 1
        d = ' ' * (i // len(scopes)) or '    '

        start = [f"{d * i}{s}" for i, s in enumerate(scopes)]

        return "\n".join(start + [dst])

    def drop(self, selected: dict, place: Place, keep: list[Place], holders: list[Place]) -> None:
        s = selected.get(place.path)
        if s is None:
            return

        for q in keep:
            if q.path == place.path and place.start <= q.start and q.end <= place.end:
                return

        for q in holders:
            if q.path == place.path and q.start <= place.start and place.end <= q.end:
                return

        for k in range(place.start, place.end + 1):
            s[k] = 0

    def add_headers(self, selected: dict) -> None:
        for path, mask in selected.items():
            data = self.data[path]

            for i, flag in enumerate(list(mask)):
                if not flag or not data[i].strip():
                    continue

                indent = len(data[i]) - len(data[i].lstrip())
                for j in range(i - 1, -1, -1):
                    if not data[j].strip() or indent == 0:
                        continue

                    outer = len(data[j]) - len(data[j].lstrip())
                    if outer >= indent:
                        continue

                    indent = outer
                    if is_header(data[j]):
                        mask[j] = 1

    def trim_headers(self, selected: dict) -> None:
        for path, mask in selected.items():
            data = self.data[path]
            changed = True

            while changed:
                changed = False
                for i, flag in enumerate(mask):
                    if not flag or not is_header(data[i]):
                        continue

                    indent = len(data[i]) - len(data[i].lstrip())
                    if self.has_body(mask, data, i, indent):
                        continue

                    mask[i] = 0
                    changed = True

    @staticmethod
    def has_body(mask: list, data: list, i: int, indent: int) -> bool:
        for j in range(i + 1, len(mask)):
            if not mask[j] or not data[j].strip():
                continue
            return len(data[j]) - len(data[j].lstrip()) > indent

        return False

    def get_psn_path(self, psn: str) -> str | None:
        m = self._methods.get(psn)
        if m:
            return m.path

        c = self._classes.get(psn)
        if c:
            return c.path

        return self.psn_paths.get(psn)

    def drop_imports(self, selected: dict, keep_paths: set[str]) -> None:
        for path in selected:
            for node, psns in self.import_nodes.get(path, []):
                if any(self.get_psn_path(p) in keep_paths for p in psns):
                    continue

                s = selected[path]
                for k in range(node.start_point[0], node.end_point[0] + 1):
                    s[k] = 0

    def get_context(self, place: Place):
        callers = self.callers.get(place.psni, [])
        callees = self.callees.get(place.psni, [])

        methods = {place.psni}
        classes = set()

        c = self.method_class.get(place.psni)
        if c:
            classes.add(c)

        paths = []
        for psni in callees:
            m = self._methods[psni]
            methods.add(m.psni)
            c = self.method_class.get(psni)
            if c:
                classes.add(c)
            if m.path != place.path and m.path not in paths:
                paths.append(m.path)

        paths.append(place.path)

        for psni in callers:
            m = self._methods[psni]
            methods.add(psni)
            c = self.method_class.get(psni)
            if c:
                classes.add(c)
            if m.path != place.path and m.path not in paths:
                paths.append(m.path)

        selected = {}
        for p in paths:
            selected[p] = [0] * len(self.data[p])

        holders = [self._methods[psni] for psni in methods]
        keep = [self._classes[psn] for psn in classes] + holders

        for psn in classes:
            c = self._classes[psn]
            if c.path not in selected:
                print(c.path)
                continue
            s = selected[c.path]
            for k in range(c.start, c.end + 1):
                s[k] = 1

        for psn in classes:
            if self._classes[psn].path not in selected:
                continue

            for inner in self.class_classes.get(psn, []):
                if inner not in classes:
                    self.drop(selected, self._classes[inner], keep, holders)

            for psni in self.class_methods[psn]:
                if psni not in methods:
                    self.drop(selected, self._methods[psni], keep, holders)

        self.drop_imports(selected, set(paths))
        self.add_headers(selected)
        self.trim_headers(selected)

        data = []
        for p in paths:
            data.append("\n".join(d.rstrip() for s, d in zip(selected[p], self.data[p]) if s))

        return re.sub(r"\n\n\n+", "\n\n", "\n\n".join(data))


if __name__ == '__main__':
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'test', 'python_extractor')

    extractor = Extractor()
    extractor.find_calls(src, ["main.py"])

    print("\nFUNCTIONS:\n")
    for method in extractor.methods:
        print(method.to_json())

    print("\nCONTEXT:\n")

    for method in extractor.methods:
        print(method.psni)
        print(extractor.get_context(method))

    paths = [
        'project/main.py',
        'project/pkg/__init__.py',
        'project/pkg/base.py',
        'project/pkg/util.py',
        'project/pkg/impl.py',
    ]

    extractor = Extractor()
    extractor.find_calls(src, paths)

    print("\nPROJECT FUNCTIONS:\n")
    for method in extractor.methods:
        print(method.to_json())

    print("\nPROJECT CONTEXT:\n")

    for method in extractor.methods:
        print(method.psni)
        print(extractor.get_context(method))
