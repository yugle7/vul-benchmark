from .base import Base, make_base


class Sub(Base):
    def greet(self):
        base = super().greet()
        return f"{base} (sub)"

    def build(self):
        return make_base().greet()


def process(cfg: Base):
    return cfg.greet()
