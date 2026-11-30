import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import media_runtime
from tools.audit_media_runtime import screen_configuration


class ReleaseMediaTests(unittest.TestCase):
    def test_project_move_retries_transient_locks_without_losing_files(self):
        import app
        with tempfile.TemporaryDirectory() as temp:
            source=Path(temp)/'source';source.mkdir();(source/'keep.txt').write_text('keep')
            destination=Path(temp)/'destination';original=Path.rename;attempts=[]
            def rename(path,target):
                attempts.append(1)
                if len(attempts)==1:raise PermissionError('Transient handle')
                return original(path,target)
            with patch.object(Path,'rename',rename),patch.object(app.time,'sleep'):
                app.move_project_folder(source,destination)
            self.assertEqual((destination/'keep.txt').read_text(),'keep')
            self.assertEqual(len(attempts),2)

    def test_closed_profile_never_uses_x264_fallback(self):
        with patch.object(media_runtime,'closed_profile',return_value=True),patch.object(media_runtime,'encoders',return_value={'libx264'}):
            with self.assertRaisesRegex(RuntimeError,'no GPL encoder fallback'):
                media_runtime.video_encoder_args('ffmpeg')

    def test_development_encoder_keeps_existing_quality_settings(self):
        with patch.object(media_runtime,'closed_profile',return_value=False),patch.object(media_runtime,'encoders',return_value={'libx264'}):
            result=media_runtime.video_encoder_args('ffmpeg',True)
            self.assertIn('libx264',result);self.assertIn('ultrafast',result);self.assertIn('27',result)

    def test_lgpl_candidates_use_supported_software_encoder_options(self):
        with patch.object(media_runtime,'closed_profile',return_value=True):
            for name,pixel_format in [('libopenh264','yuv420p'),('h264_mf','nv12')]:
                with patch.object(media_runtime,'encoders',return_value={name,'libx264'}):
                    result=media_runtime.video_encoder_args('ffmpeg')
                    self.assertIn(name,result);self.assertIn(pixel_format,result)
                    self.assertNotIn('-crf',result);self.assertNotIn('libx264',result)

    def test_import_uses_first_working_gpu_encoder(self):
        media_runtime.hardware_h264.cache_clear()
        probes=[]
        def run(command,**_):
            probes.append(command[command.index('-c:v')+1])
            return type('R',(),{'returncode':0 if 'h264_qsv' in command else 1})()
        with patch.object(media_runtime,'encoders',return_value={'h264_nvenc','h264_qsv','libx264'}),patch.object(media_runtime.subprocess,'run',side_effect=run):
            self.assertIn('h264_qsv',media_runtime.import_encoder_args('ffmpeg-gpu-test'))
        self.assertEqual(probes,['h264_nvenc','h264_qsv'])  # nvenc listed but unusable on this PC
        media_runtime.hardware_h264.cache_clear()

    def test_import_falls_back_to_fast_cpu_encoder(self):
        media_runtime.hardware_h264.cache_clear()
        with patch.object(media_runtime,'closed_profile',return_value=False),patch.object(media_runtime,'encoders',return_value={'libx264'}):
            result=media_runtime.import_encoder_args('ffmpeg-cpu-test')
        self.assertIn('libx264',result);self.assertIn('veryfast',result)
        media_runtime.hardware_h264.cache_clear()

    def test_media_manifest_accepts_powershell_utf8_bom(self):
        with tempfile.TemporaryDirectory() as temp,patch.object(media_runtime,'ROOT',Path(temp)):
            media=Path(temp)/'media';media.mkdir()
            (media/'runtime.json').write_text(json.dumps({'profile':'closed_source'}),encoding='utf-8-sig')
            self.assertTrue(media_runtime.closed_profile())
            with patch.dict(media_runtime.os.environ,{'LOCAL_CLIP_FFMPEG':''}):
                with self.assertRaisesRegex(RuntimeError,'runtime is missing'):
                    media_runtime.ffmpeg_binary()

    def test_technical_screen_flags_codecs_even_if_license_string_claims_lgpl(self):
        self.assertEqual(screen_configuration('--enable-shared --disable-gpl --enable-libass'),[])
        self.assertEqual(screen_configuration('--enable-libx264 --enable-libx265'),['--enable-libx264','--enable-libx265'])


if __name__=='__main__':unittest.main()
