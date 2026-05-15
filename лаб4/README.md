# Лабораторная работа 4 — разработка семантического анализатора

Студент: Кремлев Михаил  
Группа: 231-329

## Назначение

Проект объединяет результаты ЛР1–ЛР4 по дисциплине «Методы трансляции и компиляции»:

1. `preprocessor.py` — препроцессинг исходного C++-кода.
2. `lexer.py` — лексический анализ.
3. `parser.py` — синтаксический анализ и построение AST.
4. `semantic.py` — семантический анализ, таблица символов и генерация триад.
5. `compiler.py` — полный цикл обработки программы.

## Основные файлы

- `test.cpp` — исходная тестовая программа.
- `test_cleaned.cpp` — очищенная программа после ЛР1.
- `bad_semantic_test.cpp` — программа с намеренными семантическими ошибками.
- `semantic.py` — модуль семантического анализатора.
- `compiler.py` — интегрированный запуск ЛР1–ЛР4.

## Команды запуска

```powershell
python semantic.py test_cleaned.cpp semantic_output
python semantic.py bad_semantic_test.cpp
python compiler.py test.cpp compiler_output
```

## Какие скриншоты нужны для отчета

1. Запуск `python semantic.py test_cleaned.cpp semantic_output` и начало вывода AST.
2. Таблица символов и сообщение «Семантический анализ завершён успешно».
3. Вывод триад.
4. Папка `semantic_output` с файлами `ast.txt`, `symbol_table.txt`, `triads.txt`, `semantic_errors.txt`.
5. Запуск `python semantic.py bad_semantic_test.cpp` с сообщениями об ошибках.
6. Запуск полного цикла `python compiler.py test.cpp compiler_output`.
