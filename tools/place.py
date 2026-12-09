from cityhash import CityHash64
from tree_sitter import Node


def get_label(name: str, variant: int = 0) -> str:
    return f'{name}#{variant}' if variant else name


def get_k(q):
    name = '.'.join(q.get('scopes') + [get_label(q['name'], q.get('variant', 0))])
    inputs = ','.join(q['inputs'])
    return CityHash64(f"{q['path']}:{name}({inputs})->{q['output']}")


class Place:
    """
    package: Пакет
    path: Путь к файлу
    scopes: Область видимости
    name: Имя метода
    arity: Количество аргументов функции
    inputs: Типы входных аргументов
    output: Тип возвращаемого значения
    start: Строка начала
    end: Строка конца
    trivial: Тривиальный
    variant: Порядковый номер определения с тем же именем и входами в той же
        области видимости (0 - первое). Различает функции, объявленные в
        разных ветках if/else, try/except, singledispatch и т.п.
    """

    def __init__(
            self,
            path: str,
            package: str,
            node: Node
    ):
        self.path = path
        self.package = package
        self.supers: list[str] = []

        self.name: str = ""
        self.scopes: list[str] = []

        self.arity = (0, 0)
        self.alias: str = ""
        self.variant: int = 0

        self.inputs: list[str] = []
        self.output: str = ""

        self.start = node.start_point[0]
        self.end = node.end_point[0]
        self.node = node
        node = node.prev_named_sibling
        while node:
            if node.type != "block_comment":
                break
            self.start = node.start_point[0]
            node = node.prev_named_sibling

        self.trivial = False
        self.stub: str = ""

    @property
    def label(self) -> str:
        return get_label(self.name, self.variant)

    @property
    def psn(self) -> str:
        return '.'.join([self.package] + self.scopes + [self.name])

    @property
    def ni(self) -> str:
        inputs = ','.join(self.inputs)
        return f'{self.label}({inputs})'

    @property
    def psni(self) -> str:
        name = '.'.join([self.package] + self.scopes + [self.label])
        inputs = ','.join(self.inputs)
        return f'{name}({inputs})'

    @property
    def psnio(self) -> str:
        name = '.'.join([self.package] + self.scopes + [self.label])
        inputs = ','.join(self.inputs)
        return f'{name}({inputs})->{self.output}' if self.output else f'{name}({inputs})'

    @property
    def psi(self) -> str:
        scopes = '.'.join(self.scopes)
        return f'{self.package}.{scopes}.{self.inputs}'

    @property
    def k(self) -> str:
        name = '.'.join(self.scopes + [self.label])
        inputs = ','.join(self.inputs)
        return CityHash64(f'{self.path}:{name}({inputs})->{self.output}')

    def to_json(self) -> dict[str, str | int | None | tuple]:
        return {
            "path": self.path,
            "package": self.package,
            "scopes": self.scopes,
            "name": self.name,
            "variant": self.variant,
            "inputs": self.inputs,
            "output": self.output,
            "start": self.start,
            "end": self.end,
            "trivial": self.trivial
        }

    def get_class(self) -> str:
        s = self.scopes.copy()
        while s and s[-1].isdigit():
            s.pop()
        return '.'.join([self.package] + s) if s else None

    def __str__(self):
        return self.psnio

    def __repr__(self):
        return self.psnio

    def __eq__(self, other):
        return self.psnio == other.psnio

    def __hash__(self):
        return hash(self.psnio)
