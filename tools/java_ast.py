import re

import tree_sitter
import tree_sitter_java
from tree_sitter import Language

JAVA_LANGUAGE = Language(tree_sitter_java.language())
PARSER = tree_sitter.Parser(JAVA_LANGUAGE)


OPERATORS = {
    "+", "-", "*", "/", "%", "=", "==", "!=", "<", ">", "<=", ">=",
    "&&", "||", "!", "?", ":", "++", "--", "+=", "-=", "*=", "/=", "%=",
    "&", "|", "^", "~", '&=', '|=', '^=', "<<", ">>", ">>>",  ">>>=", "<<=", ">>="
}

NUMBER_TYPES = {
    "decimal_integer_literal",
    "hex_integer_literal",
    "octal_integer_literal",
    "binary_integer_literal",
    "decimal_floating_point_literal",
    "hex_floating_point_literal"
}

STRING_TYPES = {
    "string_literal",
}

IDENTIFIER_TYPES = {
    "identifier",
    "type_identifier"
}

PRIMITIVE_TYPES = {
    "void_type",
    "boolean_type",
    "integral_type",
    "floating_point_type",
    "char_type",
    # "byte_type",
    # "short_type",
    # "int_type",
    # "long_type",
    # "float_type",
    # "double_type",
}

COMMENT_TYPES = {
    "comment",
    "line_comment",
    "block_comment",
}

IGNORE_TYPES = {
    "import_declaration",
    "package_declaration"
}

MODIFIER_TYPES = {
    "modifiers",
    "modifier",
}

MODIFIER_KEYWORDS = {
    "public", "protected", "private",
    "static", "final", "abstract",
    "synchronized", "native", "transient",
    "volatile", "strictfp", "default",
}

ANNOTATION_TYPES = {
    "annotation",
    "marker_annotation",
}

IMPORTANT_TYPES = {
    "String",
    "File",
    "Path",
    "Socket",
    "URL",
    "URI",
    "Runtime",
    "Process",
    "ProcessBuilder",
    "PreparedStatement",
    "Statement",
    "Connection",
    "ResultSet",
    "HttpServletRequest",
    "HttpServletResponse",
    "InputStream",
    "OutputStream",
    "Reader",
    "Writer",
    "BufferedReader",
    "Class",
    "Object",
    "Throwable",
    "Exception",
    "Files",
    "Paths",
    "HttpClient",
    "URIBuilder",
    "FileInputStream",
    "FileOutputStream",
    "ObjectInputStream",
    "ObjectOutputStream",
    "Cipher",
    "MessageDigest",
    "KeyStore",
    "XMLInputFactory",
    "DocumentBuilder",
    "SAXParser",
    "XPath",
    "ScriptEngine",
    "Scanner",
}

METHOD_ROLES = {
    # HTTP sources
    "getParameter": "SOURCE_HTTP",
    "getParameterValues": "SOURCE_HTTP",
    "getHeader": "SOURCE_HTTP",
    "getHeaders": "SOURCE_HTTP",
    "getCookies": "SOURCE_HTTP",
    "getQueryString": "SOURCE_HTTP",
    "getRequestURI": "SOURCE_HTTP",
    "getRequestURL": "SOURCE_HTTP",

    # IO sources
    "getInputStream": "SOURCE_IO",
    "getReader": "SOURCE_IO",
    "readLine": "SOURCE_IO",
    "read": "SOURCE_IO",
    "nextLine": "SOURCE_IO",
    "next": "SOURCE_IO",

    # SQL sinks
    "executeQuery": "SINK_SQL",
    "executeUpdate": "SINK_SQL",
    "execute": "SINK_SQL",
    "prepareStatement": "SINK_SQL",
    "prepareCall": "SINK_SQL",
    "createStatement": "SINK_SQL",

    # Command sinks
    "exec": "SINK_COMMAND",
    "system": "SINK_COMMAND",

    # File sinks
    "open": "SINK_FILE",
    "readFile": "SINK_FILE",
    "writeFile": "SINK_FILE",

    # Memory sinks
    "strcpy": "SINK_MEMORY",
    "strcat": "SINK_MEMORY",
    "sprintf": "SINK_MEMORY",
    "gets": "SINK_MEMORY",

    # SQL sanitizers
    "escapeSql": "SANITIZER_SQL",

    # XSS sanitizers
    "escapeHtml": "SANITIZER_XSS",
    "escapeXml": "SANITIZER_XSS",

    # Generic sanitizers
    "escapeString": "SANITIZER_GENERAL",
    "validateInput": "SANITIZER_GENERAL",
    "sanitize": "SANITIZER_GENERAL",
    "encode": "SANITIZER_GENERAL",
    "filter": "SANITIZER_GENERAL",
}

ROLE_OBJECT_HINTS = {
    "SINK_SQL": {"stmt", "statement", "ps", "preparedStatement", "conn", "connection"},
    "SINK_COMMAND": {"runtime", "rt", "processBuilder", "pb"},
    "SOURCE_HTTP": {"request", "req", "httpServletRequest"},
    "SOURCE_IO": {"scanner", "reader", "bufferedReader", "in", "stream"},
}

def _object_matches_role(role, obj_text):
    hints = ROLE_OBJECT_HINTS.get(role)
    if not hints:
        return True
    last = obj_text.split(".")[-1].lower()
    return any(h.lower() in last for h in hints)


def get_s_expression(code: str, max_depth: int = 256):
    source = code.encode("utf-8")
    tree = PARSER.parse(source)

    def text(node):
        return source[node.start_byte:node.end_byte].decode("utf-8", errors="replace")

    def simple_type_name(value):
        return value.split(".")[-1]

    def method_role(name):
        return METHOD_ROLES.get(name)

    def normalize_identifier(node, parent=None, object_node=None):
        value = text(node)

        # Method name inside method_invocation.
        if parent is not None and parent.type in {"method_invocation", "method_reference", "explicit_constructor_invocation"}:
            role = method_role(value)
            if role and object_node is not None:
                obj_text = text(object_node)
                if not _object_matches_role(role, obj_text):
                    role = None

            return role if role else "_CALL_"

        # Type names.
        if node.type == "type_identifier":
            name = simple_type_name(value)

            if name in IMPORTANT_TYPES:
                return f"TYPE_{name}"

            return "_TYPE_"

        return "_VAR_"

    def leaf(node, parent=None):
        node_type = node.type
        value = text(node)

        if node_type in COMMENT_TYPES:
            return None

        if node_type in NUMBER_TYPES:
            return "_NUM_"

        if node_type == "character_literal":
            return "_CHAR_"

        if node_type in STRING_TYPES:
            return "_STR_"

        if node_type == "null_literal":
            return "_NULL_"

        if node_type == "true":
            return "_TRUE_"

        if node_type == "false":
            return "_FALSE_"

        if node_type == "this":
            return "_THIS_"

        if node_type == "super":
            return "_SUPER_"

        if node_type in IDENTIFIER_TYPES:
            return normalize_identifier(node, parent)

        if node_type in PRIMITIVE_TYPES:
            return node_type

        if value in OPERATORS:
            return value

        # Java keywords which are useful as structural leaves.
        if value in {"this", "super", "null", "true", "false"}:
            return {
                "this": "_THIS_",
                "super": "_SUPER_",
                "null": "_NULL_",
                "true": "_TRUE_",
                "false": "_FALSE_",
            }[value]

        return node_type

    def children(node, depth):
        dst = []

        for i, child in enumerate(node.children):
            if not child.is_named:
                value = text(child)

                if value in OPERATORS:
                    dst.append(value)

                continue

            value = walk(child, depth + 1)

            if value:
                field = node.field_name_for_child(i)

                if field:
                    dst.append(f"({field.upper()} {value})")
                else:
                    dst.append(value)


        return dst

    def walk(node, depth=0):
        if depth > max_depth:
            return f"({node.type} ...)"

        node_type = node.type

        if node_type in COMMENT_TYPES:
            return None

        if node_type in IGNORE_TYPES:
            return None

        if node_type in STRING_TYPES:
            return "_STR_"
        if node_type in NUMBER_TYPES:
            return "_NUM_"
        if node_type == "character_literal":
            return "_CHAR_"

        if node_type == 'modifiers':
            kept = []
            for child in node.children:
                if child.type in ANNOTATION_TYPES:
                    v = walk(child, depth + 1)
                    if v:
                        kept.append(v)
                    continue

                # в разных версиях grammar модификатор-ключевое слово может
                # приходить как отдельный узел "modifier" или как анонимный токен
                if child.is_named:
                    txt = text(child).strip()
                    if txt in MODIFIER_KEYWORDS:
                        continue
                    if txt.startswith("@"):
                        v = walk(child, depth + 1)
                        if v:
                            kept.append(v)
                        continue
                    # неизвестный именованный ребёнок — оставляем как есть
                    v = walk(child, depth + 1)
                    if v:
                        kept.append(v)
                # анонимные токены (public/static/final/...) — молча выкидываем
            return " ".join(kept) if kept else None

        # --- аннотация ---
        if node_type in ANNOTATION_TYPES:
            name_node = node.child_by_field_name("name")
            if name_node is None and node.children:
                # marker_annotation может не иметь поля name
                for c in node.children:
                    if c.is_named:
                        name_node = c
                        break
            name = text(name_node) if name_node else "_ANNOT_"

            args_node = node.child_by_field_name("arguments")
            if args_node is not None:
                args = walk(args_node, depth + 1)
                return f"(ANNOT {name} {args})" if args else f"(ANNOT {name})"
            return f"(ANNOT {name})"

        # Leaf.
        if node.child_count == 0:
            return leaf(node)

        # ------------------------------------------------------------
        # Method invocation
        # ------------------------------------------------------------
        if node_type == "method_invocation":
            object_node = None
            method_node = None
            args_node = None

            for i, child in enumerate(node.children):
                field = node.field_name_for_child(i)

                if field == "object":
                    object_node = child
                elif field == "name":
                    method_node = child
                elif field == "arguments":
                    args_node = child

            parts = ["INVOKE"]

            if object_node is not None:
                value = walk(object_node, depth + 1)
                if value:
                    parts.append(f"(OBJECT {value})")

            if method_node is not None:
                method = normalize_identifier(method_node, node, object_node)
                parts.append(f"(METHOD {method})")

            if args_node is not None:
                args = walk(args_node, depth + 1)

                if args:
                    parts.append(f"(ARGS {args})")
                else:
                    parts.append("(ARGS)")

            return f"({' '.join(parts)})"

        # ------------------------------------------------------------
        # Object creation
        # ------------------------------------------------------------
        if node_type == "object_creation_expression":
            type_node = None
            args_node = None

            for i, child in enumerate(node.children):
                field = node.field_name_for_child(i)

                if field == "type":
                    type_node = child
                elif field == "arguments":
                    args_node = child

            parts = ["NEW"]

            if type_node is not None:
                value = walk(type_node, depth + 1)
                if value:
                    parts.append(f"(TYPE {value})")

            if args_node is not None:
                value = walk(args_node, depth + 1)
                parts.append(f"(ARGS {value})" if value else "(ARGS)")

            return f"({' '.join(parts)})"

        # ------------------------------------------------------------
        # Assignment
        # ------------------------------------------------------------
        if node_type == "assignment_expression":
            left = None
            right = None
            operator = None

            for i, child in enumerate(node.children):
                field = node.field_name_for_child(i)

                if field == "left":
                    left = child
                elif field == "right":
                    right = child
                elif not child.is_named and text(child) in OPERATORS:
                    operator = text(child)

            parts = ["ASSIGN"]

            if operator:
                parts.append(f"(OP {operator})")

            if left is not None:
                value = walk(left, depth + 1)
                if value:
                    parts.append(f"(LEFT {value})")

            if right is not None:
                value = walk(right, depth + 1)
                if value:
                    parts.append(f"(RIGHT {value})")

            return f"({' '.join(parts)})"

        if node_type == "generic_type":
            for child in node.children:
                if child.is_named and child.type in {"type_identifier", "scoped_type_identifier"}:
                    return walk(child, depth + 1)
            return "_TYPE_"

        if node_type == "scoped_type_identifier":
            name = simple_type_name(text(node))
            return f"TYPE_{name}" if name in IMPORTANT_TYPES else "_TYPE_"


        if node_type == "type_arguments":
            return None

        if node_type == "ERROR":
            values = children(node, depth)
            return f"(ERROR {' '.join(values)})" if values else "(ERROR)"

        # ------------------------------------------------------------
        # Field access
        # ------------------------------------------------------------
        if node_type == "field_access":
            object_node = None
            field_node = None

            for i, child in enumerate(node.children):
                field = node.field_name_for_child(i)

                if field == "object":
                    object_node = child
                elif field == "field":
                    field_node = child

            parts = ["FIELD_ACCESS"]

            if object_node is not None:
                value = walk(object_node, depth + 1)
                if value:
                    parts.append(f"(OBJECT {value})")

            if field_node is not None:
                parts.append("(FIELD _VAR_)")

            return f"({' '.join(parts)})"

        # ------------------------------------------------------------
        # Declaration
        # ------------------------------------------------------------
        if node_type == "field_declaration":
            values = children(node, depth)
            return f"(FIELD_DECL {' '.join(values)})" if values else "(FIELD_DECL)"

        if node_type == "catch_formal_parameter":
            values = children(node, depth)
            return f"(CATCH_PARAM {' '.join(values)})" if values else "(CATCH_PARAM)"

        # ------------------------------------------------------------
        # Method reference
        # ------------------------------------------------------------
        if node_type == "method_reference":
            named = [c for c in node.children if c.is_named]
            parts = ["METHOD_REF"]

            if len(named) >= 2:
                obj = walk(named[0], depth + 1)
                if obj:
                    parts.append(f"(OBJECT {obj})")
                method = normalize_identifier(named[-1], node, named[0])
                parts.append(f"(METHOD {method})")
            elif len(named) == 1:
                method = normalize_identifier(named[0], node)
                parts.append(f"(METHOD {method})")

            return f"({' '.join(parts)})"

        # ------------------------------------------------------------
        # Lambda
        # ------------------------------------------------------------
        if node_type == "lambda_expression":
            params = None
            body = None

            for i, child in enumerate(node.children):
                field = node.field_name_for_child(i)

                if field == "parameters":
                    params = child
                elif field == "body":
                    body = child

            parts = ["LAMBDA"]

            if params is not None:
                value = walk(params, depth + 1)
                if value:
                    parts.append(f"(PARAMS {value})")

            if body is not None:
                value = walk(body, depth + 1)
                if value:
                    parts.append(f"(BODY {value})")

            return f"({' '.join(parts)})"

        # ------------------------------------------------------------
        # Return
        # ------------------------------------------------------------
        if node_type == "return_statement":
            values = children(node, depth)

            if values:
                return f"(RETURN (EXPR {' '.join(values)}))"

            return "(RETURN)"

        # ------------------------------------------------------------
        # Variable declaration
        # ------------------------------------------------------------
        if node_type == "local_variable_declaration":
            values = children(node, depth)

            return (
                f"(VAR_DECL {' '.join(values)})"
                if values
                else "(VAR_DECL)"
            )

        # ------------------------------------------------------------
        # Variable declarator
        # ------------------------------------------------------------
        if node_type == "variable_declarator":
            name = None
            value = None

            for i, child in enumerate(node.children):
                field = node.field_name_for_child(i)

                if field == "name":
                    name = "_VAR_"
                elif field == "value":
                    value = walk(child, depth + 1)

            parts = ["DECL"]

            if name:
                parts.append(f"(NAME {name})")

            if value:
                parts.append(f"(VALUE {value})")

            return f"({' '.join(parts)})"

        # ------------------------------------------------------------
        # Formal parameter
        # ------------------------------------------------------------
        if node_type == "formal_parameter":
            values = children(node, depth)

            return (
                f"(PARAM {' '.join(values)})"
                if values
                else "(PARAM)"
            )

        # ------------------------------------------------------------
        # Explicit constructor invocation
        # ------------------------------------------------------------
        if node_type == "explicit_constructor_invocation":
            values = children(node, depth)

            first = text(node.children[0]) if node.children else ""

            kind = (
                "SUPER_INVOKE"
                if first == "super"
                else "THIS_INVOKE"
            )

            return (
                f"({kind} {' '.join(values)})"
                if values
                else f"({kind})"
            )

        # ------------------------------------------------------------
        # Lists
        # ------------------------------------------------------------
        if node_type in {
            "argument_list",
            "formal_parameters",
            "array_initializer",
        }:
            values = children(node, depth)

            return " ".join(values)

        # ------------------------------------------------------------
        # Generic AST node
        # ------------------------------------------------------------
        values = children(node, depth)

        if not values:
            return leaf(node)

        return f"({node_type} {' '.join(values)})"

    result = walk(tree.root_node)

    if result is None:
        return ""

    return re.sub(r"\s+", " ", result).strip()


if __name__ == '__main__':
    code = '''
    package com.example;

import java.io.*;
import java.sql.*;
import javax.servlet.http.*;

public class TestController {
    @RequestMapping("/user")
    public String handleRequest(@RequestParam("id") String userId, HttpServletRequest request) throws Exception {
        // Get parameter from HTTP request
        String id = request.getParameter("id");
        String query = "SELECT * FROM users WHERE id = " + id;
        
        // SQL execution (sink)
        Connection conn = DriverManager.getConnection("jdbc:mysql://localhost/db");
        Statement stmt = conn.createStatement();
        ResultSet rs = stmt.executeQuery(query);
        
        // Command execution (sink)
        String cmd = "ls " + id;
        Runtime.getRuntime().exec(cmd);
        
        // File read
        File file = new File("/tmp/" + id);
        FileInputStream fis = new FileInputStream(file);
        BufferedReader reader = new BufferedReader(new InputStreamReader(fis));
        String line = reader.readLine();
        
        // Lambda
        Runnable r = () -> System.out.println(line);
        
        // Method reference
        java.util.function.Function<String, Integer> f = Integer::parseInt;
        
        // Assignment and operators
        int x = 10;
        x += 5;
        x = x * 2;
        
        // Return
        return "user: " + userId;
    }
}
'''
    print(get_s_expression(code))
