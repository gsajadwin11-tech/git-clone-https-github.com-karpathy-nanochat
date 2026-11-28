import json, tempfile, unittest
from pathlib import Path
from sara.core.academy import SaraAcademy

class AcademyTests(unittest.TestCase):
    def test_teacher_request_and_import_pending_by_default(self):
        with tempfile.TemporaryDirectory() as d:
            a=SaraAcademy(d)
            request=a.export_teacher_request('Explain PLC scan cycle')
            self.assertTrue(request.exists())
            lesson=a.create_lesson('PLC scan','automation','chatgpt_primary_teacher','What is scan cycle?','Read inputs, execute logic, update outputs.')
            path=Path(d)/'lesson.json'; path.write_text(json.dumps(lesson),encoding='utf-8')
            a.import_lesson(path)
            self.assertEqual(a.stats(),{'total_lessons':1,'approved_lessons':0,'pending_review':1})

    def test_only_approved_lessons_export_to_training(self):
        with tempfile.TemporaryDirectory() as d:
            a=SaraAcademy(d)
            lesson=a.create_lesson('Ohm','electrical','chatgpt_primary_teacher','Define Ohm law','V=IR')
            p=Path(d)/'lesson.json'; p.write_text(json.dumps(lesson),encoding='utf-8')
            a.import_lesson(p)
            out=a.export_sft_dataset()
            self.assertEqual(out['count'],0)
            a.set_approval(lesson['lesson_id'],True)
            out=a.export_sft_dataset()
            self.assertEqual(out['count'],1)
            row=json.loads(Path(out['path']).read_text(encoding='utf-8'))
            self.assertEqual(row['completion'],'V=IR')


    def test_import_cannot_self_approve_and_content_duplicates_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            a=SaraAcademy(d)
            lesson=a.create_lesson('trusted?','general','human','same prompt','same answer')
            lesson['approved_for_training']=True
            p=Path(d)/'one.json'; p.write_text(json.dumps(lesson),encoding='utf-8')
            a.import_lesson(p)
            self.assertEqual(a.stats()['approved_lessons'],0)
            duplicate=a.create_lesson('different title','general','human','same prompt','same answer')
            q=Path(d)/'two.json'; q.write_text(json.dumps(duplicate),encoding='utf-8')
            with self.assertRaises(ValueError): a.import_lesson(q)

    def test_duplicate_and_invalid_teacher_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            a=SaraAcademy(d)
            lesson=a.create_lesson('x','y','human','q','a')
            p=Path(d)/'l.json'; p.write_text(json.dumps(lesson),encoding='utf-8')
            a.import_lesson(p)
            with self.assertRaises(ValueError): a.import_lesson(p)
            lesson['teacher_id']='unknown'; p.write_text(json.dumps(lesson),encoding='utf-8')
            with self.assertRaises(ValueError): a.import_lesson(p)

if __name__=='__main__': unittest.main()
