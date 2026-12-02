from pkg.base import Base, make_base
from pkg import Base as Reexported
from pkg.util import apply_func, util_func
import pkg.base as pb
import pkg.impl

from pkg.impl import Sub


def run():
    a = Base("x").greet()
    b = Reexported.create("y").greet()
    c = pb.make_base().greet()
    d = pkg.impl.Sub("z").greet()
    e = Sub("w").build()
    f = util_func(1)
    g = apply_func(util_func)
    h = pkg.impl.process(Reexported("v"))
    i = make_base().greet()
    return a + b + c + d + e + f + g + h + i
