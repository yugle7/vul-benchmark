class Base:
    def __init__(self, name):
        self.name = name

    def greet(self):
        return f"hello {self.name}"

    @classmethod
    def create(cls, name):
        return cls(name)


def make_base() -> Base:
    return Base("default")
