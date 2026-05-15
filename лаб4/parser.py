from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

from lexer import Token, LexicalError, analyze_file, render_token_pairs


@dataclass
class SyntaxErrorInfo:
    line: int
    column: int
    expected: str
    found: str
    message: str

    def __str__(self) -> str:
        return (
            f"Ошибка синтаксиса: {self.message}. "
            f"Строка {self.line}, позиция {self.column}. "
            f"Ожидалось: {self.expected}. Найдено: {self.found}."
        )


@dataclass
class ASTNode:
    node_type: str
    value: Optional[str] = None
    children: List["ASTNode"] = field(default_factory=list)

    def add(self, child: Optional["ASTNode"]) -> None:
        if child is not None:
            self.children.append(child)

    def pretty(self, level: int = 0) -> str:
        indent = "  " * level
        text = f"{indent}{self.node_type}"
        if self.value is not None:
            text += f": {self.value}"
        text += "\n"
        for child in self.children:
            text += child.pretty(level + 1)
        return text


class Parser:
    TYPE_KEYWORDS = {"int", "bool", "string", "void"}
    BINARY_OPERATORS_BY_PRECEDENCE = [
        {"&&", "||"},
        {"==", "!="},
        {"<", ">", "<=", ">="},
        {"<<", ">>"},
        {"+", "-"},
        {"*", "/", "%"},
    ]

    def __init__(self, tokens: List[Token]):
        self.tokens = tokens
        self.position = 0
        self.errors: List[SyntaxErrorInfo] = []

    def current(self) -> Optional[Token]:
        return self.tokens[self.position] if self.position < len(self.tokens) else None

    def previous(self) -> Optional[Token]:
        return self.tokens[self.position - 1] if self.position > 0 else None

    def is_at_end(self) -> bool:
        return self.position >= len(self.tokens)

    def advance(self) -> Optional[Token]:
        token = self.current()
        if token is not None:
            self.position += 1
        return token

    def check(self, token_type: str, value: Optional[str] = None) -> bool:
        token = self.current()
        if token is None:
            return False
        return token.token_type == token_type and (value is None or token.value == value)

    def match(self, token_type: str, value: Optional[str] = None) -> Optional[Token]:
        if self.check(token_type, value):
            return self.advance()
        return None

    def expect(self, token_type: str, value: Optional[str] = None, expected: Optional[str] = None) -> Optional[Token]:
        token = self.match(token_type, value)
        if token is not None:
            return token
        self.add_error(expected or f"{token_type} {value or ''}".strip(), "неожиданный токен")
        return None

    def add_error(self, expected: str, message: str) -> None:
        token = self.current()
        if token is None:
            prev = self.previous()
            line = prev.line if prev else 1
            column = prev.column + len(prev.value) if prev else 1
            found = "EOF"
        else:
            line = token.line
            column = token.column
            found = f"{token.token_type} '{token.value}'"
        self.errors.append(SyntaxErrorInfo(line, column, expected, found, message))

    def synchronize(self) -> None:
        while not self.is_at_end():
            if self.previous() and self.previous().value == ";":
                return
            token = self.current()
            if token and token.value in {"if", "while", "for", "return", "int", "bool", "string", "}"}:
                return
            self.advance()

    def parse_program(self) -> ASTNode:
        program = ASTNode("Program")
        while self.check("OPERATOR", "#"):
            program.add(self.parse_include())
        if self.check("KEYWORD", "using"):
            program.add(self.parse_using_namespace())
        while not self.is_at_end():
            if self.check("KEYWORD") and self.current().value in self.TYPE_KEYWORDS:
                program.add(self.parse_function())
            else:
                self.add_error("объявление функции", "нарушена структура программы")
                self.advance()
        return program

    def parse_include(self) -> ASTNode:
        self.expect("OPERATOR", "#", "оператор #")
        self.expect("KEYWORD", "include", "ключевое слово include")
        self.expect("OPERATOR", "<", "оператор <")
        parts: List[str] = []
        while not self.is_at_end() and not self.check("OPERATOR", ">"):
            token = self.current()
            if token and token.token_type in {"IDENTIFIER", "KEYWORD", "DELIMITER"}:
                parts.append(token.value)
                self.advance()
            else:
                self.add_error("имя заголовочного файла", "некорректная директива include")
                self.advance()
                break
        self.expect("OPERATOR", ">", "оператор >")
        return ASTNode("Include", "".join(parts))

    def parse_using_namespace(self) -> ASTNode:
        self.expect("KEYWORD", "using", "ключевое слово using")
        self.expect("KEYWORD", "namespace", "ключевое слово namespace")
        name = self.expect("KEYWORD", "std", "пространство имен std")
        self.expect("DELIMITER", ";", "разделитель ;")
        return ASTNode("UsingNamespace", name.value if name else "error")

    def parse_type(self) -> ASTNode:
        token = self.current()
        if token and token.token_type == "KEYWORD" and token.value in self.TYPE_KEYWORDS:
            self.advance()
            return ASTNode("Type", token.value)
        self.add_error("тип данных int, bool, string или void", "ожидался тип данных")
        self.advance()
        return ASTNode("Type", "error")

    def parse_function(self) -> ASTNode:
        return_type = self.parse_type()
        name = self.expect("IDENTIFIER", expected="имя функции")
        func = ASTNode("FunctionDecl", name.value if name else "error", [ASTNode("ReturnType", return_type.value)])
        self.expect("DELIMITER", "(", "разделитель (")
        func.add(self.parse_parameters())
        self.expect("DELIMITER", ")", "разделитель )")
        func.add(self.parse_block())
        return func

    def parse_parameters(self) -> ASTNode:
        params = ASTNode("Parameters")
        if self.check("DELIMITER", ")"):
            return params
        if self.check("KEYWORD", "void"):
            self.advance()
            return params
        while not self.is_at_end() and not self.check("DELIMITER", ")"):
            param_type = self.parse_type()
            name = self.expect("IDENTIFIER", expected="имя параметра")
            params.add(ASTNode("Parameter", name.value if name else "error", [ASTNode("Type", param_type.value)]))
            if not self.match("DELIMITER", ","):
                break
        return params

    def parse_block(self) -> ASTNode:
        self.expect("DELIMITER", "{", "разделитель {")
        block = ASTNode("Block")
        while not self.is_at_end() and not self.check("DELIMITER", "}"):
            block.add(self.parse_statement())
        self.expect("DELIMITER", "}", "разделитель }")
        return block

    def parse_statement(self) -> Optional[ASTNode]:
        token = self.current()
        if token is None:
            return None
        if token.token_type == "KEYWORD" and token.value in {"int", "bool", "string"}:
            return self.parse_var_decl(expect_semicolon=True)
        if self.check("KEYWORD", "return"):
            return self.parse_return()
        if self.check("KEYWORD", "if"):
            return self.parse_if()
        if self.check("KEYWORD", "while"):
            return self.parse_while()
        if self.check("KEYWORD", "for"):
            return self.parse_for()
        if self.check("IDENTIFIER"):
            return self.parse_identifier_statement(expect_semicolon=True)
        if self.check("DELIMITER", "{"):
            return self.parse_block()
        self.add_error("оператор C++", "неожиданный токен в начале оператора")
        self.advance()
        self.synchronize()
        return None

    def parse_var_decl(self, expect_semicolon: bool) -> ASTNode:
        var_type = self.parse_type()
        name = self.expect("IDENTIFIER", expected="имя переменной")
        node = ASTNode("VarDecl", name.value if name else "error", [ASTNode("Type", var_type.value)])
        if self.match("OPERATOR", "="):
            node.add(ASTNode("Initializer", children=[self.parse_expression()]))
        if expect_semicolon:
            self.expect("DELIMITER", ";", "разделитель ;")
        return node

    def parse_identifier_statement(self, expect_semicolon: bool) -> ASTNode:
        name = self.expect("IDENTIFIER", expected="идентификатор")
        if self.match("OPERATOR", "="):
            node = ASTNode("AssignStmt", children=[ASTNode("Left", name.value if name else "error"), ASTNode("Right", children=[self.parse_expression()])])
        elif self.check("DELIMITER", "("):
            node = self.finish_call(ASTNode("Identifier", name.value if name else "error"), statement=True)
        elif self.match("OPERATOR", "++"):
            node = ASTNode("IncrementStmt", name.value if name else "error")
        elif self.match("OPERATOR", "--"):
            node = ASTNode("DecrementStmt", name.value if name else "error")
        else:
            left = ASTNode("Identifier", name.value if name else "error")
            node = self.parse_expression_tail(left)
            node = ASTNode("ExpressionStmt", children=[node])
        if expect_semicolon:
            self.expect("DELIMITER", ";", "разделитель ;")
        return node

    def parse_return(self) -> ASTNode:
        self.expect("KEYWORD", "return", "ключевое слово return")
        expr = self.parse_expression()
        self.expect("DELIMITER", ";", "разделитель ;")
        return ASTNode("ReturnStmt", children=[expr])

    def parse_if(self) -> ASTNode:
        self.expect("KEYWORD", "if", "ключевое слово if")
        self.expect("DELIMITER", "(", "разделитель (")
        condition = self.parse_expression()
        self.expect("DELIMITER", ")", "разделитель )")
        then_block = self.parse_block()
        node = ASTNode("IfStmt", children=[ASTNode("Condition", children=[condition]), ASTNode("Then", children=[then_block])])
        if self.match("KEYWORD", "else"):
            node.add(ASTNode("Else", children=[self.parse_block()]))
        return node

    def parse_while(self) -> ASTNode:
        self.expect("KEYWORD", "while", "ключевое слово while")
        self.expect("DELIMITER", "(", "разделитель (")
        condition = self.parse_expression()
        self.expect("DELIMITER", ")", "разделитель )")
        return ASTNode("WhileStmt", children=[ASTNode("Condition", children=[condition]), self.parse_block()])

    def parse_for(self) -> ASTNode:
        self.expect("KEYWORD", "for", "ключевое слово for")
        self.expect("DELIMITER", "(", "разделитель (")
        if self.check("KEYWORD") and self.current().value in {"int", "bool", "string"}:
            init = self.parse_var_decl(expect_semicolon=False)
        elif self.check("IDENTIFIER"):
            init = self.parse_identifier_statement(expect_semicolon=False)
        else:
            init = ASTNode("EmptyInit")
        self.expect("DELIMITER", ";", "разделитель ;")
        condition = self.parse_expression() if not self.check("DELIMITER", ";") else ASTNode("EmptyCondition")
        self.expect("DELIMITER", ";", "разделитель ;")
        update = self.parse_identifier_statement(expect_semicolon=False) if self.check("IDENTIFIER") else ASTNode("EmptyUpdate")
        self.expect("DELIMITER", ")", "разделитель )")
        return ASTNode("ForStmt", children=[ASTNode("Init", children=[init]), ASTNode("Condition", children=[condition]), ASTNode("Update", children=[update]), self.parse_block()])

    def parse_expression(self, precedence: int = 0) -> ASTNode:
        if precedence >= len(self.BINARY_OPERATORS_BY_PRECEDENCE):
            return self.parse_unary()
        left = self.parse_expression(precedence + 1)
        return self.parse_expression_tail(left, precedence)

    def parse_expression_tail(self, left: ASTNode, precedence: int = 0) -> ASTNode:
        for current_precedence in range(precedence, len(self.BINARY_OPERATORS_BY_PRECEDENCE)):
            operators = self.BINARY_OPERATORS_BY_PRECEDENCE[current_precedence]
            while self.current() is not None and self.current().token_type == "OPERATOR" and self.current().value in operators:
                operator = self.advance()
                right = self.parse_expression(current_precedence + 1)
                left = ASTNode("BinaryExpr", operator.value, [left, right])
        return left

    def parse_unary(self) -> ASTNode:
        if self.current() is not None and self.current().token_type == "OPERATOR" and self.current().value in {"!", "-"}:
            operator = self.advance()
            return ASTNode("UnaryExpr", operator.value, [self.parse_unary()])
        return self.parse_primary()

    def parse_primary(self) -> ASTNode:
        token = self.current()
        if token is None:
            self.add_error("выражение", "неожиданный конец файла")
            return ASTNode("ErrorExpr")
        if token.token_type in {"CONSTANT_INT", "CONSTANT_FLOAT", "CONSTANT_STRING", "CONSTANT_BOOL"}:
            self.advance()
            return ASTNode(token.token_type.title().replace("_", ""), token.value)
        if token.token_type == "IDENTIFIER":
            self.advance()
            node = ASTNode("Identifier", token.value)
            if self.check("DELIMITER", "("):
                return self.finish_call(node, statement=False)
            return node
        if self.match("DELIMITER", "("):
            expr = self.parse_expression()
            self.expect("DELIMITER", ")", "разделитель )")
            return ASTNode("GroupExpr", children=[expr])
        self.add_error("выражение: идентификатор, константа или скобки", "некорректное выражение")
        self.advance()
        return ASTNode("ErrorExpr")

    def finish_call(self, callee: ASTNode, statement: bool) -> ASTNode:
        self.expect("DELIMITER", "(", "разделитель (")
        args = ASTNode("Arguments")
        if not self.check("DELIMITER", ")"):
            while not self.is_at_end():
                args.add(self.parse_expression())
                if not self.match("DELIMITER", ","):
                    break
        self.expect("DELIMITER", ")", "разделитель )")
        return ASTNode("CallStmt" if statement else "CallExpr", callee.value, [args])


def parse_file(path: Path) -> Tuple[Optional[ASTNode], List[LexicalError], List[SyntaxErrorInfo], List[Token]]:
    tokens, lexical_errors, _tables = analyze_file(path)
    if lexical_errors:
        return None, lexical_errors, [], tokens
    parser = Parser(tokens)
    ast = parser.parse_program()
    return ast, [], parser.errors, tokens


def main() -> None:
    if len(sys.argv) not in {2, 3}:
        print("Использование: python parser.py <входной_файл> [файл_для_AST]")
        sys.exit(1)

    input_path = Path(sys.argv[1])
    ast_output = Path(sys.argv[2]) if len(sys.argv) == 3 else None
    if not input_path.exists():
        print(f"Ошибка: файл {input_path} не найден.")
        sys.exit(1)

    ast, lexical_errors, syntax_errors, tokens = parse_file(input_path)
    print(f"Файл: {input_path}")
    print("\n--- Входные данные: поток токенов из ЛР2 ---")
    print(render_token_pairs(tokens))

    if lexical_errors:
        print("\nЛексический анализ завершён с ошибками. Синтаксический анализ не выполнялся.")
        for error in lexical_errors:
            print(f"Ошибка: {error.message} Строка {error.line}, позиция {error.column}.")
        sys.exit(1)

    print("\n--- AST ---")
    ast_text = ast.pretty() if ast is not None else ""
    print(ast_text)

    print("--- ОШИБКИ ---")
    if syntax_errors:
        for error in syntax_errors:
            print(error)
        print("\nСинтаксический анализ завершён с ошибками.")
    else:
        print("Ошибок не найдено.")
        print("\nСинтаксический анализ завершён успешно.")

    if ast_output is not None and ast is not None:
        ast_output.write_text(ast_text, encoding="utf-8")
        print(f"AST сохранено в файл: {ast_output}")


if __name__ == "__main__":
    main()
