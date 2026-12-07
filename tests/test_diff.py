from ai_reviewer.diff import parse_diff, render_diff

MODIFIED = """\
diff --git a/app/users.py b/app/users.py
index 1111111..2222222 100644
--- a/app/users.py
+++ b/app/users.py
@@ -10,6 +10,7 @@ def get_user(db, user_id):
     row = db.fetch(user_id)
     if row is None:
-        return None
+        raise KeyError(user_id)
+    log(user_id)
     return User(**row)


@@ -40,3 +41,3 @@ def delete_user(db, user_id):
-    db.delete(user_id)
+    db.soft_delete(user_id)
     return True
"""

ADDED_AND_DELETED = """\
diff --git a/new.py b/new.py
new file mode 100644
--- /dev/null
+++ b/new.py
@@ -0,0 +1,2 @@
+print("hi")
+print("bye")
diff --git a/old.py b/old.py
deleted file mode 100644
--- a/old.py
+++ /dev/null
@@ -1 +0,0 @@
-x = 1
"""

RENAME_AND_BINARY = """\
diff --git a/a.txt b/b.txt
similarity index 90%
rename from a.txt
rename to b.txt
--- a/a.txt
+++ b/b.txt
@@ -1 +1 @@
-hello
+hello world
diff --git a/logo.png b/logo.png
Binary files a/logo.png and b/logo.png differ
"""


def test_modified_file_line_numbers():
    (f,) = parse_diff(MODIFIED)
    assert f.path == "app/users.py"
    assert f.status == "modified"
    assert f.added_lines == {12, 13, 41}
    assert (f.additions, f.deletions) == (3, 2)


def test_context_lines_keep_both_numbers():
    (f,) = parse_diff(MODIFIED)
    first = f.hunks[0].lines[0]
    assert (first.kind, first.old_no, first.new_no) == ("ctx", 10, 10)


def test_hunk_header_function_name():
    (f,) = parse_diff(MODIFIED)
    assert f.hunks[0].header == "def get_user(db, user_id):"


def test_added_and_deleted_files():
    new, old = parse_diff(ADDED_AND_DELETED)
    assert (new.path, new.status, new.added_lines) == ("new.py", "added", {1, 2})
    assert (old.path, old.status, old.added_lines) == ("old.py", "deleted", set())


def test_rename_and_binary():
    renamed, binary = parse_diff(RENAME_AND_BINARY)
    assert (renamed.path, renamed.old_path, renamed.status) == ("b.txt", "a.txt", "renamed")
    assert binary.binary and binary.hunks == []


def test_removed_line_that_looks_like_header_stays_in_hunk():
    diff = (
        "diff --git a/q.sql b/q.sql\n--- a/q.sql\n+++ b/q.sql\n"
        "@@ -1,2 +1,1 @@\n--- old comment\n SELECT 1;\n"
    )
    (f,) = parse_diff(diff)
    assert f.deletions == 1 and f.path == "q.sql"


def test_render_shows_new_line_numbers():
    (f,) = parse_diff(MODIFIED)
    text = f.render()
    assert "   12 +         raise KeyError(user_id)" in text
    assert "      -         return None" in text


def test_render_diff_respects_budget():
    files = parse_diff(MODIFIED + ADDED_AND_DELETED)
    text, skipped = render_diff(files, max_chars=len(files[0].render()) + 5)
    assert "app/users.py" in text
    assert skipped == ["new.py", "old.py"]


def test_empty_and_garbage_input():
    assert parse_diff("") == []
    assert parse_diff("not a diff at all") == []
