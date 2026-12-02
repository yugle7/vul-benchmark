import os
from x import X


def global_function(x):
    return helper(x)


def helper(x):
    return x + 1


class A:
    value = 1

    def foo(self, x):
        self.bar(x)
        return global_function(x)

    def bar(self, x):
        return x


class B(A):
    def baz(self):
        self.foo(1)


class Outer:
    class Inner:
        def inner(self):
            return helper(1)


def outer():
    def nested():
        return helper(2)

    return nested()