"""Download and materialize a portable model without external cache symlinks."""
import shutil
import sys
from pathlib import Path
from faster_whisper.utils import download_model
root = Path(__file__).resolve().parent / 'data'
name = sys.argv[1] if len(sys.argv) > 1 else 'base'
if name not in ('tiny', 'base', 'small', 'medium'):
    raise SystemExit('Choose tiny, base, small, or medium')
snapshot = Path(download_model(name, output_dir=None, cache_dir=str(root / 'models')))
target = root / 'models-local' / name
target.mkdir(parents=True, exist_ok=True)
for source in snapshot.iterdir():
    if source.is_file():
        destination = target / source.name
        temp = target / (source.name + '.tmp')
        shutil.copyfile(source, temp)
        temp.replace(destination)
print(f'{name} model ready for offline use: {target}')
