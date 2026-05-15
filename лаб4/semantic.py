from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from parser import ASTNode, parse_file


@dataclass
class SemanticError:
    message: str

    def __str__(self) -> str:
        return f"Ошибка семантики: {self.message}"


@dataclass
class Symbol:
    name: str
    kind: str
    data_type: str
    scope: str
    declared: bool = True
    initialized: bool = False
    extra: str = ""


@dataclass
class Triad:
    number: int
    operation: str
    operand1: str
    operand2: str = "-"

    def __str__(self) -> str:
        return f"{self.number}) ({self.operation}, {self.operand1}, {self.operand2})"


class Scope:
    def __init__(self, name: str, parent: Optional["Scope"] = None):
        self.name = name
        self.parent = parent
        self.symbols: Dict[str, Symbol] = {}

    def define(self, symbol: Symbol) -> bool:
        if symbol.name in self.symbols:
            return False
        self.symbols[symbol.name] = symbol
        return True

    def resolve(self, name: str) -> Optional[Symbol]:
        scope: Optional[Scope] = self
        while scope is not None:
            if name in scope.symbols:
                return scope.symbols[name]
            scope = scope.parent
        return None


class SemanticAnalyzer:
    ARITHMETIC_OPS = {"+", "-", "*", "/", "%"}
    COMPARE_OPS = {"<", ">", "<=", ">="}
    EQUALITY_OPS = {"==", "!="}
    LOGIC_OPS = {"&&", "||"}

    def __init__(self, ast: ASTNode):
        self.ast = ast
        self.errors: List[SemanticError] = []
        self.triads: List[Triad] = []
        self.global_scope = Scope("global")
        self.current_scope = self.global_scope
        self.current_function: Optional[Symbol] = None
        self.symbols: List[Symbol] = []
        self.block_counter = 0
        self.loop_counter = 0
        self._install_builtins()

    def _install_builtins(self) -> None:
        for symbol in [
            Symbol("cout", "object", "stream", "global", initialized=True, extra="built-in output stream"),
            Symbol("endl", "object", "manipulator", "global", initialized=True, extra="built-in stream manipulator"),
        ]:
            self.global_scope.define(symbol)
            self.symbols.append(symbol)

    def analyze(self) -> Tuple[List[Symbol], List[SemanticError], List[Triad]]:
        self.visit_program(self.ast)
        return self.symbols, self.errors, self.triads

    def add_error(self, message: str) -> None:
        self.errors.append(SemanticError(message))

    def add_triad(self, operation: str, operand1: str, operand2: str = "-") -> str:
        triad = Triad(len(self.triads) + 1, operation, operand1, operand2)
        self.triads.append(triad)
        return f"^{triad.number}"

    def child(self, node: ASTNode, node_type: str) -> Optional[ASTNode]:
        for child in node.children:
            if child.node_type == node_type:
                return child
        return None

    def child_value(self, node: ASTNode, node_type: str) -> Optional[str]:
        child = self.child(node, node_type)
        return child.value if child else None

    def type_compatible(self, target: str, source: str) -> bool:
        return target == source or "unknown" in {target, source}

    def visit_program(self, node: ASTNode) -> None:
        # Первый проход: регистрируем пользовательские функции в глобальной области.
        for child in node.children:
            if child.node_type == "FunctionDecl":
                return_type = self.child_value(child, "ReturnType") or "unknown"
                params_node = self.child(child, "Parameters")
                params: List[str] = []
                if params_node:
                    for param in params_node.children:
                        params.append(self.child_value(param, "Type") or "unknown")
                symbol = Symbol(
                    name=child.value or "error",
                    kind="function",
                    data_type=return_type,
                    scope="global",
                    initialized=True,
                    extra="params=" + ",".join(params),
                )
                if not self.global_scope.define(symbol):
                    self.add_error(f"повторное объявление функции '{symbol.name}'")
                else:
                    self.symbols.append(symbol)

        # Второй проход: анализируем тела функций.
        for child in node.children:
            if child.node_type == "FunctionDecl":
                self.visit_function(child)

    def visit_function(self, node: ASTNode) -> None:
        old_scope = self.current_scope
        self.current_scope = Scope(node.value or "function", self.global_scope)
        self.current_function = self.global_scope.resolve(node.value or "")

        params = self.child(node, "Parameters")
        if params:
            for param in params.children:
                name = param.value or "error"
                ptype = self.child_value(param, "Type") or "unknown"
                symbol = Symbol(name, "parameter", ptype, self.current_scope.name, initialized=True)
                if not self.current_scope.define(symbol):
                    self.add_error(f"повторное объявление параметра '{name}' в функции '{self.current_scope.name}'")
                else:
                    self.symbols.append(symbol)

        block = self.child(node, "Block")
        if block:
            self.visit_block(block, create_scope=False)

        self.current_function = None
        self.current_scope = old_scope

    def visit_block(self, node: ASTNode, create_scope: bool = True) -> None:
        old_scope = self.current_scope
        if create_scope:
            self.block_counter += 1
            self.current_scope = Scope(f"block_{self.block_counter}", old_scope)
        for child in node.children:
            self.visit_statement(child)
        if create_scope:
            self.current_scope = old_scope

    def visit_statement(self, node: Optional[ASTNode]) -> None:
        if node is None:
            return
        handlers = {
            "VarDecl": self.visit_var_decl,
            "AssignStmt": self.visit_assign,
            "ReturnStmt": self.visit_return,
            "CallStmt": self.visit_call_stmt,
            "IfStmt": self.visit_if,
            "WhileStmt": self.visit_while,
            "ForStmt": self.visit_for,
            "Block": self.visit_block,
            "IncrementStmt": self.visit_increment,
            "DecrementStmt": self.visit_increment,
            "ExpressionStmt": self.visit_expression_stmt,
        }
        handler = handlers.get(node.node_type)
        if handler:
            handler(node)

    def visit_var_decl(self, node: ASTNode) -> None:
        name = node.value or "error"
        var_type = self.child_value(node, "Type") or "unknown"
        symbol = Symbol(name, "variable", var_type, self.current_scope.name, initialized=False)
        if not self.current_scope.define(symbol):
            self.add_error(f"повторное объявление переменной '{name}' в области '{self.current_scope.name}'")
            symbol = self.current_scope.symbols.get(name, symbol)
        else:
            self.symbols.append(symbol)

        initializer = self.child(node, "Initializer")
        if initializer and initializer.children:
            expr_type, expr_ref = self.eval_expression(initializer.children[0])
            if not self.type_compatible(var_type, expr_type):
                self.add_error(
                    f"несоответствие типов при инициализации '{name}': переменная имеет тип {var_type}, выражение имеет тип {expr_type}"
                )
            symbol.initialized = True
            self.add_triad(":=", name, expr_ref)

    def visit_assign(self, node: ASTNode) -> None:
        left = self.child(node, "Left")
        right = self.child(node, "Right")
        name = left.value if left else "error"
        symbol = self.current_scope.resolve(name)
        target_type = symbol.data_type if symbol else "unknown"
        if symbol is None:
            self.add_error(f"использование необъявленной переменной '{name}' в левой части присваивания")
        expr = right.children[0] if right and right.children else None
        expr_type, expr_ref = self.eval_expression(expr)
        if symbol is not None:
            if not self.type_compatible(target_type, expr_type):
                self.add_error(f"несоответствие типов в присваивании '{name}': слева {target_type}, справа {expr_type}")
            symbol.initialized = True
        self.add_triad(":=", name, expr_ref)

    def visit_return(self, node: ASTNode) -> None:
        expr = node.children[0] if node.children else None
        expr_type, expr_ref = self.eval_expression(expr)
        expected = self.current_function.data_type if self.current_function else "unknown"
        if expected != "void" and not self.type_compatible(expected, expr_type):
            self.add_error(
                f"тип возвращаемого значения функции '{self.current_function.name if self.current_function else '?'}' должен быть {expected}, получен {expr_type}"
            )
        self.add_triad("return", expr_ref)

    def visit_call_stmt(self, node: ASTNode) -> None:
        self.eval_call(node)

    def visit_expression_stmt(self, node: ASTNode) -> None:
        if node.children:
            self.eval_expression(node.children[0])

    def visit_if(self, node: ASTNode) -> None:
        condition = self.child(node, "Condition")
        cond_type, cond_ref = self.eval_expression(condition.children[0] if condition and condition.children else None)
        if cond_type not in {"bool", "int", "unknown"}:
            self.add_error(f"условие if должно иметь тип bool или int, получен {cond_type}")
        self.add_triad("if_false", cond_ref, "L_else")
        then_node = self.child(node, "Then")
        if then_node:
            for child in then_node.children:
                self.visit_statement(child)
        else_node = self.child(node, "Else")
        if else_node:
            self.add_triad("goto", "L_end_if")
            self.add_triad("label", "L_else")
            for child in else_node.children:
                self.visit_statement(child)
            self.add_triad("label", "L_end_if")
        else:
            self.add_triad("label", "L_else")

    def visit_while(self, node: ASTNode) -> None:
        self.add_triad("label", "L_while_begin")
        condition = self.child(node, "Condition")
        cond_type, cond_ref = self.eval_expression(condition.children[0] if condition and condition.children else None)
        if cond_type not in {"bool", "int", "unknown"}:
            self.add_error(f"условие while должно иметь тип bool или int, получен {cond_type}")
        self.add_triad("if_false", cond_ref, "L_while_end")
        block = self.child(node, "Block")
        if block:
            self.visit_block(block)
        self.add_triad("goto", "L_while_begin")
        self.add_triad("label", "L_while_end")

    def visit_for(self, node: ASTNode) -> None:
        old_scope = self.current_scope
        self.loop_counter += 1
        self.current_scope = Scope(f"for_{self.loop_counter}", old_scope)

        init = self.child(node, "Init")
        if init and init.children:
            self.visit_statement(init.children[0])
        self.add_triad("label", "L_for_begin")

        condition = self.child(node, "Condition")
        if condition and condition.children and condition.children[0].node_type != "EmptyCondition":
            cond_type, cond_ref = self.eval_expression(condition.children[0])
            if cond_type not in {"bool", "int", "unknown"}:
                self.add_error(f"условие for должно иметь тип bool или int, получен {cond_type}")
            self.add_triad("if_false", cond_ref, "L_for_end")

        block = self.child(node, "Block")
        if block:
            self.visit_block(block)

        update = self.child(node, "Update")
        if update and update.children:
            self.visit_statement(update.children[0])
        self.add_triad("goto", "L_for_begin")
        self.add_triad("label", "L_for_end")

        self.current_scope = old_scope

    def visit_increment(self, node: ASTNode) -> None:
        name = node.value or "error"
        symbol = self.current_scope.resolve(name)
        if symbol is None:
            self.add_error(f"инкремент/декремент необъявленной переменной '{name}'")
            var_type = "unknown"
        else:
            var_type = symbol.data_type
        if var_type not in {"int", "unknown"}:
            self.add_error(f"инкремент/декремент применим только к int, переменная '{name}' имеет тип {var_type}")
        operation = "++" if node.node_type == "IncrementStmt" else "--"
        self.add_triad(operation, name)
        if symbol:
            symbol.initialized = True

    def eval_expression(self, node: Optional[ASTNode]) -> Tuple[str, str]:
        if node is None:
            return "unknown", "?"
        if node.node_type == "ConstantInt":
            return "int", node.value or "0"
        if node.node_type == "ConstantFloat":
            return "float", node.value or "0.0"
        if node.node_type == "ConstantString":
            return "string", node.value or '""'
        if node.node_type == "ConstantBool":
            return "bool", node.value or "false"
        if node.node_type == "Identifier":
            symbol = self.current_scope.resolve(node.value or "")
            if symbol is None:
                self.add_error(f"использование необъявленного идентификатора '{node.value}'")
                return "unknown", node.value or "?"
            if symbol.kind in {"variable", "parameter"} and not symbol.initialized:
                self.add_error(f"использование неинициализированной переменной '{symbol.name}'")
            return symbol.data_type, symbol.name
        if node.node_type == "GroupExpr":
            return self.eval_expression(node.children[0] if node.children else None)
        if node.node_type == "CallExpr" or node.node_type == "CallStmt":
            return self.eval_call(node)
        if node.node_type == "UnaryExpr":
            operand_type, operand_ref = self.eval_expression(node.children[0] if node.children else None)
            op = node.value or "?"
            if op == "!":
                if operand_type not in {"bool", "int", "unknown"}:
                    self.add_error(f"операция ! недопустима для типа {operand_type}")
                return "bool", self.add_triad(op, operand_ref)
            if op == "-":
                if operand_type not in {"int", "float", "unknown"}:
                    self.add_error(f"унарный минус недопустим для типа {operand_type}")
                return operand_type, self.add_triad(op, operand_ref)
        if node.node_type == "BinaryExpr":
            left_type, left_ref = self.eval_expression(node.children[0])
            right_type, right_ref = self.eval_expression(node.children[1])
            op = node.value or "?"
            result_type = "unknown"
            if op in self.ARITHMETIC_OPS:
                if op == "+" and "string" in {left_type, right_type}:
                    result_type = "string"
                else:
                    if left_type != "int" or right_type != "int":
                        self.add_error(f"операция '{op}' допустима только для int, получено {left_type} и {right_type}")
                    result_type = "int"
            elif op in self.COMPARE_OPS:
                if left_type != "int" or right_type != "int":
                    self.add_error(f"операция сравнения '{op}' допустима только для int, получено {left_type} и {right_type}")
                result_type = "bool"
            elif op in self.EQUALITY_OPS:
                if left_type != right_type and "unknown" not in {left_type, right_type}:
                    self.add_error(f"операция '{op}' сравнивает разные типы: {left_type} и {right_type}")
                result_type = "bool"
            elif op in self.LOGIC_OPS:
                if left_type not in {"bool", "int", "unknown"} or right_type not in {"bool", "int", "unknown"}:
                    self.add_error(f"логическая операция '{op}' недопустима для типов {left_type} и {right_type}")
                result_type = "bool"
            elif op in {"<<", ">>"}:
                # Для демонстрационного подмножества C++ поддерживается потоковый вывод cout << ... << endl.
                if left_type not in {"stream", "string", "int", "bool", "manipulator", "unknown"}:
                    self.add_error(f"оператор потокового вывода '{op}' недопустим для левого операнда типа {left_type}")
                if right_type not in {"string", "int", "bool", "manipulator", "unknown"}:
                    self.add_error(f"оператор потокового вывода '{op}' недопустим для правого операнда типа {right_type}")
                result_type = "stream"
            ref = self.add_triad(op, left_ref, right_ref)
            return result_type, ref
        return "unknown", "?"

    def eval_call(self, node: ASTNode) -> Tuple[str, str]:
        name = node.value or "error"
        function = self.global_scope.resolve(name)
        if function is None or function.kind != "function":
            self.add_error(f"вызов необъявленной функции '{name}'")
            return_type = "unknown"
            expected_params: List[str] = []
        else:
            return_type = function.data_type
            expected_params = [p for p in function.extra.replace("params=", "").split(",") if p]
        args_node = self.child(node, "Arguments")
        arg_types: List[str] = []
        arg_refs: List[str] = []
        if args_node:
            for arg in args_node.children:
                arg_type, arg_ref = self.eval_expression(arg)
                arg_types.append(arg_type)
                arg_refs.append(arg_ref)
        if function is not None:
            if len(arg_types) != len(expected_params):
                self.add_error(f"функция '{name}' ожидает {len(expected_params)} арг., получено {len(arg_types)}")
            for index, (expected, actual) in enumerate(zip(expected_params, arg_types), start=1):
                if not self.type_compatible(expected, actual):
                    self.add_error(f"аргумент {index} функции '{name}' должен иметь тип {expected}, получен {actual}")
        return return_type, self.add_triad("call", name, ", ".join(arg_refs) if arg_refs else "-")


def render_symbol_table(symbols: List[Symbol]) -> str:
    lines = [
        "Имя | Вид | Тип | Область видимости | Объявлена | Инициализирована | Дополнительно",
        "--- | --- | --- | --- | --- | --- | ---",
    ]
    for s in symbols:
        lines.append(f"{s.name} | {s.kind} | {s.data_type} | {s.scope} | + | {'+' if s.initialized else '-'} | {s.extra or '-'}")
    return "\n".join(lines)


def render_triads(triads: List[Triad]) -> str:
    return "\n".join(str(t) for t in triads) if triads else "(триады не сформированы)"


def analyze_source(path: Path):
    ast, lexical_errors, syntax_errors, tokens = parse_file(path)
    if lexical_errors or syntax_errors or ast is None:
        return ast, lexical_errors, syntax_errors, [], [], []
    analyzer = SemanticAnalyzer(ast)
    symbols, semantic_errors, triads = analyzer.analyze()
    return ast, lexical_errors, syntax_errors, symbols, semantic_errors, triads


def main() -> None:
    if len(sys.argv) not in {2, 3}:
        print("Использование: python semantic.py <входной_файл> [каталог_для_результатов]")
        sys.exit(1)

    input_path = Path(sys.argv[1])
    output_dir = Path(sys.argv[2]) if len(sys.argv) == 3 else None
    if not input_path.exists():
        print(f"Ошибка: файл {input_path} не найден.")
        sys.exit(1)

    ast, lexical_errors, syntax_errors, symbols, semantic_errors, triads = analyze_source(input_path)
    print(f"Файл: {input_path}")

    if lexical_errors:
        print("Лексический анализ завершён с ошибками. Семантический анализ не выполнялся.")
        for e in lexical_errors:
            print(f"Ошибка: {e.message} Строка {e.line}, позиция {e.column}.")
        sys.exit(1)
    if syntax_errors:
        print("Синтаксический анализ завершён с ошибками. Семантический анализ не выполнялся.")
        for e in syntax_errors:
            print(e)
        sys.exit(1)

    print("\n--- AST ИЗ ЛР3 ---")
    print(ast.pretty() if ast else "")
    print("--- ТАБЛИЦА СИМВОЛОВ ---")
    print(render_symbol_table(symbols))
    print("\n--- СЕМАНТИЧЕСКИЕ ОШИБКИ ---")
    if semantic_errors:
        for e in semantic_errors:
            print(e)
        print("\nСемантический анализ завершён с ошибками.")
    else:
        print("Ошибок не найдено.")
        print("\nСемантический анализ завершён успешно.")
    print("\n--- ТРИАДЫ ---")
    print(render_triads(triads))

    if output_dir:
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / "ast.txt").write_text(ast.pretty() if ast else "", encoding="utf-8")
        (output_dir / "symbol_table.txt").write_text(render_symbol_table(symbols), encoding="utf-8")
        (output_dir / "triads.txt").write_text(render_triads(triads), encoding="utf-8")
        (output_dir / "semantic_errors.txt").write_text("\n".join(str(e) for e in semantic_errors) or "Ошибок не найдено.", encoding="utf-8")
        print(f"\nРезультаты сохранены в каталог: {output_dir}")


if __name__ == "__main__":
    main()
