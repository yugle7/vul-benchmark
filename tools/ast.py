from tools import java_ast, python_ast


def get_S(language):
    if language == "java":
        return java_ast.get_s_expression
    if language == "python":
        return python_ast.get_s_expression
    raise NotImplementedError
