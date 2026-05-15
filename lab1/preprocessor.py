import re
import sys
from pathlib import Path

STRING_PATTERN = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
COMMENT_PATTERN = re.compile(r'/\*[\s\S]*?\*/|//[^\n\r]*')
SPACES_PATTERN = re.compile(r'[ \t]+')
CONTROL_PATTERN = re.compile(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]')


def hide_strings(source_code: str):
    saved_strings = {}

    def replace_string(match: re.Match) -> str:
        key = f'__STRING_BLOCK_{len(saved_strings)}__'
        saved_strings[key] = match.group(0)
        return key

    protected_code = STRING_PATTERN.sub(replace_string, source_code)
    return protected_code, saved_strings


def restore_strings(source_code: str, saved_strings: dict) -> str:
    for key, value in saved_strings.items():
        source_code = source_code.replace(key, value)
    return source_code


def find_control_symbols(source_code: str):
    errors = []

    for line_number, line in enumerate(source_code.splitlines(), start=1):
        for match in CONTROL_PATTERN.finditer(line):
            errors.append(
                f'Ошибка: недопустимый символ ASCII {ord(match.group(0))} '
                f'в строке {line_number}, позиция {match.start() + 1}.'
            )

    return errors


def check_multiline_comments(source_code: str):
    opened = len(re.findall(r'/\*', source_code))
    closed = len(re.findall(r'\*/', source_code))

    if opened > closed:
        return 'Ошибка: найден незакрытый многострочный комментарий.'
    if closed > opened:
        return 'Ошибка: найден лишний закрывающий маркер комментария */.'

    return None


def clear_empty_lines_and_spaces(source_code: str) -> str:
    result_lines = []

    for line in source_code.splitlines():
        cleaned_line = SPACES_PATTERN.sub(' ', line).strip()

        if cleaned_line:
            result_lines.append(cleaned_line)

    return '\n'.join(result_lines) + '\n'


def preprocess(source_code: str):
    messages = []

    control_errors = find_control_symbols(source_code)
    if control_errors:
        return None, control_errors

    protected_code, saved_strings = hide_strings(source_code)

    comment_error = check_multiline_comments(protected_code)
    if comment_error:
        return None, [comment_error]

    code_without_comments = COMMENT_PATTERN.sub('', protected_code)
    normalized_code = clear_empty_lines_and_spaces(code_without_comments)
    final_code = restore_strings(normalized_code, saved_strings)

    messages.append('Ошибок не выявлено.')
    messages.append('Комментарии, лишние пробелы и пустые строки удалены.')

    return final_code, messages


def main():
    if len(sys.argv) not in (2, 3):
        print('Использование: python preprocessor.py <исходный_файл> [выходной_файл]')
        sys.exit(1)

    input_file = Path(sys.argv[1])

    if len(sys.argv) == 3:
        output_file = Path(sys.argv[2])
    else:
        output_file = input_file.with_name(input_file.stem + '_cleaned' + input_file.suffix)

    if not input_file.exists():
        print(f'Ошибка: файл {input_file} не найден.')
        sys.exit(1)

    try:
        source_code = input_file.read_text(encoding='utf-8')
    except UnicodeDecodeError:
        print('Ошибка: файл должен быть сохранен в кодировке UTF-8.')
        sys.exit(1)

    cleaned_code, messages = preprocess(source_code)

    if cleaned_code is None:
        for message in messages:
            print(message)
        sys.exit(1)

    output_file.write_text(cleaned_code, encoding='utf-8')

    print(f'Исходный файл: {input_file}')
    print(f'Очищенный файл: {output_file}')

    for message in messages:
        print(message)


if __name__ == '__main__':
    main()
