import json
import os

from dupehunt import find_duplicates
from dupehunt.cli import main


def make(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "a.txt").write_text("hello world")
    (tmp_path / "sub" / "b.txt").write_text("hello world")
    (tmp_path / "c.txt").write_text("different!!")      # same size, different content
    (tmp_path / "big1.bin").write_bytes(b"x" * 200_000)
    (tmp_path / "big2.bin").write_bytes(b"x" * 200_000)
    (tmp_path / "big3.bin").write_bytes(b"x" * 199_999 + b"y")  # differs only at the end
    (tmp_path / "empty1").write_text("")
    (tmp_path / "empty2").write_text("")


def test_finds_groups(tmp_path):
    make(tmp_path)
    groups = find_duplicates([tmp_path])
    names = sorted(sorted(p.name for p in g.paths) for g in groups)
    assert names == [["a.txt", "b.txt"], ["big1.bin", "big2.bin"]]


def test_min_size_and_exclude(tmp_path):
    make(tmp_path)
    assert len(find_duplicates([tmp_path], min_size=100_000)) == 1
    groups = find_duplicates([tmp_path], exclude=["sub", "*.bin"])
    assert groups == []


def test_hardlinks_not_reported(tmp_path):
    (tmp_path / "a").write_text("same")
    os.link(tmp_path / "a", tmp_path / "b")
    assert find_duplicates([tmp_path]) == []


def test_delete_dry_run_then_real(tmp_path):
    make(tmp_path)
    assert main([str(tmp_path), "--delete"]) == 0
    assert (tmp_path / "sub" / "b.txt").exists()          # dry run: untouched
    assert main([str(tmp_path), "--delete", "--yes"]) == 0
    assert (tmp_path / "a.txt").exists() and not (tmp_path / "sub" / "b.txt").exists()


def test_hardlink(tmp_path):
    make(tmp_path)
    main([str(tmp_path), "--hardlink", "--yes"])
    assert os.path.samefile(tmp_path / "big1.bin", tmp_path / "big2.bin")


def test_json(tmp_path, capsys):
    make(tmp_path)
    main([str(tmp_path), "--json"])
    data = json.loads(capsys.readouterr().out)
    assert len(data["groups"]) == 2 and data["total_wasted"] == 200_000 + 11
