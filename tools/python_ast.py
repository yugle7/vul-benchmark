import re

import tree_sitter
import tree_sitter_python
from tree_sitter import Language, Node

from tools.java_ast import METHOD_ROLES

PYTHON_LANGUAGE = Language(tree_sitter_python.language())
PARSER = tree_sitter.Parser(PYTHON_LANGUAGE)

COMMENT_TYPES = {"comment"}
IGNORE_TYPES = {
    "import_statement",
    "import_from_statement",
    "future_import_statement",
}

STRING_TYPES = {"string", "concatenated_string"}
NUMBER_TYPES = {
    "integer",
    "float",
    "integer_literal",
    "float_literal",
    "complex_literal",
}
IDENTIFIER_TYPES = {"identifier"}

OPERATORS = {
    "+", "-", "*", "/", "//", "%", "**", "@", "=", "==", "!=", "<", ">",
    "<=", ">=", "and", "or", "not", "in", "is", "|", "&", "^", "~", "<<",
    ">>", ":=", "+=", "-=", "*=", "/=", "//=", "%=", "**=", "|=", "&=",
    "^=", ">>=", "<<=", "->", ":",
}

PYTHON_METHOD_ROLES = {
    **METHOD_ROLES,
    "eval": "SINK_COMMAND",
    "exec": "SINK_COMMAND",
    "compile": "SINK_COMMAND",
    "system": "SINK_COMMAND",
    "popen": "SINK_COMMAND",
    "call": "SINK_COMMAND",
    "run": "SINK_COMMAND",
    "getenv": "SOURCE_ENV",
    "environ": "SOURCE_ENV",
    "loads": "SINK_DESERIALIZE",
    "load": "SINK_DESERIALIZE",
    "open": "SINK_FILE",
    "read": "SOURCE_IO",
    "readline": "SOURCE_IO",
    "write": "SINK_FILE",
    "execute": "SINK_SQL",
    "executemany": "SINK_SQL",
    "raw": "SINK_SQL",
    "escape": "SANITIZER_GENERAL",
    "sanitize": "SANITIZER_GENERAL",
    "quote": "SANITIZER_GENERAL",
    "escape_string": "SANITIZER_GENERAL",
    "html_escape": "SANITIZER_XSS",
    "escape_html": "SANITIZER_XSS",
}


def _text(node: Node, source: bytes) -> str:
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _simple_type_name(value: str) -> str:
    return value.split(".")[-1]


def _role(name: str, object_text: str | None) -> str | None:
    # Python's dynamic dispatch makes object-based role hints unreliable (for
    # example ``os.system`` has an object name that is not in the Java hint
    # table).  Keep the explicit API-name mapping only.
    return PYTHON_METHOD_ROLES.get(name)


def get_s_expression(code: str, max_depth: int = 256) -> str:
    source = code.encode("utf-8")
    tree = PARSER.parse(source)

    def walk(node: Node, depth: int = 0, parent: Node | None = None,
             field: str | None = None, object_node: Node | None = None):
        if depth > max_depth:
            return f"({node.type} ...)"

        node_type = node.type

        if node_type in COMMENT_TYPES or node_type in IGNORE_TYPES:
            return None

        if node_type in STRING_TYPES:
            return "_STR_"
        if node_type in NUMBER_TYPES:
            return "_NUM_"
        if node_type in {"true", "false"}:
            return "_TRUE_" if node_type == "true" else "_FALSE_"
        if node_type in {"none", "null"}:
            return "_NULL_"
        if node_type == "ellipsis":
            return "_ELLIPSIS_"

        # Leaf handling -------------------------------------------------
        if node.child_count == 0:
            value = _text(node, source)

            if node_type in IDENTIFIER_TYPES:
                if parent is not None and parent.type == "call" and field == "function":
                    role = _role(value, _text(object_node, source) if object_node else None)
                    return role or "_CALL_"
                if parent is not None and parent.type == "attribute" and field == "attribute":
                    return "_VAR_"
                if parent is not None and (
                    parent.type == "type"
                    or (parent.type in {"typed_parameter", "function_definition",
                                        "class_definition"}
                        and field in {"return_type", "type"})
                ):
                    name = _simple_type_name(value)
                    return f"TYPE_{name}" if name in {
                        "String", "bytes", "str", "File", "Path", "Conn", "Connection"
                    } else "_TYPE_"
                return "_VAR_"

            if node_type in {"type_identifier"}:
                name = _simple_type_name(value)
                return f"TYPE_{name}" if name in {
                    "String", "bytes", "str", "File", "Path", "Conn", "Connection"
                } else "_TYPE_"

            if value in OPERATORS:
                return value

            return node_type

        # Special forms -------------------------------------------------
        if node_type == "call":
            obj_node = node.child_by_field_name("function")
            args_node = node.child_by_field_name("arguments")

            parts = ["INVOKE"]

            obj = None
            method = None
            if obj_node is not None and obj_node.type == "attribute":
                obj = obj_node.child_by_field_name("object")
                method = obj_node.child_by_field_name("attribute")
            elif obj_node is not None:
                method = obj_node

            if obj is not None:
                value = walk(obj, depth + 1, obj_node, "object")
                if value:
                    parts.append(f"(OBJECT {value})")

            if method is not None:
                text = _text(method, source)
                role = _role(text, _text(obj, source) if obj else None)
                parts.append(f"(METHOD {role or '_CALL_'})")

            if args_node is not None:
                value = walk(args_node, depth + 1, node, "arguments")
                parts.append(f"(ARGS {value})" if value else "(ARGS)")

            return f"({' '.join(parts)})"

        if node_type == "attribute":
            obj = node.child_by_field_name("object")
            parts = ["FIELD_ACCESS"]
            if obj is not None:
                value = walk(obj, depth + 1, node, "object")
                if value:
                    parts.append(f"(OBJECT {value})")
            parts.append("(FIELD _VAR_)")
            return f"({' '.join(parts)})"

        if node_type == "assignment":
            left = node.child_by_field_name("left")
            right = node.child_by_field_name("right")
            parts = ["ASSIGN"]
            if left is not None:
                value = walk(left, depth + 1, node, "left")
                if value:
                    parts.append(f"(LEFT {value})")
            if right is not None:
                value = walk(right, depth + 1, node, "right")
                if value:
                    parts.append(f"(RIGHT {value})")
            return f"({' '.join(parts)})"

        if node_type in {"augmented_assignment", "named_expression"}:
            left = node.child_by_field_name("left")
            right = node.child_by_field_name("right")
            parts = ["ASSIGN" if node_type == "augmented_assignment" else "NAMED_EXPR"]
            if left is not None:
                value = walk(left, depth + 1, node, "left")
                if value:
                    parts.append(f"(LEFT {value})")
            if right is not None:
                value = walk(right, depth + 1, node, "right")
                if value:
                    parts.append(f"(RIGHT {value})")
            return f"({' '.join(parts)})"

        if node_type == "return_statement":
            values = [_walk_child(c, depth + 1, node) for c in node.named_children]
            values = [v for v in values if v]
            return f"(RETURN (EXPR {' '.join(values)}))" if values else "(RETURN)"

        if node_type in {"if_statement", "while_statement", "for_statement"}:
            parts = [node_type]
            for i, child in enumerate(node.children):
                if not child.is_named:
                    continue
                field_name = node.field_name_for_child(i)
                value = walk(child, depth + 1, node, field_name)
                if value:
                    parts.append(f"({(field_name or 'EXPR').upper()} {value})")
            return f"({' '.join(parts)})"

        if node_type in {"binary_operator", "comparison_operator", "boolean_operator"}:
            left = node.child_by_field_name("left")
            right = node.child_by_field_name("right")
            operator = node.child_by_field_name("operator")

            if left is None and node.named_child_count >= 2:
                left, right = node.named_children[0], node.named_children[1]
            if operator is None:
                operator = next((c for c in node.children if not c.is_named), None)

            parts = [node_type.upper()]
            if left is not None:
                value = walk(left, depth + 1, node, "left")
                if value:
                    parts.append(f"(LEFT {value})")
            if operator is not None:
                parts.append(f"(OP {_text(operator, source)})")
            if right is not None:
                value = walk(right, depth + 1, node, "right")
                if value:
                    parts.append(f"(RIGHT {value})")
            return f"({' '.join(parts)})"

        if node_type in {"not_operator", "unary_operator"}:
            parts = [node_type.upper()]
            for child in node.named_children:
                value = walk(child, depth + 1, node)
                if value:
                    parts.append(f"(OPERAND {value})")
            return f"({' '.join(parts)})"

        if node_type in {"argument_list", "parameters", "list", "tuple", "set",
                         "dictionary", "list_splat", "dictionary_splat"}:
            values = [_walk_child(c, depth + 1, node) for c in node.named_children]
            values = [v for v in values if v]
            return " ".join(values)

        if node_type == "function_definition":
            parts = ["function_definition"]
            for i, child in enumerate(node.children):
                if not child.is_named:
                    continue
                field_name = node.field_name_for_child(i)
                value = walk(child, depth + 1, node, field_name)
                if value:
                    parts.append(f"({(field_name or 'BODY').upper()} {value})")
            return f"({' '.join(parts)})"

        if node_type == "class_definition":
            parts = ["class_definition"]
            for i, child in enumerate(node.children):
                if not child.is_named:
                    continue
                field_name = node.field_name_for_child(i)
                value = walk(child, depth + 1, node, field_name)
                if value:
                    parts.append(f"({(field_name or 'BODY').upper()} {value})")
            return f"({' '.join(parts)})"

        if node_type == "typed_parameter":
            parts = ["typed_parameter"]
            for i, child in enumerate(node.children):
                if not child.is_named:
                    continue
                field_name = node.field_name_for_child(i)
                value = walk(child, depth + 1, node, field_name)
                if value:
                    parts.append(f"({(field_name or 'PARAM').upper()} {value})")
            return f"({' '.join(parts)})"

        # Generic node --------------------------------------------------
        values = []
        for i, child in enumerate(node.children):
            if not child.is_named:
                value = _text(child, source)
                if value in OPERATORS:
                    values.append(value)
                continue
            field_name = node.field_name_for_child(i)
            value = walk(child, depth + 1, node, field_name)
            if not value:
                continue
            if field_name:
                values.append(f"({field_name.upper()} {value})")
            else:
                values.append(value)

        if not values:
            return node_type

        return f"({node_type} {' '.join(values)})"

    def _walk_child(child: Node, depth: int, parent: Node):
        return walk(child, depth, parent, None)

    result = walk(tree.root_node)
    if result is None:
        return ""

    return re.sub(r"\s+", " ", result).strip()
