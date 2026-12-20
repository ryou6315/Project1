"""md_todo.py — 递归扫描指定目录下的 .md 文件，汇总所有未完成任务到 TODO_SUMMARY.md。

用法：
    python md_todo.py [directory] [-o OUTPUT]

仅使用 Python 标准库。
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

# 扫描时按目录名跳过的常见无关目录
SKIP_DIRS = {"node_modules"}


def find_md_files(root_dir: Path, output_path: Path) -> list[Path]:
    """递归查找 root_dir 下所有 .md 文件。

    跳过隐藏目录（以 . 开头，如 .git）、node_modules，
    以及输出文件自身（防止输出在扫描树内时被自我收录）。
    """
    root_dir = root_dir.resolve()
    output_path = output_path.resolve()
    files: list[Path] = []
    for path in sorted(root_dir.rglob("*.md")):
        if path.resolve() == output_path:
            continue
        rel_parts = path.relative_to(root_dir).parts
        dirs = rel_parts[:-1]  # 去掉文件名本身，只检查目录层级
        if any(part.startswith(".") or part in SKIP_DIRS for part in dirs):
            continue
        files.append(path)
    return files


def extract_tasks(text: str) -> list[str]:
    """从 Markdown 文本中提取所有未完成的任务项。

    - 用状态机跳过 ``` 或 ~~~ 围栏代码块内的内容
    - 仅匹配 - [ ] / * [ ] / + [ ]（含缩进嵌套），已完成 [x]/[X] 不收集
    - 任务文本为空（只有勾选框）的条目会被忽略
    """
    tasks: list[str] = []
    in_code_block = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("```") or line.startswith("~~~"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue
        if line.startswith("- ") or line.startswith("* ") or line.startswith("+ "):
            body = line[2:].strip()
            if body.startswith("[ ]"):
                task = body[3:].strip()
                if task:
                    tasks.append(task)
    return tasks


def read_md_file(path: Path) -> str | None:
    """读取 Markdown 文件：优先 UTF-8，失败回退 GBK；均失败则警告并返回 None。"""
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
        except OSError as exc:
            print(f"警告：无法读取文件 {path}：{exc}", file=sys.stderr)
            return None
    print(f"警告：跳过无法解码的文件（UTF-8/GBK 均失败）：{path}", file=sys.stderr)
    return None


def build_summary(
    tasks_by_file: dict[Path, list[str]], root_dir: Path, scanned_count: int
) -> str:
    """生成汇总 Markdown 内容：统计行 + 按文件分组（相对路径标题）的任务列表。"""
    total = sum(len(tasks) for tasks in tasks_by_file.values())
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        "# TODO Summary",
        "",
        f"生成时间：{stamp} | 未完成任务：{total} | 扫描 .md 文件：{scanned_count}（{len(tasks_by_file)} 个含任务）",
        "",
    ]
    if total == 0:
        lines.append("未发现未完成的任务。")
        return "\n".join(lines) + "\n"
    for path in sorted(tasks_by_file):
        rel = path.resolve().relative_to(root_dir.resolve()).as_posix()
        lines.append(f"## {rel}")
        lines.append("")
        for task in tasks_by_file[path]:
            lines.append(f"- [ ] {task}")
        lines.append("")
    return "\n".join(lines) + "\n"


def write_output(content: str, output_path: Path) -> None:
    """将汇总内容以 UTF-8 写入输出文件（OSError 由调用方捕获处理）。"""
    output_path.write_text(content, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    """命令行入口：解析参数、扫描目录、汇总任务并写出结果，返回退出码。"""
    parser = argparse.ArgumentParser(
        description="递归扫描目录下的 .md 文件，汇总未完成任务到 TODO_SUMMARY.md"
    )
    parser.add_argument("directory", nargs="?", default=".", help="要扫描的目录（默认当前目录）")
    parser.add_argument(
        "-o", "--output", default="TODO_SUMMARY.md", help="输出文件路径（默认 ./TODO_SUMMARY.md）"
    )
    args = parser.parse_args(argv)

    root_dir = Path(args.directory)
    if not root_dir.is_dir():
        print(f"错误：目录不存在：{root_dir}", file=sys.stderr)
        return 1
    output_path = Path(args.output)

    try:
        md_files = find_md_files(root_dir, output_path)
    except OSError as exc:
        print(f"错误：扫描目录失败 {root_dir}：{exc}", file=sys.stderr)
        return 1

    tasks_by_file: dict[Path, list[str]] = {}
    for path in md_files:
        text = read_md_file(path)
        if text is None:
            continue
        tasks = extract_tasks(text)
        if tasks:
            tasks_by_file[path] = tasks

    content = build_summary(tasks_by_file, root_dir, len(md_files))
    try:
        write_output(content, output_path)
    except OSError as exc:
        print(f"错误：写入输出文件失败 {output_path}：{exc}", file=sys.stderr)
        return 1

    total = sum(len(tasks) for tasks in tasks_by_file.values())
    print(
        f"已生成 {output_path}：未完成任务 {total} 个，"
        f"来自 {len(tasks_by_file)} 个文件（共扫描 {len(md_files)} 个 .md）"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
