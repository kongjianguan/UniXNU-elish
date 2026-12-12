import argparse
import json
from pathlib import Path
import subprocess
import tempfile

parser = argparse.ArgumentParser()
parser.add_argument('capture', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
frames = [json.loads(line) for line in (args.capture / 'frames.jsonl').read_text().splitlines()]
if len(frames) < 2 or len({(f['width'], f['height']) for f in frames}) != 1:
    raise ValueError('Inconsistent capture')

args.output.parent.mkdir(parents=True, exist_ok=True)
with tempfile.NamedTemporaryFile('w', dir=args.capture, suffix='.ffconcat') as manifest:
    print('ffconcat version 1.0', file=manifest)
    for i, frame in enumerate(frames):
        name = f'{i:05}.png'
        if frame['file'] != name or frame['start_ns'] >= frame['end_ns']:
            raise ValueError(frame)
        print(f'file {name}\noption framerate 1000', file=manifest)
        if i + 1 < len(frames):
            delta = frames[i + 1]['start_ns'] - frame['start_ns']
            if delta <= 0:
                raise ValueError('Nonmonotonic timestamp')
            print(f'duration {delta / 1e9:.6f}', file=manifest)
    manifest.flush()
    subprocess.run(['ffmpeg', '-nostdin', '-loglevel', 'error', '-y', '-f', 'concat', '-safe', '0',
                    '-i', manifest.name, '-fps_mode', 'vfr', '-pix_fmt', 'yuv420p', '-c:v', 'libx264',
                    '-bf', '0', '-crf', '15', '-movflags', '+faststart', args.output], check=True)
result = subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_frames',
                                  '-show_entries', 'frame=pts_time:format=duration', '-of', 'json', args.output])
probe = json.loads(result)
rendered = probe['frames']
if float(probe['format']['duration']) < float(rendered[-1]['pts_time']):
    raise ValueError('Container duration excludes the final frame')
for actual, frame in zip(rendered, frames, strict=True):
    if abs(float(actual['pts_time']) - (frame['start_ns'] - frames[0]['start_ns']) / 1e9) > 0.001:
        raise ValueError('Encoded timestamp drift')
print(args.output, len(rendered), 'frames')
