"""Manual local inference check using synthetic narration and local fixture frames; no user library writes."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
import app
from highlight_ai import BASE, check_model, review_clip

root = Path(__file__).resolve().parents[1]
deadline = time.monotonic()+1200
while time.monotonic() < deadline:
    try:
        with httpx.Client(trust_env=False, timeout=5) as client:
            names = [m['name'] for m in client.get(BASE+'/api/tags').json()['models']]
        if 'gemma3:4b' in names:
            break
    except (httpx.HTTPError, ValueError, KeyError):
        pass
    time.sleep(15)
else:
    raise RuntimeError('The local model download has not finished.')

check_model('gemma3:4b')
source=root/'tests/runtime-temp/studio-upgrade-qa' / ('2'*32) / 'source.mp4'
result=review_clip(source, {'start':0., 'end':10.},
    'I thought the match was over. One second remained. Then we hit the final shot! '
    'This transcript is a synthetic test story; the frames are a test pattern, not real gameplay.',
    'gemma3:4b','gameplay',app.ffmpeg())
destination=root/'tests/runtime-temp/local-ai-smoke.json'
destination.write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps({'ok':True,'score':result['score'],'model':result['ai_review']['model'],
                  'visual_evidence':result['ai_review']['visual_evidence']}),flush=True)
