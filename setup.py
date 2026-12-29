"""Fail closed on unexpected package files, including a stale wheel build tree."""
import runpy
from pathlib import Path
from setuptools import setup
from setuptools.command.build_py import build_py

approved=runpy.run_path('build.py')['approved']
approved()
class PrivateBuild(build_py):
    def run(self):
        allowed={p.as_posix() for p in approved()}
        super().run()
        d=Path(self.build_lib)
        actual={p.relative_to(d).as_posix() for p in d.rglob('*') if p.is_file()}
        if actual!=allowed:raise ValueError('unexpected private or missing wheel input')

setup(cmdclass={'build_py':PrivateBuild})
