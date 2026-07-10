"""Tests for tools/diff_utils.py — parsing, filtering, chunking, line mapping."""

import pytest

from tools.diff_utils import (
    parse_unified_diff,
    filter_files,
    should_skip_file,
    chunk_file_diff,
    build_line_map,
    DiffChunk,
    FileDiff,
    DiffHunk,
)


# ---------------------------------------------------------------------------
# parse_unified_diff
# ---------------------------------------------------------------------------


class TestParseUnifiedDiff:
    def test_parses_multiple_files(self, sample_diff):
        files = parse_unified_diff(sample_diff)
        filenames = [f.filename for f in files]
        assert "src/auth.py" in filenames
        assert "src/utils.py" in filenames
        assert "package-lock.json" in filenames

    def test_detects_new_file(self, sample_diff):
        files = parse_unified_diff(sample_diff)
        auth = next(f for f in files if f.filename == "src/auth.py")
        assert auth.is_new is True

    def test_parses_hunks(self, sample_diff):
        files = parse_unified_diff(sample_diff)
        auth = next(f for f in files if f.filename == "src/auth.py")
        assert len(auth.hunks) == 1
        assert auth.hunks[0].new_start == 1
        assert auth.hunks[0].new_count == 15

    def test_empty_diff(self):
        files = parse_unified_diff("")
        assert files == []

    def test_binary_file(self):
        diff = (
            "diff --git a/image.png b/image.png\n"
            "Binary files /dev/null and b/image.png differ\n"
        )
        files = parse_unified_diff(diff)
        assert len(files) == 1
        assert files[0].is_binary is True


# ---------------------------------------------------------------------------
# filter_files
# ---------------------------------------------------------------------------


class TestFilterFiles:
    def test_filters_binary(self):
        files = [
            FileDiff(filename="a.py"),
            FileDiff(filename="b.png", is_binary=True),
        ]
        result = filter_files(files)
        assert len(result) == 1
        assert result[0].filename == "a.py"

    def test_filters_deleted(self):
        files = [
            FileDiff(filename="a.py"),
            FileDiff(filename="old.py", is_deleted=True),
        ]
        result = filter_files(files)
        assert len(result) == 1

    def test_filters_by_pattern(self):
        files = [
            FileDiff(filename="src/main.py"),
            FileDiff(filename="package-lock.json"),
            FileDiff(filename="dist/bundle.js"),
        ]
        result = filter_files(files, ["*.lock", "*.json", "dist/**"])
        # package-lock.json does not match *.lock (it's .json), but dist/** matches
        assert any(f.filename == "src/main.py" for f in result)

    def test_no_skip_patterns(self):
        files = [FileDiff(filename="a.py"), FileDiff(filename="b.js")]
        result = filter_files(files)
        assert len(result) == 2


class TestShouldSkipFile:
    def test_matches_glob(self):
        assert should_skip_file("package-lock.json", ["*.lock"]) is False  # .json != .lock
        assert should_skip_file("yarn.lock", ["*.lock"]) is True

    def test_matches_vendor(self):
        assert should_skip_file("vendor/lib/foo.go", ["vendor/**"]) is True

    def test_no_match(self):
        assert should_skip_file("src/main.py", ["*.lock", "vendor/**"]) is False


# ---------------------------------------------------------------------------
# chunk_file_diff
# ---------------------------------------------------------------------------


class TestChunkFileDiff:
    def test_small_hunk_single_chunk(self, sample_file_diff):
        chunks = chunk_file_diff(sample_file_diff, max_lines=300)
        assert len(chunks) == 1
        assert chunks[0].file == "src/auth.py"
        assert chunks[0].start_line == 1

    def test_large_hunk_splits(self):
        """A hunk with 20 lines split at max_lines=5 should produce multiple chunks."""
        lines = [f"+line {i}" for i in range(20)]
        hunk = DiffHunk(
            header="@@ -0,0 +1,20 @@",
            old_start=0,
            old_count=0,
            new_start=1,
            new_count=20,
            lines=lines,
        )
        fd = FileDiff(filename="big.py", hunks=[hunk])
        chunks = chunk_file_diff(fd, max_lines=5)
        assert len(chunks) == 4  # 20 / 5 = 4
        # All chunks should reference the same file
        assert all(c.file == "big.py" for c in chunks)


# ---------------------------------------------------------------------------
# build_line_map
# ---------------------------------------------------------------------------


class TestBuildLineMap:
    def test_maps_added_lines(self, sample_file_diff):
        line_map = build_line_map(sample_file_diff)
        # The first added line (+import os) is at new line 1
        assert 1 in line_map
        # Position should be > 0 (hunk header + line index)
        assert line_map[1] > 0
