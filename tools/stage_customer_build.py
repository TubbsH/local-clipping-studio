"""Stage a clean customer preview, excluding developer library pointers and private state."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from product import NAME, VERSION

PRIVATE_NAMES = {'desktop-config.json', 'desktop-self-test.json', 'desktop.log', 'project.json',
                 'accounts.dpapi', '.env', '.git', '.codex', '.agents'}
PRIVATE_ROOTS = {'data', 'models', 'models-local', 'desktop-profile'}


def audit(folder):
    files = [p for p in folder.rglob('*') if p.is_file()]
    private = [p.relative_to(folder).as_posix() for p in files
               if p.relative_to(folder).parts[0].lower() in PRIVATE_ROOTS or any(part.lower() in PRIVATE_NAMES for part in p.relative_to(folder).parts)
               or p.suffix.lower() in ('.dpapi', '.log')]
    blockers = []
    if private:
        blockers.append({'issue': 'Private/developer state in customer build', 'files': private})
    if any(p.name == 'codex-rejected-cas.pem' for p in files):
        blockers.append({'issue': 'Build uses a customized development Python SSL runtime. Rebuild from reviewed standard CPython for public release.'})
    media_report=folder/'_internal'/'assets'/'legal'/'media-runtime-audit.json'
    try:
        media_screen=json.loads(media_report.read_text(encoding='utf-8'))['closed_source_media_screen_passed'] is True
    except (OSError,ValueError,KeyError,TypeError):
        media_screen=False
    blockers += [
        {'issue': 'Native media passed a technical GPL/nonfree screen; corresponding-source, relinking and other distribution obligations still require review.' if media_screen else 'Media runtime has not passed the closed-source technical screen. Review GPL components and corresponding-source obligations before distribution.'},
        {'issue': 'Confirm redistribution terms and notices for face model assets, Python/.NET runtimes and all bundled native dependencies.'},
        {'issue': 'Publisher identity, support contact, commercial license/privacy terms, code signing and clean-PC acceptance testing are not finalized.'},
        {'issue': 'Steam App ID/depot configuration, store assets, Content Survey and Valve review must be completed in Steamworks.'},
    ]
    return {'product': NAME, 'version': VERSION, 'status': 'preview_not_public_release',
            'private_state_scan_passed': not private, 'closed_source_media_screen_passed':media_screen,
            'file_count': len(files), 'release_blockers': blockers,
            'note': 'This automated scan is not a complete security, licensing or Steam compliance audit.'}


def stage(source, target):
    source, target = source.resolve(), target.resolve()
    for path in (source, target):
        if path == ROOT or ROOT not in path.parents:
            raise ValueError('Build and staging folders must be inside the workspace, not its root.')
    if source == target or source in target.parents or target in source.parents:
        raise ValueError('Use separate, non-overlapping build and staging folders.')
    if not (source/f'{NAME}.exe').is_file():
        raise ValueError('The source is not the expected desktop build.')
    if any(p.is_symlink() or (hasattr(p, 'is_junction') and p.is_junction()) for p in source.rglob('*')):
        raise ValueError('Linked files/folders must be reviewed before staging.')
    def ignore(directory, names):
        return [n for n in names if n.lower() in PRIVATE_NAMES or
                (Path(directory).resolve() == source and n.lower() in PRIVATE_ROOTS) or
                Path(n).suffix.lower() in ('.log', '.dpapi')]
    shutil.copytree(source, target, ignore=ignore)  # Refuse to overwrite a previous candidate.
    customer_readme = ROOT/'release'/'README_CUSTOMER.md'
    if customer_readme.is_file():
        shutil.copyfile(customer_readme, target/'README.md')
    report = audit(target)
    (target/'PREVIEW_RELEASE_AUDIT.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    manifest = []
    for file in sorted(p for p in target.rglob('*') if p.is_file()):
        with file.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        manifest.append(digest+'  '+file.relative_to(target).as_posix())
    (target/'SHA256SUMS.txt').write_text('\n'.join(manifest)+'\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('target', type=Path)
    args = parser.parse_args()
    result = stage(args.source, args.target)
    print(json.dumps(result, indent=2))
