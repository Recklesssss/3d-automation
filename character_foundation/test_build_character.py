"""Run with python -m unittest discover -s character_foundation."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import build_character as builder

HERE=Path(__file__).resolve().parent

class BuilderTests(unittest.TestCase):
    def test_partial_merge(self):
        base={"features":["eyes","nose"],"colors":{"skin":"#123456","hair":"#654321"}}
        spec=builder.merge(builder.merge({},base),
            {"features":{"hair":True},"colors":{"skin":"#ABCDEF"}})
        self.assertTrue(spec["features"]["eyes"])
        self.assertTrue(spec["features"]["hair"])
        self.assertFalse(spec["features"]["brows"])
        self.assertEqual(spec["colors"]["hair"],"#654321")
        builder.validate(spec)

    def test_invalid_spec(self):
        for spec in ({"features":["unknown"]},{"colors":{"skin":"brown"}},
                     {"body_shape":{"arm_length":2}},{"extra":True}):
            with self.assertRaises(ValueError): builder.validate(spec)

    def test_compact_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=subprocess.run([sys.executable,str(HERE/"build_character.py"),
                "--spec",str(HERE/"minimal_character.json"),"--output",tmp,
                "--blender",sys.executable],capture_output=True,text=True)
            self.assertNotEqual(run.returncode,0)
            result=json.loads(run.stdout)
            self.assertFalse(result["ok"])
            self.assertTrue(Path(result["log"]).is_file())
            self.assertNotIn("usage:",run.stdout)

    @unittest.skipUnless(os.environ.get("RUN_BLENDER_TESTS")=="1","Blender integration disabled")
    def test_repeatable_build(self):
        blender=shutil.which("blender") or r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp)
            fingerprints=[]
            for name in ("a","b"):
                run=subprocess.run([sys.executable,str(HERE/"build_character.py"),"--spec",
                    str(HERE/"minimal_character.json"),"--output",str(tmp/name),"--blender",blender],
                    capture_output=True,text=True,check=True)
                result=json.loads(run.stdout)
                self.assertTrue(result["ok"])
                self.assertNotIn("Blender",run.stdout)
                self.assertEqual(result["mesh_defects"],0)
                fp=subprocess.run([blender,"--background",result["blend"],"--python-exit-code","1",
                    "--python",str(HERE/"geometry_fingerprint.py")],capture_output=True,text=True,check=True)
                fingerprints.append(next(line for line in fp.stdout.splitlines()
                                         if line.startswith("FINGERPRINT ")))
            self.assertEqual(*fingerprints)
