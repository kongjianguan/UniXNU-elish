import difflib
import hashlib
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BASELINE = ROOT / '.local/audio-module/reconstruct'
CANDIDATE = ROOT / '.local/audio-module/candidate'
PATCHES = HERE / 'patches'
EXPECTED = {
    'package/T970AudioAbi.h': '6f7e33aab4f740844877b05a21d0252e74348078f3bc80d79c4a844daf587a95',
    'package/T970Audio.cpp': '1e2996224eb2318b9179e9583a898f07e2bf313702d0523a986f4bf0ca2f92b4',
    'package/T970AudioService.cpp': '706a02212da157ba6c0c257482c63fb9f8316ff138e4a152244a1ac3949dfc6b',
    'hal/T970AudioPlugIn.c': '6eb5ba741277dc52d75bbc069730d0e36ccc6c741145d8b9b7f64083a15f485f',
}
GROUPS = {
    'xnu-audio.patch': ('package/T970AudioAbi.h', 'package/T970Audio.cpp', 'package/T970AudioService.cpp'),
    'hal-audio.patch': ('hal/T970AudioPlugIn.c',),
}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    for name, expected in EXPECTED.items():
        actual = digest(BASELINE / name)
        if actual != expected:
            raise SystemExit(f'基线摘要变化 {name}: {actual}')
    PATCHES.mkdir(exist_ok=True)
    for patch_name, names in GROUPS.items():
        chunks = []
        for name in names:
            before = (BASELINE / name).read_text()
            after = (CANDIDATE / name).read_text()
            if before == after:
                continue
            lines = difflib.unified_diff(
                before.splitlines(keepends=True), after.splitlines(keepends=True),
                fromfile=f'a/{name}', tofile=f'b/{name}', lineterm='\n')
            chunks.extend(lines)
        if not chunks:
            raise SystemExit(f'补丁为空 {patch_name}')
        text = ''.join(chunks)
        if not text.endswith('\n'):
            text += '\n'
        (PATCHES / patch_name).write_text(text)
        print(f'{digest(PATCHES / patch_name)}  {patch_name}')
    for name in EXPECTED:
        if digest(CANDIDATE / name) == EXPECTED[name]:
            raise SystemExit(f'候选未修改 {name}')


if __name__ == '__main__':
    main()
