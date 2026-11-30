import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np
from pydantic import ValidationError

import app
from app import ClipEdit, Export
from framing import framing_graph

HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def render_frame(options, width=216, height=384):
    """Render one frame of a solid white 16:9 source through the real graph; return RGB pixels.
    The blurred background is painted black so the sharp (white) picture's edges are measurable."""
    graph = framing_graph(options, width=width, height=height)
    assert '[blurred];' in graph
    graph = graph.replace('[blurred];', ',drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill[blurred];')
    result = subprocess.run([app.ffmpeg(), '-v', 'error', '-f', 'lavfi', '-i', 'color=white:s=320x180:d=0.1',
                             '-filter_complex', graph, '-map', '[out]', '-frames:v', '1',
                             '-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1'],
                            capture_output=True, creationflags=HIDDEN, timeout=60)
    assert result.returncode == 0, result.stderr.decode(errors='replace')
    return np.frombuffer(result.stdout, dtype=np.uint8).reshape(height, width, 3)


def white_box(frame):
    bright = (frame > 200).all(axis=2)
    rows = np.where(bright.any(axis=1))[0]  # background is pure black, so any bright pixel is the picture
    cols = np.where(bright.any(axis=0))[0]
    return cols.min(), rows.min(), cols.max() + 1, rows.max() + 1


class FitResizeTests(unittest.TestCase):
    def test_default_fit_is_unchanged_full_width_and_centered(self):
        graph = framing_graph(Export(start=0, end=1, layout='fit'))
        self.assertIn('scale=1080:1920:force_original_aspect_ratio=decrease', graph)
        self.assertIn('overlay=x=(W-w)*0.5:y=(H-h)*0.5', graph)

    def test_scale_and_position_render_where_the_preview_draws_them(self):
        # Preview math: s=min(W/iw,H/ih)*fit_scale; x=(W-w)*focus_x; y=(H-h)*focus_y
        W, H = 216, 384
        for fit_scale, fx, fy in [(1.0, .5, .5), (.6, 0, 1), (2.0, .25, .5)]:
            frame = render_frame(Export(start=0, end=1, layout='fit', fit_scale=fit_scale, focus_x=fx, focus_y=fy), W, H)
            s = min(W/320, H/180) * fit_scale
            w, h = 320*s, 180*s
            x, y = (W-w)*fx, (H-h)*fy
            left, top, right, bottom = white_box(frame)
            self.assertAlmostEqual(left, max(0, x), delta=3, msg=(fit_scale, fx, fy))
            self.assertAlmostEqual(right, min(W, x+w), delta=3, msg=(fit_scale, fx, fy))
            self.assertAlmostEqual(top, max(0, y), delta=3, msg=(fit_scale, fx, fy))
            self.assertAlmostEqual(bottom, min(H, y+h), delta=3, msg=(fit_scale, fx, fy))

    def test_fit_scale_is_validated_and_saved(self):
        for bad in (.1, 5):
            with self.assertRaises(ValidationError):
                Export(start=0, end=1, layout='fit', fit_scale=bad)
        record = ClipEdit(start=0, end=5, title='t', layout='fit', fit_scale=1.7).model_dump()
        self.assertEqual(record['fit_scale'], 1.7)
        self.assertEqual(Export(start=0, end=1).fit_scale, 1.0)  # older saved clips get the default


if __name__ == '__main__':
    unittest.main()
