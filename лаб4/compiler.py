from __future__ import annotations

import sys
from pathlib import Path

from preprocessor import preprocess
from semantic import analyze_source, render_symbol_table, render_triads


def main() -> None:
    if len(sys.argv) not in {2, 3}:
        print("Использование: python compiler.py <исходный_test.cpp> [каталог_результатов]")
        sys.exit(1)

    input_path = Path(sys.argv[1])
    output_dir = Path(sys.argv[2]) if len(sys.argv) == 3 else Path("compiler_output")
    output_dir.mkdir(parents=True, exist_ok=True)

    if not input_path.exists():
        print(f"Ошибка: файл {input_path} не найден.")
        sys.exit(1)

    source_text = input_path.read_text(encoding="utf-8")
    cleaned_text, messages = preprocess(source_text)
    print("--- ЛР1: ПРЕПРОЦЕССИНГ ---")
    for message in messages:
        print(message)
    if cleaned_text is None:
        sys.exit(1)

    cleaned_path = output_dir / f"{input_path.stem}_cleaned{input_path.suffix}"
    cleaned_path.write_text(cleaned_text, encoding="utf-8")
    print(f"Очищенный файл: {cleaned_path}")

    print("\n--- ЛР2-ЛР4: ЛЕКСИЧЕСКИЙ, СИНТАКСИЧЕСКИЙ И СЕМАНТИЧЕСКИЙ АНАЛИЗ ---")
    ast, lexical_errors, syntax_errors, symbols, semantic_errors, triads = analyze_source(cleaned_path)

    if lexical_errors:
        print("Лексический анализ завершён с ошибками.")
        for e in lexical_errors:
            print(f"Ошибка: {e.message} Строка {e.line}, позиция {e.column}.")
        sys.exit(1)
    print("Лексический анализ завершён успешно.")

    if syntax_errors:
        print("Синтаксический анализ завершён с ошибками.")
        for e in syntax_errors:
            print(e)
        sys.exit(1)
    print("Синтаксический анализ завершён успешно.")

    (output_dir / "ast.txt").write_text(ast.pretty() if ast else "", encoding="utf-8")
    (output_dir / "symbol_table.txt").write_text(render_symbol_table(symbols), encoding="utf-8")
    (output_dir / "triads.txt").write_text(render_triads(triads), encoding="utf-8")
    (output_dir / "semantic_errors.txt").write_text("\n".join(str(e) for e in semantic_errors) or "Ошибок не найдено.", encoding="utf-8")

    print("\nТаблица символов:")
    print(render_symbol_table(symbols))

    if semantic_errors:
        print("\nСемантический анализ завершён с ошибками.")
        for e in semantic_errors:
            print(e)
    else:
        print("\nСемантический анализ завершён успешно. Ошибок не найдено.")

    print("\nТриады:")
    print(render_triads(triads))
    print(f"\nРезультаты сохранены в каталог: {output_dir}")


if __name__ == "__main__":
    main()
