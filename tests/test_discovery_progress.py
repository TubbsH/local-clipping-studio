import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import app

class DiscoveryProgressTests(unittest.TestCase):
    def run_discovery(self, mode):
        with tempfile.TemporaryDirectory(dir='tests/runtime-temp') as temporary:
            root=Path(temporary).resolve();pid='a'*32;folder=root/pid;folder.mkdir()
            app.save(folder,dict(id=pid,name='Progress fixture',clips=[],words=[],segments=[],exports=[]))
            observed=[]
            def scan(source,ffmpeg,minimum,maximum,callback):
                for percent in (10,55,100):
                    callback(f'Scanning audio activity: {percent}% · no transcription')
                    observed.append(dict(app.jobs[pid]))
                return [dict(start=0,end=10,title='Fixture',score=None)],10
            def score(*args):
                observed.append(dict(app.jobs[pid]));return {'score':50}
            with patch.object(app,'DATA',root),patch.object(app,'jobs',{}),patch.object(app,'scan_video',side_effect=scan),patch.object(app,'transcribe_range'),patch.object(app,'repository_score',side_effect=score):
                app.task(pid,'analyze',app.Analyze(discovery=mode))
                final=dict(app.jobs[pid])
            return observed,final

    def test_quick_scan_progress_is_monotonic_and_finishes_after_saving(self):
        observed,final=self.run_discovery('audio_activity')
        self.assertEqual([j['progress'] for j in observed],[10,52,95])
        self.assertTrue(all(j['operation']=='analyze' for j in observed))
        self.assertEqual(final['status'],'done');self.assertEqual(final['progress'],100)

    def test_benchmark_scan_leaves_room_for_candidate_review(self):
        observed,final=self.run_discovery('repo_virality')
        self.assertEqual([j['progress'] for j in observed[:3]],[2,14,25])
        self.assertEqual(observed[3]['progress'],25)
        self.assertEqual(final['progress'],100)
