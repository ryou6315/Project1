"""md_todo.py 的 pytest 测试用例。

所有测试都在 tmp_path 临时目录中进行，不读写真实文件。
"""

from pathlib import Path

import md_todo


def _write(path: Path, content: str) -> None:
    """在临时目录中创建文件（自动建父目录，统一 UTF-8 编码）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_extract_tasks_basic():
    """未完成任务被收集；已完成、普通文本、空任务被忽略。"""
    text = "- [ ] 未完成任务A\n- [x] 已完成任务\n- [X] 已完成任务大写\n普通文本\n- [ ]\n"
    assert md_todo.extract_tasks(text) == ["未完成任务A"]


def test_extract_tasks_nested_and_bullets():
    """缩进任务与 * / + 列表符号均能匹配。"""
    text = "  - [ ] 缩进任务\n* [ ] 星号任务\n+ [ ] 加号任务\n- [x] 已完成\n"
    assert md_todo.extract_tasks(text) == ["缩进任务", "星号任务", "加号任务"]


def test_extract_tasks_skips_code_blocks():
    """``` 与 ~~~ 围栏内的 - [ ] 不算任务，围栏外正常收集。"""
    text = (
        "```\n- [ ] 围栏内假任务\n```\n"
        "- [ ] 围栏外真任务\n"
        "~~~python\n- [ ] 波浪围栏假任务\n~~~\n"
        "- [ ] 另一个真任务\n"
    )
    assert md_todo.extract_tasks(text) == ["围栏外真任务", "另一个真任务"]


def test_find_md_files_recursive(tmp_path):
    """递归扫描：嵌套目录包含，隐藏目录/node_modules/非 md 文件排除。"""
    _write(tmp_path / "a.md", "")
    _write(tmp_path / "sub" / "b.md", "")
    _write(tmp_path / ".hidden" / "c.md", "")
    _write(tmp_path / "node_modules" / "d.md", "")
    (tmp_path / "plain.txt").write_text("", encoding="utf-8")
    out = tmp_path / "out.md"
    found = md_todo.find_md_files(tmp_path, out)
    assert found == [tmp_path / "a.md", tmp_path / "sub" / "b.md"]


def test_find_md_files_excludes_output(tmp_path):
    """输出文件自身不被扫描，即使它已存在于扫描树内。"""
    _write(tmp_path / "a.md", "")
    out = tmp_path / "TODO_SUMMARY.md"
    _write(out, "已有的旧内容")
    found = md_todo.find_md_files(tmp_path, out)
    assert found == [tmp_path / "a.md"]


def test_main_end_to_end(tmp_path):
    """端到端：按文件分组输出、统计正确、无任务文件不出现。"""
    _write(tmp_path / "docs" / "guide.md", "- [ ] 补充安装说明\n- [x] 已完成\n")
    _write(tmp_path / "docs" / "sub" / "note.md", "* [ ] 确认排期\n")
    _write(tmp_path / "no_task.md", "只有普通文本\n")
    out = tmp_path / "summary.md"
    code = md_todo.main([str(tmp_path), "-o", str(out)])
    assert code == 0
    content = out.read_text(encoding="utf-8")
    assert "## docs/guide.md" in content
    assert "## docs/sub/note.md" in content
    assert "- [ ] 补充安装说明" in content
    assert "- [ ] 确认排期" in content
    assert "已完成" not in content
    assert "未完成任务：2" in content
    assert "扫描 .md 文件：3" in content
    assert "## no_task.md" not in content


def test_main_default_output_to_cwd(tmp_path, monkeypatch):
    """不带 -o 时输出生成在当前工作目录（而非扫描目录）。"""
    monkeypatch.chdir(tmp_path)
    _write(tmp_path / "a.md", "- [ ] 默认输出测试任务\n")
    code = md_todo.main([])
    assert code == 0
    out = tmp_path / "TODO_SUMMARY.md"
    assert out.exists()
    assert "默认输出测试任务" in out.read_text(encoding="utf-8")


def test_no_tasks_creates_summary(tmp_path):
    """有 md 文件但无任务时，仍生成含提示语的汇总文件。"""
    _write(tmp_path / "empty.md", "没有任务的文件\n")
    out = tmp_path / "summary.md"
    code = md_todo.main([str(tmp_path), "-o", str(out)])
    assert code == 0
    content = out.read_text(encoding="utf-8")
    assert "未发现未完成的任务" in content
    assert "未完成任务：0" in content


def test_no_md_files(tmp_path):
    """目录中没有任何 .md 文件时正常退出并生成 0 任务汇总。"""
    out = tmp_path / "summary.md"
    code = md_todo.main([str(tmp_path), "-o", str(out)])
    assert code == 0
    assert "未完成任务：0" in out.read_text(encoding="utf-8")


def test_bad_encoding_file_skipped(tmp_path, capsys):
    """无法解码的文件被跳过并警告，其余文件正常收集。"""
    bad = tmp_path / "bad.md"
    bad.write_bytes(b"\x81\x20abc\n")  # UTF-8 与 GBK 均无法解码
    _write(tmp_path / "good.md", "- [ ] 正常任务\n")
    out = tmp_path / "summary.md"
    code = md_todo.main([str(tmp_path), "-o", str(out)])
    assert code == 0
    captured = capsys.readouterr()
    assert "跳过" in captured.err
    content = out.read_text(encoding="utf-8")
    assert "正常任务" in content


def test_output_overwrites(tmp_path):
    """重复运行时输出被覆盖而非追加。"""
    _write(tmp_path / "a.md", "- [ ] 任务一\n- [ ] 任务二\n")
    out = tmp_path / "summary.md"
    assert md_todo.main([str(tmp_path), "-o", str(out)]) == 0
    assert md_todo.main([str(tmp_path), "-o", str(out)]) == 0
    content = out.read_text(encoding="utf-8")
    assert content.count("- [ ] 任务一") == 1
    assert "未完成任务：2" in content


def test_missing_directory(tmp_path):
    """目录不存在时提示错误并返回退出码 1。"""
    code = md_todo.main([str(tmp_path / "not_exist"), "-o", str(tmp_path / "out.md")])
    assert code == 1
