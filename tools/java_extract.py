import re
from collections import defaultdict

from cityhash import CityHash64

import tree_sitter
import tree_sitter_java
from tree_sitter import Language, Node

JAVA_LANGUAGE = Language(tree_sitter_java.language())
PARSER = tree_sitter.Parser(JAVA_LANGUAGE)

from .place import Place

CLASSES = 1
METHODS = 2
FIELDS = 4
CALLS = 8


def is_trivial(block: str) -> bool:
    block = re.sub(r"/\*.*?\*/", " ", block, flags=re.DOTALL)
    block = re.sub(r"//.*", " ", block)[1:-1].strip()

    return bool(
        re.fullmatch(r"return [\w.]+ *\(?\)? *;", block)
        or re.fullmatch(r"super\([^)]*\) *;", block)
        or re.fullmatch(r"this\.[\w.]+ = [\w.]+;", block)
        or not block
    )


def get_type(node: Node) -> str | None:
    for child in node.named_children:
        if child.text and child.type in (
                "type_identifier",
                "primitive_type",
                "integral_type",
                "scoped_type_identifier",
        ):
            return child.text.decode()
    return None


def not_class(scopes: list[str]) -> bool:
    return scopes[-1].endswith(')') or scopes[-1].isdigit()


def has(flag):
    def decorator(f):
        def wrapper(self, *args, **kwargs):
            if self.flag & flag:
                f(self, *args, **kwargs)

        return wrapper

    return decorator


class Extractor:
    def __init__(self):
        self.path: str = ""

        self.package: dict[str, str] = {}
        self.imports: dict[str, list[str]] = {}

        self.data: dict[str, list[str]] = {}
        self.node: dict[str, Node] = {}

        self._methods: dict[str, Place] = {}
        self._classes: dict[str, Place] = {}
        self._fields: dict[str, Place] = {}

        self.classes: list[Place] = []
        self.methods: list[Place] = []
        self.paths = set()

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

    def find_calls(self, src: str, paths: list[str]):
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

        for self.path, node in self.node.items():
            self.flag = CLASSES
            self.extract(node)

        self.classes.sort(key=lambda q: q.path)
        for c in self.classes:
            if c.psn in self._classes:
                continue
            self._classes[c.psn] = c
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

        for m in self.methods:
            c = m.get_class()
            assert c
            self.method_class[m.psni] = c
            self.class_methods[c].append(m.psni)

        for psn, c in self._classes.items():
            c = c.get_class()
            if c:
                self.class_classes[c].append(psn)

    def find_methods(self, src: str, paths: list[str]):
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

        for self.path, node in self.node.items():
            self.flag = CLASSES
            self.extract(node)

        for self.path, node in self.node.items():
            self.flag = METHODS
            self.extract(node)

    @has(FIELDS)
    def add_field(self) -> None:
        self._field.scopes = self.scopes.copy()
        self._field.output = self.get_output(self._field)
        self._fields[self._field.psn] = self._field

    @has(METHODS)
    def add_method(self) -> None:
        self._method.scopes = self.scopes.copy()
        self._method.output = self.get_output(self._method)
        self.methods.append(self._method)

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
        package = self.package[self.path]
        s = self.scopes.copy()

        while s and not_class(s):
            s.pop()

        return '.'.join([package] + s)

    def take_methods(self, name: str) -> list[Place]:
        package = self.package[self.path]
        s = self.scopes.copy()

        while s:
            if not not_class(s):
                methods = self.overload.get('.'.join([package] + s + [name]))
                if methods:
                    return methods
            s.pop()

        return []

    @has(CALLS)
    def add_call(self) -> None:
        src = self.get_parent_method()
        if not src:
            return

        methods = []
        inputs = self.call.inputs

        for m in self.take_methods(self.call.name):
            if len(m.inputs) == len(inputs):
                d = sum(bool(b) and a != b for a, b in zip(m.inputs, inputs))
                methods.append((d, m.psni))

        if not methods:
            return

        D = max(methods)[0]
        for d, dst in methods:
            if d == D:
                self.callees[src].append(dst)
                self.callers[dst].append(src)

    @has(CLASSES)
    def add_class(self) -> None:
        self._class.scopes = self.scopes.copy()
        self.classes.append(self._class)

    @has(METHODS | FIELDS | CALLS)
    def extract_method(self, node: Node) -> None:
        self._method = Place(self.path, self.package[self.path], node)

        for child in node.named_children:
            if child.type.startswith('type_') or child.type.endswith('_type'):
                self._method.output = child.text.decode()
            elif child.type == "identifier":
                self._method.name = child.text.decode()
            elif child.type == "formal_parameters":
                self.extract_method_inputs(child)
            elif child.type in ('block', 'constructor_body'):
                block = child.text.decode()
                self._method.trivial = is_trivial(block)
                self.add_method()
                self.extract_block(child, self._method.ni)

    def extract_method_inputs(self, node: Node) -> None:
        self._method.inputs = []

        for child in node.children:
            if child.type == 'formal_parameter':
                self.extract_method_input(child)

    def extract_method_input(self, node: Node) -> None:
        for child in node.named_children:
            if 'type' in child.type.split('_'):
                type = child.text.decode()
                self._method.inputs.append(type)
                return

        raise NotImplementedError

    def extract_class_body(self, node: Node) -> None:
        self.scopes.append(self._class.name)

        for child in node.named_children:
            if child.type in ("constructor_declaration", "method_declaration"):
                self.extract_method(child)
            elif child.type == 'field_declaration':
                self.extract_field(child)
            elif child.type == 'class_declaration':
                self.extract_class(child)

        self.scopes.pop()

    # noinspection PyUnresolvedReferences
    def extract_class(self, node: Node) -> None:
        self._class = Place(self.path, self.package[self.path], node)

        for child in node.named_children:
            if child.type == 'identifier':
                self._class.name = child.text.decode()
                self.add_class()
            elif child.type == 'formal_parameters':
                self.extract_record_fields(child)
            elif child.type == 'class_body':
                self.extract_class_body(child)

    def extract_record_field(self, node: Node) -> None:
        self._field = Place(self.path, self.package[self.path], node)

        for child in node.named_children:
            if child.type.startswith('type_') or child.type.endswith('_type'):
                self._field.output = child.text.decode()
            elif child.type == 'identifier':
                self._field.name = child.text.decode()

        self.add_field()

    @has(FIELDS)
    def extract_record_fields(self, node: Node) -> None:
        self.scopes.append(self._class.name)

        for child in node.named_children:
            if child.type == 'formal_parameter':
                self.extract_record_field(child)

        self.scopes.pop()

    def extract_block(self, node: Node, scope: str = None) -> None:
        self.scopes.append(scope if scope else str(len(self.scopes)))

        for child in node.named_children:
            if child.type == 'method_invocation':
                self.extract_call(child)
            if child.type == 'local_variable_declaration':
                self.extract_field(child)
            else:
                self.extract_block(child)

        self.scopes.pop()

    def extract_field_declaration(self, node: Node) -> None:
        for child in node.named_children:
            if child.type == 'method_invocation':
                self.extract_call(child)
            elif child.type == 'identifier':
                self._field.name = child.text.decode()
                break

    @has(FIELDS | CALLS)
    def extract_field(self, node: Node) -> None:
        self._field = Place(self.path, self.package[self.path], node)

        for child in node.named_children:
            if child.type.startswith('type_') or child.type.endswith('_type'):
                self._field.output = child.text.decode()
            elif child.type == 'identifier':
                self._field.name = child.text.decode()
            elif child.type == 'variable_declarator':
                self.extract_field_declaration(child)

        self.add_field()

    @has(CALLS)
    def extract_call(self, node: Node) -> None:
        self.call = Place(self.path, self.package[self.path], node)
        self.call.scopes = self.scopes.copy()

        for child in node.named_children:
            if child.type == 'field_access':
                if not self.extract_call_scopes(child):
                    return
            elif child.type == 'identifier':
                self.call.name = child.text.decode()
            elif child.type == 'argument_list':
                self.extract_call_inputs(child)
                self.add_call()

    @has(CALLS)
    def get_field_scopes(self, name: str, scopes: list[str]) -> list[str] | None:
        package = self.package[self.path]
        while scopes:
            f = self._fields.get('.'.join([package] + scopes + [name]))
            c = f and self._classes.get(f.output)
            if c:
                return c.scopes + [c.name]
            scopes.pop()

        for i in self.imports[self.path]:
            if i.endswith('.' + name):
                f = self._fields.get(i)
                c = f and self._classes.get(f.output)
                if c:
                    return c.scopes + [c.name]
        return None

    @has(CALLS)
    def extract_call_scopes(self, node: Node) -> bool:
        scopes = self.call.scopes

        for child in node.named_children:
            if child.type == 'identifier':
                name = child.text.decode()
                scopes = self.get_field_scopes(name, scopes)
                if not scopes:
                    return False

        self.call.scopes = scopes
        return True

    @has(CALLS)
    def extract_call_inputs(self, node: Node) -> None:
        for child in node.named_children:
            if child.type.endswith('_comment'):
                continue
            self.call.inputs.append(self.get_type(child))

    def get_field_type(self, name: str) -> str:
        package = self.package[self.path]
        s = self.scopes.copy()
        while s:
            f = self._fields.get('.'.join([package] + s + [name]))
            if f:
                return f.output
            s.pop()

        for i in self.imports[self.path]:
            if i.endswith('.' + name):
                f = self._fields.get(i)
                if f:
                    return f.output
        return ""

    def get_output(self, place: Place) -> str:
        s = place.scopes.copy()

        while s:
            if not not_class(s):
                psn = '.'.join([place.package] + s + [place.output])
                if psn in self._classes:
                    return psn
            s.pop()

        psn = f'{place.package}.{place.output}'
        if psn in self._classes:
            return psn

        for i in self.imports[place.path]:
            if i.endswith('.'):
                psn = i + place.output
                if psn in self._classes:
                    return psn

        o = place.output.split('.')
        while o:
            for i in self.imports[place.path]:
                if i.endswith('.'.join(o)):
                    psn = i.removesuffix('.'.join(o)) + place.output
                    if psn in self._classes:
                        return psn
            o.pop()

        return place.output

    def get_type(self, node: Node) -> str:
        if node.type.endswith("_integer_literal"):
            return "int"
        elif node.type.endswith("_floating_point_literal"):
            return "float"
        elif node.type == "string_literal":
            return "String"
        elif node.type == "character_literal":
            return "char"
        elif node.type == "null_literal":
            return "void"
        elif node.type == "class_literal":
            return node.text.decode()
        elif node.type == "true" or node.type == "false":
            return "boolean"
        elif node.type == "lambda_expression":
            return "lambda"
        elif node.type == 'identifier':
            return self.get_field_type(node.text.decode())
        elif node.type == 'this':
            return self.get_parent_class()
        elif node.type == "cast_expression":
            return get_type(node)
        elif node.type == "object_creation_expression":
            return get_type(node)
        elif node.type == "array_creation_expression":
            # raise NotImplementedError
            return ''
        elif node.type == "array_access":
            # raise NotImplementedError
            return ''
        elif node.type == "field_access":
            # raise NotImplementedError
            return ''
        elif node.type == "method_reference":
            # raise NotImplementedError
            return ''
        elif node.type == "method_invocation":
            # raise NotImplementedError
            return ''
        elif node.type == "unary_expression":
            # raise NotImplementedError
            return ''
        elif node.type == "binary_expression":
            # raise NotImplementedError
            return ''
        elif node.type == "ternary_expression":
            # raise NotImplementedError
            return ''
        elif node.type == "instanceof_expression":
            # raise NotImplementedError
            return ''
        elif node.type == "parenthesized_expression":
            # raise NotImplementedError
            return ''
        elif node.type == "update_expression":
            # raise NotImplementedError
            return ''
        elif node.type == "assignment_expression":
            # raise NotImplementedError
            return ''
        elif node.type == "switch_expression":
            # raise NotImplementedError
            return ''

        print(node.type)
        # raise NotImplementedError
        return ''

    def extract_import(self, node: Node):
        i = ''
        for child in node.children:
            if child.type in ('identifier', 'scoped_identifier'):
                assert not i
                i = child.text.decode()
            elif child.type == 'asterisk':
                assert i
                i += '.'

        assert i
        self.imports[self.path].append(i)

    def extract_package(self, node: Node) -> None:
        for child in node.children:
            if child.type == 'scoped_identifier':
                self.package[self.path] = child.text.decode()

    def extract(self, node: Node):
        if self.flag & CLASSES:
            self.package[self.path] = str(CityHash64(self.path))
            self.imports[self.path] = []

            for child in node.children:
                if child.type == "package_declaration":
                    self.extract_package(child)

                elif child.type == "import_declaration":
                    self.extract_import(child)

                elif child.type in ("class_declaration", "record_declaration"):
                    self.extract_class(child)
        else:
            for child in node.children:
                if child.type in ("class_declaration", "record_declaration"):
                    self.extract_class(child)

    def get_snippet(self, place: Place):
        data = self.data[place.path]
        dst = "\n".join(data[i] for i in range(place.start, place.end + 1))

        def get_scope(s: str) -> str:
            return s and (f'public class {s} ' if s[0].isupper() else f'public void {s}() ')

        scopes = [get_scope(s) for s in place.scopes]
        if not scopes:
            return dst

        i = 0
        while i < len(dst) and dst[i] == ' ':
            i += 1
        d = ' ' * (i // len(scopes))

        start = [f"{d * i}{s}{{" for i, s in enumerate(scopes)]
        end = [f"{d * i}}}" for i in reversed(range(len(scopes)))]

        return "\n\n".join(start + [dst] + end)

    def get_context(self, place: Place):
        callers = self.callers.get(place.psni, [])
        callees = self.callees.get(place.psni, [])

        methods = {place.psni}
        c = self.method_class[place.psni]
        classes = {c}

        paths = []
        for psni in callees:
            m = self._methods[psni]
            methods.add(m.psni)
            c = self.method_class[psni]
            classes.add(c)
            if m.path != place.path and m.path not in paths:
                paths.append(m.path)

        paths.append(place.path)

        for psni in callers:
            m = self._methods[psni]
            methods.add(psni)
            c = self.method_class[psni]
            classes.add(c)
            if m.path != place.path and m.path not in paths:
                paths.append(m.path)

        selected = {}
        for p in paths:
            selected[p] = [0] * len(self.data[p])

        for psn in classes:
            c = self._classes[psn]
            p = c.path
            if p not in selected:
                print(p)
                continue
            s = selected[p]
            for k in range(c.start, c.end + 1):
                s[k] = 1
            for psn in self.class_classes.get(psn, []):
                if psn not in classes:
                    c = self._classes[psn]
                    if c.path != p:
                        print(p, '->', c.path)
                        continue
                    for k in range(c.start, c.end + 1):
                        s[k] = 0

        for psn in classes:
            c = self._classes[psn]
            p = c.path
            if p not in selected:
                print(p)
                continue
            s = selected[p]
            for psni in self.class_methods[psn]:
                if psni not in methods:
                    m = self._methods[psni]
                    if m.path != p:
                        print(p, '->', m.path)
                        continue
                    for k in range(m.start, m.end + 1):
                        s[k] = 0

        data = []
        for p in paths:
            data.append("\n".join(d.rstrip() for s, d in zip(selected[p], self.data[p]) if s))

        return re.sub(r"\n\n\n+", "\n\n", "\n\n".join(data))
