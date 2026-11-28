import subprocess
import tempfile
import unittest
from pathlib import Path
from sara.core.change_review import ChangeReview

class ChangeReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        subprocess.run(["git","init","-q",str(self.root)],check=True)
        subprocess.run(["git","-C",str(self.root),"config","user.email","test@example.invalid"],check=True)
        subprocess.run(["git","-C",str(self.root),"config","user.name","Test"],check=True)
        (self.root/"sample.py").write_text("old = 1\n",encoding="utf-8")
        subprocess.run(["git","-C",str(self.root),"add","sample.py"],check=True)
        subprocess.run(["git","-C",str(self.root),"commit","-qm","baseline"],check=True)
        self.review = ChangeReview(self.root)

    def tearDown(self): self.tmp.cleanup()

    def test_tracked_diff_counts_additions_and_deletions(self):
        (self.root/"sample.py").write_text("new = 2\nextra = 3\n",encoding="utf-8")
        item = self.review.summary()[0]
        self.assertEqual((item.added,item.deleted),(2,1))
        diff = self.review.diff("sample.py")
        self.assertIn("+new = 2",diff); self.assertIn("-old = 1",diff)

    def test_untracked_file_is_shown_as_added(self):
        (self.root/"new.py").write_text("x = 42\n",encoding="utf-8")
        item = next(x for x in self.review.summary() if x.path == "new.py")
        self.assertEqual(item.added,1)
        self.assertIn("+x = 42",self.review.diff("new.py"))

    def test_path_traversal_is_rejected(self):
        with self.assertRaises(ValueError): self.review.diff("../outside.txt")

if __name__ == "__main__": unittest.main()
